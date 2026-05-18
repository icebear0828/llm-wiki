# L2 · API 层

对外的三个 API 表面：LLM Gateway proxy（HTTP/OpenAI 协议）、IM HTTP ingest（自定义 JSON）、Telegram bot（long-poll）。

## 三个表面

| 表面 | 协议 | 端口/方式 | 入口源码 |
|---|---|---|---|
| LLM Gateway | HTTP（OpenAI/Anthropic/Gemini 兼容路径） | `gateway.toml.port`（默认见 toml 模板） | `gateway/server.py`, `gateway/launcher.py` |
| IM HTTP ingest | HTTP JSON | `im.toml.http.port` | `im/http_endpoint.py` |
| IM Telegram | Telegram long-poll | 出向 | `im/telegram_bot.py` |

## LLM Gateway

进程模型：

```
uvicorn ── llmwiki.gateway.launcher:app
              │
              ├── LiteLLM proxy ASGI app   (兼容路由)
              └── Gemini middleware        (拦截 /v1beta/.../generateContent)
```

历史：早期 `subprocess` 直接拉 `litellm` CLI。为了挂 ASGI middleware（因为 `/v1beta/.../generateContent` 不走 `proxy_logging_obj.pre_call_hook`），改成自管 launcher.app + 跑 uvicorn。详见 `gateway/server.py:start()` 注释与记忆 `rag_gateway.md`。

环境变量握手：

- `LLMWIKI_GATEWAY_YAML` → launcher 加载 LiteLLM 配置
- `LLMWIKI_RAG_ENABLED` / `LLMWIKI_RAG_TOP_K` / `LLMWIKI_RAG_MIN_Q` → rag_callback 行为
- 不在 CLI flag 上重复传，避免双源真理

兼容路径：

- OpenAI：`/v1/chat/completions`, `/v1/completions`, `/v1/embeddings`
- Anthropic：`/v1/messages`
- Gemini：`/v1beta/models/{model}:generateContent`（走 middleware，不走 LiteLLM hook）

模型注册：`render_yaml()` 在 `litellm_config.py` 把 `gateway.toml` 里每个 backend 的 `models` 列表展开成 LiteLLM `model_list` 条目，并加 `provider/<model>` 前缀。详见 [40-translation-layer.md](40-translation-layer.md)。

## IM HTTP ingest

`im/http_endpoint.py`（FastAPI）暴露：

```
POST /ingest          { kind: "text"|"url"|"file_b64", payload, ... }
GET  /health
```

- 鉴权：`im.toml.http_token`（不配则禁用鉴权，仅本地用）。
- 文件以 base64 内联；大文件用 multipart 路由（也在该文件内）。
- 把入参翻译成 `IncomingMessage`，调 `im.common.ingest` 落 raw/。
- E2E 用真 socket：`tests/e2e/test_im_http_process_e2e.py`。

## Telegram bot

`im/telegram_bot.py`：

- python-telegram-bot v21+，long-poll。
- 文本/URL/文件/语音都接；语音走 STT（[60-tool-layer.md](60-tool-layer.md)）。
- `_TASK_COMMANDS` 把 `/audio /report /slides /video /flashcards` 直接转成 `task/*` 标签写进 raw frontmatter。
- 错误回包要避免把 traceback/URL 发回去（防泄漏）。

## 公共契约

- 所有 API 都把入站消息转成 `IncomingMessage` → `ingest()` → raw/，**不直接写 wiki/**。
- 鉴权失败给 401/403 + 空 body，不回原因细节。
- HTTP 错误日志走 `log.warning`，禁用 `logger.exception` 在带 token 路径（见 L1）。
- 端口、token、enabled flag 在 toml 单源；不要支持 env 覆盖（避免双源真理）。

## 测试

- `tests/test_gateway_cli.py`：gateway start / yaml 生成。
- `tests/test_im_http.py`：FastAPI TestClient + 鉴权用例。
- `tests/test_im_telegram.py`：bot handler 单测（不连真 Telegram）。
- `tests/e2e/test_im_http_process_e2e.py`：起真进程 + 真 socket。
- `tests/e2e/test_gateway_skeleton_e2e.py`：起真 gateway 看路由是否亮。

## 风险点

- LiteLLM 升级会破中间件挂载点；升级后必须跑 `tests/e2e/test_gateway_skeleton_e2e.py` 和真实模型走 `/v1beta/.../generateContent` 看 middleware 生效。
- Telegram bot 进程崩溃后 long-poll 不自动恢复；daemon 用 supervisor 模式重启（看 `cli.py daemon`）。
- HTTP ingest 文件 base64 → 内存峰值线性放大；超过限额应该走 multipart 或拒绝。
