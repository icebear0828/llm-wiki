# L5 · 任务调度与 NotebookLM 自动化装配层规格说明

本规格说明书定义了 **LLM-Wiki** 任务层与伪装层（L4-L5）的核心设计，详细解密了基于 `Notecraft` 浏览器自动化代理、NotebookLM 多维产物捕获算法、以及由 Frontmatter 驱动的任务调度与装配流水线。

---

## ── Notecraft 浏览器自动化代理设计 ──

系统通过 [src/llmwiki/notecraft.py](file:///Users/c/wiki/src/llmwiki/notecraft.py) 实现对 NotebookLM 浏览器自动化的调度。由于 Google 官方未提供公开 API，系统采用 `npx notebooklm`（基于 Puppeteer/TypeScript 的命令行驱动客户端）进行通信。

### 1. 桥接与环境校验
- **模块安装自愈**：通过 `_ensure_installed` 检查本地 `node_modules` 中是否存在 `notebooklm-client`，若缺失，自动运行 `npm i ./vendor/notebooklm --no-save` 执行就地构建和依赖锁定。
- **Notebook ID 精准捕获**：
  - 每次调用命令，`notebooklm-client` 都会在 stderr 中输出创建或复用的 Workspace URL。
  - 系统使用正则表达式 `r"Notebook:\s*https?://notebooklm\.google\.com/notebook/([\w-]+)"` 进行过滤，提取出捕获的 Workspace ID 并更新到 `.llmwiki/notebooks.json` 中以供复用。

### 2. 异常分类与重试契约
在执行自动化任务时，网络波动或 Session 状态极其敏感，`_classify(stderr)` 函数会对 stderr 中的文本信息进行特征分类，向上抛出强类型异常：
- **`SessionExpired` (Session 过期)**：匹配特征词 `no session available` 或 `audio download returned login page`。此时触发上层调用重定向，提醒运行 `npx notebooklm login` 进行人机交互登录。
- **`RateLimited` (频率限制)**：匹配特征词 `rate limited` 或 HTTP 状态码 `429`。触发退避重试（Exponential Backoff）。
- **常规异常 (`NotecraftError`)**：其他未知异常，直接写入 debug log 并阻断任务。

### 3. 环境调试钩子
如果在环境变量中定义了 `NOTECRAFT_DEBUG_LOG_DIR`，系统在每次调用 vendor CLI 时，均会通过 `_write_debug_log` 产生一个包含完整 `argv`、`returncode`、`stdout`、`stderr` 和耗时统计的调试日志文件（命名为 `{timestamp}-{cmd}.log`），是本地排查的核心利器。

### 4. 产物资产检测算法 (`_newest_artifact`)
生成任务结束后，系统如何知道生成了哪个文件？
- **依赖时戳**：记录命令启动前的精确时间戳 `since`。
- **后缀与时戳双重过滤**：遍历输出目录 `out_dir`，过滤修改时间（`mtime`）大于 `since` 的文件，且后缀必须匹配 `_EXPECTED_EXTS` 的指定白名单（例如，音频为 `.mp3/.wav/.m4a/.mp4`，幻灯片为 `.pdf`，图表为 `.png/.svg` 等）。
- **取最新**：按 `mtime` 降序排列，取首个文件作为本次任务输出。

---

## ── `tasks/` 任务注册表与多态行为 ──

任务流水线的底层依赖于 [src/llmwiki/tasks/](file:///Users/c/wiki/src/llmwiki/tasks/) 中的多态设计。每个任务在 `__init__.py` 中统一注册至 `TASK_REGISTRY`。

```yaml
# Frontmatter 触发器
tags: [task/arxiv, task/audio]
```

### 1. 核心任务行为规格

| 任务标签 | 关联 Python 入口 | 内部流转逻辑与行为规格 |
| :--- | :--- | :--- |
| **`#task/arxiv`** | `arxiv.py` | 提取 frontmatter 的 `arxiv_id`，利用 urllib 发起元数据检索；下载对应的 PDF 格式论文至 `assets/arxiv/`；自动触发追加 `#task/source-add`，将其注入 Notebook 空间。 |
| **`#task/youtube`** | `youtube.py` | 提取 `youtube_id`，调用 `youtube-transcript-api` 或外部下载算子提取原文字幕，格式化输出 markdown 后将其持久化为 NotebookLM source 实体。 |
| **`#task/audio`** | `audio.py` | 将当前笔记内容作为 source 输入，驱动 `npx notebooklm audio` 生成包含双人对话（Audio Overview）的 MP3 文件并落地为附件。 |
| **`#task/slides`** | `slides.py` | 触发 `npx notebooklm slides`，NotebookLM 会根据当前笔记本中的聚合知识生成精美大纲 PDF。 |
| **`#task/transcribe`** | `transcribe.py` | 调用系统 L5 STT 模块（Whisper 客户端），读取音频附件并转写，转写产物就地覆盖写入 markdown 笔记正文。 |

---

## ── Watcher 产物装配状态机 (State Machine) ──

数据装配由 [label_watcher.py](file:///Users/c/wiki/src/llmwiki/label_watcher.py) 驱动，当某篇 raw 笔记带有 `#task/*` 时，触发以下装配状态机：

```mermaid
stateDiagram-v2
    [*] --> Pending: 笔记检测到 task/* 标签
    Pending --> Processing: Watcher 消费任务，修改 frontmatter status=processing
    Processing --> Done: 任务成功
    Processing --> Error: 任务异常
    
    Done --> Embed: 自动在正文顶部插入 Obsidian 嵌入语法 ![[assets/path]]
    Embed --> Complete: 擦除对应的 task/* 标签，status=done，移交 ingest
    
    Error --> Faulty: 保留 task 标签，status=error，记录错误堆栈至 frontmatter
```

- **任务状态持久化**：Watcher 绝不修改正文核心，仅操作 YAML Frontmatter。
- **文件单向流**：处理完毕后的笔记，将由 `ingest` 进程移至 `wiki/` 目录，并在 Git 自动驾驶的配合下进行自动本地提交。
