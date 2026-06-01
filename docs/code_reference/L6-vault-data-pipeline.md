# L6 · 数据流水线与 Vault 核心规格说明

本规格说明书定义了 **LLM-Wiki** 数据层（L6）的核心机制，详细解密了 `Vault` 物理文件层、基于 Watchdog 的高吞吐防抖动监控引擎 `LabelWatcher`、以及保证数据强一致性的 `Ingest` 摄入流水线。

---

## ── Vault 物理布局与元数据强契约 ──

系统通过 [src/llmwiki/vault.py](file:///Users/c/wiki/src/llmwiki/vault.py) 提供对数据目录的强类型封装。

### 1. Vault 发现与绝对路径守卫
- **`Vault.discover(start)` 算法**：从指定起点（或当前工作路径 `Cwd`）逆向沿父目录节点追溯。必须同时满足以下三个物理条件，判定该目录为合法的 Vault 实例：
  1. 存在根级 `pyproject.toml`
  2. 存在 `raw/` 目录
  3. 存在 `wiki/` 目录
- **路径守卫**：一旦定位，内部所有路径返回均为绝对解析路径（Resolved Absolute Path），强力防御第三方脚本中 `os.chdir` 导致的相对路径错位漏洞。

### 2. 笔记本工作空间索引 (`.llmwiki/notebooks.json`)
管理 NotebookLM 云端笔记本 ID 与本地文件之间的映射。
- **Scope 隔离策略**：
  - `note` (默认) — 单篇笔记享有独立笔记本空间（Key 采用笔记相对路径）。
  - `topic` — 多篇具有相同 `notebook_key` 的笔记在云端共享同一个笔记本空间。
- **结构快照**：
  ```json
  {
    "_schema_version": 2,
    "workspaces": {
      "raw/foo.md": {
        "key": "raw/foo.md",
        "notebook_id": "abc123xyz",
        "scope": "note",
        "status": "active",
        "local_paths": ["raw/foo.md"]
      }
    }
  }
  ```

### 3. 源 Provenance 清单 (`.llmwiki/sources.json`)
记录每个笔记本中上传的原始文献（URL、文件、文本片段）的来源脉络。
- 采用 `SourceRecord` 数据结构，存储上传实体在云端的 `source_ref` (由 NotebookLM cli 返回) 以及本地对应文件或源地址的交叉引用。

---

## ── LabelWatcher 事件驱动与防抖算法 ──

文件系统监听器由 [src/llmwiki/label_watcher.py](file:///Users/c/wiki/src/llmwiki/label_watcher.py) 驱动，通过后台线程不间断监控 `raw/` 与 `wiki/` 文件夹。

```mermaid
graph TD
    watchdog[Watchdog OS File Events] --> handler[_MdHandler Enqueue]
    handler --> queue[FIFO Queue]
    queue --> worker[_run_worker Thread]
    worker --> debounce{防抖校验 < 0.2s?}
    debounce -- Yes --> discard[废弃重复事件]
    debounce -- No --> read[解析 Markdown Frontmatter]
    read --> has_tags{含有 task/* 标签?}
    has_tags -- Yes --> process[_process_note 调度]
    has_tags -- No --> wait[等待下一次消费]
```

### 1. Watchdog 双向调度
- **监听区域**：同时对 `vault.raw` 和 `vault.wiki` 进行非递归监控。
- **事件捕获**：仅捕获 `.md` 结尾的文件创建 (`on_created`)、修改 (`on_modified`) 与重命名 (`on_moved`) 事件。

### 2. 精确防抖动去重机制 (Debounce)
- **挑战点**：现代编辑器（如 VS Code、Obsidian）在保存文件时，通常在几百毫秒内连续发出多达 3~5 次 `FileSystemEvent` 修改事件。
- **解决方案**：在消费循环中采用 `seen_recent` 哈希表：
  ```python
  now = time.monotonic()
  last = seen_recent.get(item, 0.0)
  if now - last < 0.2:  # 判定 200ms 以内的事件为防抖冗余
      continue
  seen_recent[item] = now
  ```

### 3. 多线程竞态隔离
- **串行化保证**：`scan_once()` (扫描已存在待办) 与 Watchdog 实时监听存在并发冲突可能。
- **处理**：若 `_worker` 守护线程正处于运行态，`scan_once()` 不在当前线程就地消费，而是将任务**一律塞入串行 FIFO 队列**中，交由 worker 单一线程依次、原子地调度 `_process_note`。

---

## ── `raw/` ──► `wiki/` 状态机跃迁与安全 Ingest ──

数据摄入移入由 [src/llmwiki/ingest.py](file:///Users/c/wiki/src/llmwiki/ingest.py) 实现。该过程承载了文件持久化强一致性和 R2 存储降级策略。

### 1. IngestConflict 覆盖阻断
在将已完成的 raw 笔记移入 `wiki/` 目录前，必须验证目标路径 `wiki/foo.md` 是否已存在。若已存在且二者在物理上并非同一文件（由 `os.path.samefile` 探测），抛出 `IngestConflict` 拒绝强行覆盖，捍卫已有的知识积累。

### 2. 多模态资产同步与 R2 降级状态机
在处理生成的附件（如 MP3、PDF）时，系统应用以下同步机制：
```mermaid
stateDiagram-v2
    [*] --> CheckR2: 检测 R2 上传是否开启？
    CheckR2 --> Upload: 开启且正常
    CheckR2 --> LocalFallback: 关闭或上传失败
    
    Upload --> WriteRemoteFrontmatter: Frontmatter artifact 记入 R2 URL
    WriteRemoteFrontmatter --> InjectRemoteTag: 正文顶部注入 ![[CDN-Url]] HTML Embed
    InjectRemoteTag --> UnlinkLocal: 物理擦除本地缓存以节省空间
    
    LocalFallback --> WriteLocalFrontmatter: Frontmatter artifact 记入本地相对路径
    WriteLocalFrontmatter --> InjectLocalTag: 正文顶部注入 Obsidian 嵌入语法 ![[assets/path]]
```

### 3. 物理落盘崩溃安全保护 (Crash-Safe IO)
系统绝对不使用无保护的裸 `open(path, "w")` 覆盖文件，以防在写入过程中操作系统突然断电或程序崩溃导致原始知识损毁。所有落盘必须通过以下安全步骤：
1. 写入同级扩展名为 `.tmp` 的临时文件。
2. 调用 Python `f.flush()` 将缓冲区数据刷新至系统空间。
3. 执行 **`os.fsync(f.fileno())`**，强力命令操作系统执行物理磁盘同步，保证数据已被永久刻入物理介质。
4. 调用具有原子性的 **`os.replace(tmp, new_path)`**，瞬间实现目标文件覆盖。
5. 针对目标父目录执行 `_fsync_dir`，确保目录表项同步更新。
