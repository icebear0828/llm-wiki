# L6 · Vault / 数据层

事实源在文件系统里。这一层定义 `raw/ → wiki/ → assets/` 状态机、frontmatter 契约、watcher 行为、ingest 原子迁移。

## 目录角色

| 目录 | 角色 | 谁能写 |
|---|---|---|
| `raw/` | 事实源 + 收件箱 | IM / CLI / 人 |
| `wiki/` | 结构化知识区（双向链） | ingest / wikicraft / 人（审阅） |
| `assets/` | task 产物（音视频/PDF/JSON） | task/* 通过 notecraft 落盘 |
| `.llmwiki/` | 本地状态（notebooks.json、Chroma、runs、logs） | 后台进程 |

**铁律**：watcher / ingest 之外不要绕过路径直接写 `wiki/`；待处理笔记进 `raw/`。

## 源码

| 文件 | 职责 |
|---|---|
| `src/llmwiki/vault.py` | `Vault`, `Note`, frontmatter 读写, `NotebookIndex`, `notebook_workspace_key` |
| `src/llmwiki/label_watcher.py` | 监 raw/wiki frontmatter 变化、触发 task、写 run record、触发 autopilot |
| `src/llmwiki/ingest.py` | `move_to_wiki` 原子迁移、frontmatter 合并 |

## frontmatter 契约

| 字段 | 谁拥有 | 含义 |
|---|---|---|
| `title`, `tags`, `aliases` | 人 / 来源 | 内容元数据 |
| `tags: [task/<name>]` | 人 / IM | 触发器 |
| `artifacts` | watcher / ingest | task 产物清单（**不要手改**） |
| `notebook_id` | notecraft / 人覆盖 | 显式 NotebookLM workspace |
| `notebook_key` | vault | workspace key（vault-relative POSIX path） |
| `source` / `source_url` | 来源 | 出处溯源 |

详见记忆 `vault_pipeline.md`。

## 状态机

```
[raw/<note>.md created]
     │  tags: [task/audio]
     ▼
[LabelWatcher detects task/* label]
     │
     ▼
[TASK_REGISTRY[<name>].run(note)]
     │  写 assets/<task>/<...>
     │  更新 note.frontmatter.artifacts
     │  可能更新 notebook_id / NotebookIndex
     ▼
[label_watcher writes run record under .llmwiki/runs/]
     │
     ▼
[ingest.move_to_wiki(note)]  ── 原子移动 raw → wiki
     │  合并 frontmatter（保留 artifacts）
     ▼
[git_autopilot detects change → commit (+ optional push, + R2)]
     │
     ▼
[indexer_service incremental upsert]
```

## 原子迁移

`ingest.move_to_wiki`：

1. 计算目标路径（按 title / slug 规则）。
2. 先写 tmp 文件 + rename（保证读侧看不到半态）。
3. 合并 frontmatter（artifacts、notebook_id 不丢）。
4. 删 raw 原件。

`vault.write_atomic`：所有写盘走它（tmp + rename）。不要 `open(path, "w")` 直写。

## NotebookIndex

`.llmwiki/notebooks.json`：

```json
{ "wiki/foo/bar.md": "<notebook-id>",
  "raw/inbox/2026-05-17-foo.md": "<another-id>" }
```

key = vault-relative POSIX path。早期文档写过 stem，已弃。

`notebook_workspace_key(note, vault)` 是唯一获取 key 的函数；不要自己拼。

## watcher

`LabelWatcher`：

- 用 FSEvents（macOS）/ inotify（linux）；
- 监 `raw/` 与 `wiki/` 的 .md；
- 解 frontmatter，分发到 task；
- task 完成后写 run record（成功/失败/产物清单）；
- 通知 autopilot；
- 容错：单 task 失败不影响其他 note。

注意：indexer service 走 PollingObserver，因为 FSEvents 同一路径不能双非递归（见 [60-tool-layer.md](60-tool-layer.md)）。

## graph audit

`wikictl graph audit`（`graph_audit.py`）：

- 检 wikilink 完整性（[[X]] 指向存在的笔记或 alias）；
- 检 embed（![[X]]、media）可达；
- 检 source provenance；
- 输出 graph summary。

每次 wiki/ 大改动后跑一遍。E2E：`tests/e2e/test_graph_audit_e2e.py`。

## 测试

- `tests/test_vault.py`：Note、frontmatter、write_atomic。
- `tests/test_label_watcher.py`：分发、错误处理、run record。
- `tests/test_ingest.py`：原子迁移、frontmatter 合并。
- `tests/test_notebook_index.py`、`test_notebook_lookup.py`、`test_notebook_workspaces.py`：NotebookID 索引。
- `tests/test_source_manifest.py`：source provenance。
- `tests/test_graph_audit.py`：链接审计。
- `tests/e2e/test_local_closed_loop_e2e.py`：raw → fake task → ingest → wiki 全链路。

## 风险点

- frontmatter 双写竞争：人工编辑 + watcher 写 artifacts 同时发生时，靠 mtime 检测+短重试 + write_atomic。
- raw → wiki 重名冲突：ingest 应该报错而不是默默覆盖。
- watcher 在 macOS 重启后 FSEvents 可能错过 5s 内事件；daemon 启动时跑一次"补扫"。
- NotebookIndex 不要重建（破坏复用）；丢了就接受新建。
