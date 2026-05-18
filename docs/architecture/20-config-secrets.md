# L1 · 凭证 / Secret 层（≈ oauth 层）

llmwiki 没有传统 OAuth，但有 5 类敏感凭证：toml 里的 API key、Telegram bot token、R2 凭证、Cloudflare push token、NotebookLM 浏览器 session。本层负责加载、隔离、防泄漏。

## 凭证清单

| 凭证 | 文件 | 形态 | 来源 |
|---|---|---|---|
| LLM API key | `gateway.toml` | 明文（gitignored） | OpenAI / Anthropic / Google AI Studio / OpenRouter |
| Telegram bot token | `im.toml` | 明文（gitignored） | BotFather |
| HTTP ingest token | `im.toml` | 明文（gitignored） | 自定义 |
| Imagen key | `imagen.toml` | 明文（gitignored） | OpenAI / Gemini |
| STT key | `stt.toml` | 明文（gitignored） | 自部署 Whisper 或托管 |
| R2 access/secret | `r2.toml` | 明文（gitignored） | Cloudflare R2 |
| Cloudflare push token | `autopilot.toml` / env | 明文 | 自部署 worker |
| NotebookLM session | `vendor/notebooklm` 自管 | cookies JSON | `npx notebooklm export-session` |
| Git remote token | git credential helper / SSH | OS 级 | 用户机器 |

## 配置文件契约

5 个 toml 都走"`<subsystem>/config.py` 单源加载 + dataclass 表示 + `init` 写空模板"：

| 子系统 | 加载器 | 模板写入器 |
|---|---|---|
| Gateway | `gateway/config.py: GatewayConfig.load()` | `wikictl gateway init` |
| IM | `im/config.py: ImConfig.load()` | `wikictl im init` |
| Imagen | `imagen/config.py: ImagenConfig.load()` | `wikictl imagen init` |
| STT | `stt/config.py: SttConfig.load()` | `wikictl stt init` |
| R2 | `r2.py: R2Config` (`r2.toml`) | 手工或 `wikictl autopilot init`（同源） |
| Autopilot | `autopilot_config.py: AutopilotConfig` | `wikictl autopilot init` |

公共规则：

- toml 路径默认 `vault_root / "<name>.toml"`。
- 缺字段给清晰错误（哪一行、哪一个键）。
- key 字段在 `__repr__` / dataclass dump 时要脱敏（不要直接 `print(cfg)`）。
- 任何子系统 start 之前都先校验对应 toml；缺则要求 `wikictl <subsys> init`。

## NotebookLM session（伪 OAuth）

NotebookLM 没有官方 API；登录走 Google 账号，vendor 端用 Chromium 抓 cookie：

- `npx notebooklm export-session` 弹真 Chrome → 用户登 Google → vendor 落 cookies。
- session 过期表现：`notecraft.run` stderr 出现登录页 HTML 关键字 / 跳转 URL。
- 处理：删除 vendor 旁的 session 文件 → 再跑 export-session。
- 不要把 session 文件提交 git；`vendor/notebooklm` 自管其忽略规则。

详细坑见记忆 `notebooklm_session.md` 与 [50-disguise-vendor.md](50-disguise-vendor.md)。

## token/ 目录

`token/` 目录被 gitignored（仓库根新近出现的目录，存放需要本机访问但不入库的凭证片段）。任何引用 `token/` 的代码必须：

- 失败回退到清晰的"缺凭证"错误；
- 不把读取失败的 path 完整打到日志（路径本身有时也是泄漏面）。

## 防泄漏硬规

1. **不要 `logger.exception(...)` 在带凭证的代码路径上** —— traceback 会拉到 URL/headers 里的 token。改用 `log.error("describe failure", exc_info=False)` + 单独脱敏摘要。见记忆 `feedback_logger_exception_secret_leak.md`。
2. **任何上传/拷贝走 sanitized wrapper**：`r2.py` 已有 `R2UploadError` 包装 boto 异常并剥离 URL。新增第三方 SDK 接入沿用此模式。
3. **测试不要把真实 key 写进 fixture**；用 `dummy` / `monkeypatch.setenv`，真凭证只在 `.llmwiki/` 本地。
4. **gitignore 校验**：5 个 toml + `token/` + `.llmwiki/` + vendor session 必须在 `.gitignore` 名单。
5. **commit 前自检**：`git diff --cached | rg -i 'sk-|AIza|xoxb-|ghp_'` 应空。

## 测试

- `tests/test_gateway_config.py`、`test_im_config.py`、`test_autopilot_config.py`：加载、缺字段、init 模板。
- `tests/test_r2.py`：sanitize、size 校验。
- `tests/test_notify.py`：通知通道不带 token 写日志。

## 风险点

- 多 toml 模板漂移：5 套独立加载器容易各自演化；新增字段时同步 `<subsys> init` 模板和单测。
- key 落 process env：子进程（`uvicorn`、`npx notebooklm`、`uv run pytest`）继承父 env；端到端日志、core dump、tracer 都要小心。
- Telegram webhook 走 long-poll 时 token 不上 URL，但 secret_token header 仍存在 —— 网关层日志要 mask。
