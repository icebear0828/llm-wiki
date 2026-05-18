# L0 · 系统全景

llmwiki 把 Obsidian vault 当作单一事实源，外接 NotebookLM、各家 LLM、IM、对象存储，做"二脑 OS"。本页给跨层全景；具体细节在每层 md。

## 一句话

`raw/` 收件箱 → label watcher 触发 `task/*` → 任务调外部服务（NotebookLM/OpenAI/Gemini/Whisper/Imagen）→ 产物落 `assets/` 与 `wiki/` → autopilot 提交 git + 同步 R2 → RAG 索引重建 → Gateway 把 LLM 请求接上 RAG 上下文。

## 数据流

```
 IM (Telegram/HTTP)         CLI (wikictl)
        │                        │
        ▼                        ▼
        ┌─────── raw/ (事实源/收件箱) ───────┐
        │                                   │
        ▼                                   │
  LabelWatcher  ── 读 task/* 标签 ──┐       │
        │                          │       │
        ▼                          ▼       │
  TASK_REGISTRY (tasks/*)    NotebookLM workspace
        │                          │
        ▼                          ▼
  notecraft.run()  ──── vendor/notebooklm (浏览器)
        │                          │
        ▼                          ▼
  assets/<task>/         wiki/<note>.md (frontmatter.artifacts)
        │                          │
        └──────── ingest.move_to_wiki (原子) ─┘
                       │
                       ▼
              git_autopilot ── commit ── push (可选) ── R2
                       │
                       ▼
              indexer_service ── Chroma + BM25 增量
                       │
                       ▼
              Gateway (LiteLLM) ── rag_callback 注入上下文
                       │
                       ▼
                  外部 LLM 客户端
```

## 控制反转

- **入口三选一**：CLI (`wikictl`)、IM (Telegram bot / HTTP)、daemon (后台 watcher)。
- **状态机锚点**：frontmatter（`task/*`、`artifacts:`、`notebook_id`）+ `.llmwiki/notebooks.json`。
- **副作用网关**：所有写盘走 `vault.write_atomic` / `ingest.move_to_wiki`；不要绕过。
- **外部服务网关**：所有第三方调用走 `notecraft.run` / `stt/client` / `imagen/client` / Gateway；测试可替换。

## 层间依赖（自顶向下，禁止反向）

```
L0 CLI ──────────→ 所有层
L2 API ──────────→ L3 翻译 / L5 工具 / L6 数据
L3 翻译 ──────────→ L5 工具(RAG)
L4 伪装 ──────────→ L5 工具(tasks 调用)
L5 工具 ──────────→ L6 数据(读写 vault) / L1 凭证
L6 数据 ──────────→ L7 存储(autopilot 触发)
L7 存储 ──────────→ (终点)
```

反向依赖（例如 L6 直接 import L2）是 smell；多数现存反向都是历史债。

## 关键不变式

1. **raw/ 是入口，wiki/ 是结构区**。watcher 把 raw 翻成 wiki，不能反过来。
2. **frontmatter.artifacts 由 watcher/ingest 拥有**，手改会被覆盖。
3. **NotebookLM workspace key 用 vault-relative POSIX path**（不是 stem）。
4. **autopilot.toml 默认 push 关闭**。
5. **secret 不进日志**：`logger.exception` 在带 token 路径上是漏洞，见 L7。
6. **mock 绿 ≠ E2E 通过**：外部服务必须真实 3 连通。

## 进入项目的最短路径

1. 读 `README.md` 与 `docs/SETUP.md` 跑通本地。
2. 读本目录 [INDEX.md](INDEX.md)，按要改的层进入对应 md。
3. 跑 `uv run pytest -q` 与 `uv run wikictl test-matrix` 看绿基线。
4. 跑 `uv run wikictl doctor` 看健康基线。
5. 改之前先写测试（TDD），改外部服务必跑 E2E（[90-testing.md](90-testing.md)）。
