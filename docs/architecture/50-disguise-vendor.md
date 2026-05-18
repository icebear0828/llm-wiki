# L4 · 伪装 / Vendor 层

NotebookLM 没有官方 API。我们走浏览器自动化方案：`vendor/notebooklm` 是个 Node CLI（submodule），跑无头/有头 Chromium、复用导出的 Google session、模拟点按、抓产物 URL。从协议视角这一层就是"伪装层"——把我们当成普通用户用 NotebookLM。

## 组成

| 路径 | 形态 | 职责 |
|---|---|---|
| `vendor/notebooklm/` | git submodule（Node/TS） | Chromium 自动化 + 命令行入口 `cli.js` |
| `src/llmwiki/notecraft.py` | Python | subprocess 包装、stdout/stderr 解析、产物落盘 |
| `.llmwiki/notebooks.json` | JSON | vault-relative path → NotebookID 映射 |

## 调用形态

```
Python tasks/<task>.run(note)
   └── notecraft.run(<task>, sources=[...], notebook_id=...)
         └── npx notebooklm <task> ...
                 └── Chromium → notebooklm.google.com
                        └── stderr: "Notebook: https://notebooklm.google.com/notebook/<id>"
                        └── stdout: 产物 URL / 文件路径
         └── 解析 stderr 抓 NotebookID → 写回 frontmatter / NotebookIndex
```

`parse_notebook_id`（`notecraft.py`）从 stderr 抽最后一个 `Notebook: <url>`，保证多次操作时拿到最新 workspace。

## NotebookID 复用

每个 note 第一次跑产生一个 workspace；之后所有 task 都复用同一个，避免重复上传 source。解析顺序（`tasks/_common.py: lookup_notebook_id`）：

1. frontmatter `notebook_id`（显式 override）
2. `NotebookIndex` 按 `notebook_key` 查
3. `NotebookIndex` 按 vault-relative POSIX path 查
4. 都没有 → 让 notecraft 新建

历史漂移：`docs/SETUP.md` 一度写过 "key = stem"；现在 key = vault-relative POSIX path。详见记忆 `vault_pipeline.md`、`vendor_notebooklm_quirks.md`。

## session 过期

特征：

- stderr 出现登录页关键字 / 跳转 `accounts.google.com`
- 任务卡在登录阶段超时
- 偶发"找不到 notebook"

恢复：

```bash
npx notebooklm export-session
```

弹真 Chrome 让用户登 Google → 落 cookies 到 vendor 旁。详见记忆 `notebooklm_session.md`。

## 产物期望

`notecraft.py` 的 `_EXPECTED_EXTS` 告诉调用方每个 task 期望什么扩展名：

```python
"audio":     (".mp3", ".wav", ".m4a", ".mp4"),
"video":     (".mp4",),
"slides":    (".pdf",),
"report":    (".md", ".txt"),
"flashcards":(".json", ".md", ".html"),
# ...
```

注意：`audio` 包含 `.mp4` 是因为 vendor 实际下载文件名常带 `.mp4` 容器（即使是音频流）。这是 E2E 跑出来的修复（见 `tests/e2e/run-real-e2e.sh` 注释中的 #46 PR）。

## 历史教训（写进 `run-real-e2e.sh` 注释）

| 现象 | 根因 | 修复 |
|---|---|---|
| `video` 静默无 mp4 | vendor 只 print URL 不下载 | 解析 stdout → 写 `video_url` frontmatter + 顶部 markdown 链接 |
| `audio` 报"产物缺失" | vendor 落 `audio_*.mp4`，`_EXPECTED_EXTS["audio"]` 没含 mp4 | 加 `.mp4` |
| `infographic` 长超时 | vendor `pollArtifactReady` 上限 300s | 任务超时从 1200s 降到 360s |
| `source-add` 计数错位 | 上游不 dedupe + 测试 race | 当前规则：每次 add 都视为新增 |

## debug hook

`notecraft.run` 接 `NOTECRAFT_DEBUG_LOG_DIR` env：设置后会把 argv / stdout / stderr 落到目录里，方便复现。详见记忆 `notecraft_debug_hook.md`。

## 测试

- `tests/test_notecraft.py`、`test_notecraft_parse.py`：parse_notebook_id 与 subprocess 包装单测（mock subprocess）。
- `tests/test_tasks_notebook_persist.py`：NotebookID 写回 frontmatter / NotebookIndex。
- `tests/test_notebook_index.py`、`test_notebook_lookup.py`：索引契约。
- `tests/test_notebook_workspaces.py`：workspace key 规则。
- `tests/e2e/test_notecraft_e2e.py` + `tests/e2e/run-real-e2e.sh`：真实 NotebookLM E2E，**外部服务改动必须 3 连通**。

## 风险点

- vendor 升级（`vendor/notebooklm` 跟随上游）会改 stderr 格式 → `_NOTEBOOK_ID_RE` 易碎；改动后跑全部 task E2E。
- Chromium 头/无头模式差异会让 NotebookLM 触发反爬；vendor 已选定参数，不要轻改。
- session 文件不要进 git；vendor submodule 自己 .gitignore。
- 不要在主线测试上 mock vendor —— **mock 绿 ≠ 真服务通**（项目硬规）。
