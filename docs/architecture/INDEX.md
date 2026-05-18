# 架构文档索引

> 本目录是 `/Users/c/wiki` 的分层架构文档，仿照 `~/.claude/projects/-Users-c-wiki/memory/MEMORY.md` 的索引模式：本文件只负责路由，正文写在分层 md 里。
>
> 维护规则：先按"先读规则"走，再按"模块路由表"找具体文件；记忆/文档与源码冲突时，**优先信源码**，回写文档。

## 先读规则

- 改代码前先读 [00-overview.md](00-overview.md) 拿到系统全景与分层模型。
- 改某层前先读该层 md，再读对应记忆（见 [Cross-Ref](#与记忆系统的关系)），最后落到源码。
- 涉及外部服务（NotebookLM / OpenAI / Anthropic / Gemini / Whisper / Imagen / Telegram / R2）的改动：mock 绿不算完成，必须按 [90-testing.md](90-testing.md) 跑真实 E2E ≥3 次。
- 跨层改动按 [99-hard-rules.md](99-hard-rules.md) 自检。

## 分层模型

```
┌──────────────────────────────────────────────────────┐
│ L0  控制层    wikictl CLI / daemon / doctor          │  10-control-cli.md
├──────────────────────────────────────────────────────┤
│ L1  凭证层    *.toml / token/ / NB session           │  20-config-secrets.md
├──────────────────────────────────────────────────────┤
│ L2  API 层    Gateway proxy + IM HTTP/Telegram       │  30-api-layer.md
├──────────────────────────────────────────────────────┤
│ L3  翻译层    LiteLLM ↔ OpenAI/Anthropic/Gemini      │  40-translation-layer.md
├──────────────────────────────────────────────────────┤
│ L4  伪装层    vendor/notebooklm 浏览器自动化         │  50-disguise-vendor.md
├──────────────────────────────────────────────────────┤
│ L5  工具层    tasks/* + skills/* + RAG file/cache    │  60-tool-layer.md
├──────────────────────────────────────────────────────┤
│ L6  数据层    raw/wiki/assets + watcher + ingest     │  70-vault-data.md
├──────────────────────────────────────────────────────┤
│ L7  存储层    git autopilot + R2 + secret safety     │  80-storage-sync.md
├══════════════════════════════════════════════════════┤
│ L8  测试层    mock 单测 + 真实 E2E + test-matrix     │  90-testing.md
├══════════════════════════════════════════════════════┤
│ L9  硬规层    uv run / no-any / TDD / E2E≥3          │  99-hard-rules.md
└──────────────────────────────────────────────────────┘
```

## 模块路由表

| 层 | 文档 | 关心问题 | 主要源码 | 主要测试 |
|---|---|---|---|---|
| L0 | [00-overview.md](00-overview.md) | 系统全景、分层依赖、数据流 | `src/llmwiki/` | `tests/` |
| L0 | [10-control-cli.md](10-control-cli.md) | CLI 子命令、daemon、health、上下文文件生成 | `cli.py`, `cli_context.py`, `config.py` | `test_cli*.py`, `test_doctor.py`, `test_test_matrix.py` |
| L1 | [20-config-secrets.md](20-config-secrets.md) | 4 toml、token/、NotebookLM session、secret 防泄漏 | `gateway/config.py`, `im/config.py`, `imagen/config.py`, `stt/config.py`, `autopilot_config.py`, `r2.py` | `test_gateway_config.py`, `test_im_config.py`, `test_autopilot_config.py` |
| L2 | [30-api-layer.md](30-api-layer.md) | 对外 API：LiteLLM proxy、IM HTTP、Telegram bot | `gateway/server.py`, `gateway/launcher.py`, `im/http_endpoint.py`, `im/telegram_bot.py` | `test_gateway_cli.py`, `test_im_http.py`, `test_im_telegram.py` |
| L3 | [40-translation-layer.md](40-translation-layer.md) | OpenAI ↔ Anthropic ↔ Gemini 协议互转、RAG callback、Gemini middleware | `gateway/litellm_config.py`, `gateway/rag_callback.py`, `gateway/gemini_middleware.py` | `test_litellm_config*.py`, `test_rag_callback.py`, `test_gemini_middleware.py` |
| L4 | [50-disguise-vendor.md](50-disguise-vendor.md) | vendor/notebooklm 浏览器自动化、NotebookID 复用、session 过期 | `notecraft.py`, `vendor/notebooklm/` | `test_notecraft*.py`, `tests/e2e/test_notecraft_e2e.py` |
| L5 | [60-tool-layer.md](60-tool-layer.md) | task/* registry（json-schema 类比）、skills/wikicraft、STT、Imagen、RAG file/cache | `tasks/`, `skills/wikicraft/`, `stt/`, `imagen/`, `rag/` | `test_tasks.py`, `test_*_task.py`, `test_stt_*.py`, `test_imagen_*.py`, `test_rag_*.py` |
| L6 | [70-vault-data.md](70-vault-data.md) | raw → wiki 状态机、watcher、ingest、frontmatter、NotebookIndex | `vault.py`, `label_watcher.py`, `ingest.py` | `test_vault.py`, `test_label_watcher.py`, `test_ingest.py`, `test_notebook_index.py` |
| L7 | [80-storage-sync.md](80-storage-sync.md) | git autopilot、push 策略、R2 上传、secret 安全 | `git_autopilot.py`, `autopilot_config.py`, `r2.py` | `test_git_autopilot*.py`, `test_r2.py`, `test_notify.py` |
| L8 | [90-testing.md](90-testing.md) | mock vs E2E、tests/e2e/、test-matrix、live 标记 | `tests/`, `tests/e2e/` | 自身 |
| L9 | [99-hard-rules.md](99-hard-rules.md) | uv run / TS no-any / TDD / E2E≥3 / push 安全 | 工具链 | 自身 |

## 与记忆系统的关系

本文档关注**架构**（稳定、面向人类阅读）；记忆系统关注**经验**（漂移点、坑、个人偏好）。两者交叉引用：

| 架构层 | 关联记忆 |
|---|---|
| L0–L1 | `cli_context_commands.md` |
| L2–L4 | `rag_gateway.md`, `rag_hybrid_design.md` |
| L4 | `notebooklm_session.md`, `vendor_notebooklm_quirks.md`, `notecraft_debug_hook.md` |
| L5 | `task_notecraft_pipeline.md`, `wikicraft_skill.md`, `im_stt_imagen.md` |
| L6 | `vault_pipeline.md` |
| L7 | `storage_autopilot_r2_security.md`, `feedback_logger_exception_secret_leak.md`, `git_workflow_traps.md` |
| L8 | `verification_matrix.md` |

## 维护规约

- 新增模块 → 在路由表加一行 + 写对应分层 md；不要把正文写到本索引里。
- 删除模块 → 同时删 md 和路由表行；保留 git history 即可，不留 stub。
- 改公开 API（CLI 子命令、HTTP 路径、Gateway 模型名）→ 必须更新对应分层文档。
- 引用源码用 `path:line` 而非"在 X 文件里"，便于跳转。
- 一个分层 md 超过 ~300 行时拆子文件，但仍走"INDEX → 路由 → 正文"模式。
