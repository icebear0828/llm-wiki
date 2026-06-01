# 代码实现规范与详细设计手册 (Detailed Code Specifications & Reference)

欢迎阅读 **LLM-Wiki** 系统的代码级参考手册。本手册专为“顶级文档架构师”和“资深系统工程师”设计，旨在建立起**系统源码、测试用例与架构设计**之间的一一对应关系。

本手册聚焦于代码细节、核心状态机、协议转换逻辑、数据模型契约，以及开发运维中的不可破坏红线，与项目根目录下的 `docs/architecture/INDEX.md`（高层架构）和 `~/.claude/projects/MEMORY.md`（经验记忆）相互映射、互为补充。

---

## ── 系统分层设计与源码映射全景 ──

```
                     ┌───────────────────────────────────┐
  [wikictl CLI/Ctx]  │ L0 · 控制层                       │  L0-control-cli.md
                     └─────────────────┬─────────────────┘
                                       ▼
                     ┌───────────────────────────────────┐
  [Gateway/IM/STT]   │ L2 · 对外 API 与多模态网关         │  L2-api-gateway.md
                     └─────────────────┬─────────────────┘
                                       ▼
                     ┌───────────────────────────────────┐
  [LiteLLM/Notecraft]│ L3-L4 · 翻译与 NotebookLM 伪装层  │  L2-api-gateway.md
                     └─────────────────┬─────────────────┘
                                       ▼
                     ┌───────────────────────────────────┐
  [tasks/* registry] │ L5 · 任务调度与多模态产物装配      │  L5-tasks-notecraft.md
                     └─────────────────┬─────────────────┘
                                       ▼
                     ┌───────────────────────────────────┐
  [vault/watcher]    │ L6 · 数据状态机与 Vault 管理       │  L6-vault-data-pipeline.md
                     └─────────────────┬─────────────────┘
                                       ▼
                     ┌───────────────────────────────────┐
  [git/R2 sync]      │ L7 · 自动驾驶同步与非阻塞存储      │  L7-storage-git-autopilot.md
                     └─────────────────┬─────────────────┘
                                       ▼
                     ┌───────────────────────────────────┐
  [BM25/jieba RAG]   │ L8 · 本地检索与混合 RAG           │  L8-rag-bm25-indexing.md
                     └───────────────────────────────────┘
```

---

## ── 手册目录与文件路由 ──

为了保持系统文档清晰且具有深度，我们将代码规格说明拆分为以下核心文档：

| 模块文档 | 覆盖源码路径 | 核心关注点 |
| :--- | :--- | :--- |
| **[1. 命令行与控制层 (L0-L1)](file:///Users/c/wiki/docs/code_reference/L0-control-cli.md)** | `cli.py`, `cli_context.py`, `config.py`, `cli_commands/*` | CLI 命令注册树、跨工具 Context Render 渲染引擎、`doctor` 巡检契约、`test-matrix` 自动化回归 |
| **[2. 对外 API 与网关层 (L2-L4)](file:///Users/c/wiki/docs/code_reference/L2-api-gateway.md)** | `gateway/*`, `im/*`, `stt/*`, `imagen/*` | LiteLLM 路由、Gemini 协议逆向伪装适配器、RAG Callback Reranker、Telegram 交互、多模态资产流 |
| **[3. 任务与产物装配层 (L5)](file:///Users/c/wiki/docs/code_reference/L5-tasks-notecraft.md)** | `tasks/*`, `notecraft.py`, `vendor/notebooklm` | `task/*` 注册表与契约、Frontmatter 参数传递、NotebookLM 浏览器自动化、音频/幻灯片/视频生成 |
| **[4. 数据流水线与 Vault 核心 (L6)](file:///Users/c/wiki/docs/code_reference/L6-vault-data-pipeline.md)** | `vault.py`, `label_watcher.py`, `ingest.py` | `raw/ → wiki/` 单向不可逆状态机、LabelWatcher 抖动去重算法、Notebook 工作空间隔离、索引持久化 |
| **[5. 存储、同步与安全层 (L7)](file:///Users/c/wiki/docs/code_reference/L7-storage-git-autopilot.md)** | `git_autopilot.py`, `r2.py` | 5秒防抖非阻塞 Git 事务、敏感凭证泄漏自动阻断、R2 CDN 多级重试与非对称上传 |
| **[6. 本地检索与 BM25 检索 (L8)](file:///Users/c/wiki/docs/code_reference/L8-rag-bm25-indexing.md)** | `rag/*` | BM25 倒排索引、jieba 分词及自定义停用词、混合多路召回重排算子、文档实时分块管道 |

---

## ── 硬性开发与调试红线 ──

在阅读完本代码规范并修改代码之前，**必须严格遵守以下系统开发规范**：

1. **Python 环境约束**：系统内所有 Python 代码运行和调试必须使用 `uv run`，严禁使用裸 `python` 或 `pip` 命令，以防破坏本地 venv 依赖树。
2. **TypeScript 类型守卫**：项目内包含 TypeScript/JavaScript 混合模块（如 `vendor/notebooklm`）。编写任何 TS 代码时**严禁使用 `any` 类型**（包含 `as any`、`: any`、`<any>`），必须通过精确接口、`unknown` 或泛型实现。
3. **数据状态机阻断**：严禁绕过 `LabelWatcher` 或 `ingest.py` 直接手动把笔记写入 `wiki/` 目录；`raw/` 写入是触发数据摄入的唯一合法源。
4. **Git 同步限制**：自动推送默认为关闭状态。严禁运行带有 `--force` 选项的 push，如果必须要覆盖历史，必须使用具有安全校验的 `--force-with-lease`。
5. **TDD 测试驱动**：所有修改或新增逻辑，必须先编写单测 (`tests/`)；针对外部服务的核心改动，必须通过本地 `--live` 真实服务连续执行 E2E 验证且连续通过至少 3 次，单纯的 mock 绿不代表验证完成。
