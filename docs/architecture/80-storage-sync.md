# L7 · 存储 / 同步层

vault 变更落盘后，autopilot 负责"自动 commit → 可选 push → 可选 R2 同步"。这一层最容易出安全事故（secret 进 commit、错误 push、token 泄漏到日志）。

## 源码

| 文件 | 职责 |
|---|---|
| `src/llmwiki/git_autopilot.py` | watchdog Observer + 节流 commit + 可选 push |
| `src/llmwiki/autopilot_config.py` | `autopilot.toml` 加载 |
| `src/llmwiki/r2.py` | R2 上传 + size 校验 + sanitized 异常 |

## autopilot

行为：

- watchdog `Observer` 监 vault 根（recursive），过滤 `_IGNORE_GLOBS`：
  ```
  .git/*, .git, .obsidian/workspace*.json, raw/.cache/*,
  */__pycache__/*, */.pytest_cache/*, */node_modules/*, *.tmp
  ```
- 节流：短窗口内合并多事件成一次 commit。
- commit message 来自配置模板。
- push 默认**关闭**；开启后只允许 fast-forward / `force-with-lease`；**绝不**支持 `--force`。
- pre/post 钩子：钩子失败 = autopilot 暂停（不要 `--no-verify`）。
- 异常：`PushFailed` 包装上游错误，**不带 token / URL credential**。

详细坑见记忆 `storage_autopilot_r2_security.md`、`git_workflow_traps.md`。

## push 安全

| 规则 | 原因 |
|---|---|
| 默认 push 关闭 | 默认安全；用户主动开启 |
| 禁 `git push --force` | 覆盖远端历史不可逆 |
| 允许 `force-with-lease` | 仅在用户明示场景 |
| 禁 push main/master 时跳 hooks | hook 是最后防线 |
| autopilot 不替用户 push 到 GitHub | 用户偏好硬规（记忆 `feedback_no_github_push.md`） |

## R2 同步

`r2.py`：

- 用 boto3（S3 兼容）。
- 上传后强制读 `head_object`，比 `ContentLength` 与本地 size；不匹配抛 `R2VerifyError`。
- 失败用 `R2UploadError` 包装 boto/httpx 异常（剥 URL/headers，避免 access key 泄漏）。
- `r2.toml` 字段：endpoint、access_key、secret_key、bucket、custom_domain。
- 启用前 `wikictl doctor` 校验 toml + 网络可达。

## secret 防泄漏（核心硬规）

| 漏点 | 处理 |
|---|---|
| `logger.exception(...)` 在带凭证路径 | 改 `log.error(..., exc_info=False)` + 单独脱敏摘要（记忆 `feedback_logger_exception_secret_leak.md`） |
| boto/httpx 异常 repr 带 URL credential | 全部走 sanitized wrapper（`R2UploadError`） |
| stderr 透传 | task 错误回包不要把 stderr 原文返回用户 |
| commit message 模板 | 不能引用 `cfg.api_key` 等字段 |
| log file 落盘 | `.llmwiki/logs/` 在 gitignore，且仍要 mask token |

## 测试

- `tests/test_git_autopilot.py`：commit 节流、ignore globs、frontmatter 触发判定。
- `tests/test_git_autopilot_push.py`：push 启用 / 失败处理 / force-with-lease。
- `tests/test_git_autopilot_safety.py`：禁 `--force` / 禁跳 hook / push main 限制。
- `tests/test_autopilot_config.py`：toml 加载 + 缺字段。
- `tests/test_r2.py`：sanitize、size 校验、上传错误路径。
- `tests/test_notify.py`：通知通道不写 token。

## 风险点

- watcher + autopilot 同一目录：写动作太快导致 commit 风暴；节流窗口必须留足。
- 远端 force-pushed → 本地 push 非 FF；处理路径必须给清晰提示，不要 `--force` 跳过。
- R2 endpoint 错配（指向 us-east-1 默认）→ 校验 endpoint host 必须包含 `r2.cloudflarestorage.com` 或用户自定义域。
- secret 进 `.llmwiki/logs/` 后即使 gitignore 也可能被 backup / cloud sync 带走。
- **任何"为了快"的 `--no-verify` 都是 anti-pattern**；hook 失败先查根因。
