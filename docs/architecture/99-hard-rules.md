# L9 · 硬规范

下面这些规则**没有例外**。任何 PR / 改动违反这一条就是 RED，直接打回。

## 语言 / 工具链

| # | 规则 | 原因 |
|---|---|---|
| 1 | Python 一律 `uv run`，禁止裸 `python` / `pip` | 锁版本一致；避免脏环境 |
| 2 | TypeScript 禁止 `any`，含 `as any` / `: any` / `<any>` | 类型契约是 vendor/notebooklm 与下游接 Python 的唯一保障 |
| 3 | 所有可执行命令在仓根跑 | 各 toml / `.llmwiki/` / Vault 根都在仓根 |
| 4 | `uv sync` 后必须能 `uv run pytest -q` 全绿 | 基线必须可重现 |

## 测试纪律

| # | 规则 | 原因 |
|---|---|---|
| 5 | TDD：新增/修改功能先写测试，测试通过才算完成 | 行为只通过测试断言才稳定 |
| 6 | 无测试 = 未完成 | 包括"小改动 / 重构" |
| 7 | 涉及外部服务的改动，mock 绿不算完成，必须真服务连续 3 次成功 | mock 与真实协议会漂移 |
| 8 | E2E 跑出来的 boundary case 写进 `tests/e2e/run-real-e2e.sh` 注释 + 修代码 | 历史教训不能丢 |

## 安全 / 凭证

| # | 规则 | 原因 |
|---|---|---|
| 9 | 5 个 toml + `token/` + `.llmwiki/` + vendor session 必须 gitignored | secret 不进库 |
| 10 | 不要 `logger.exception(...)` 在带凭证路径上 | traceback 会拉带 token 的 URL/headers |
| 11 | 第三方 SDK 异常必须经 sanitized wrapper 包装 | boto/httpx 默认 repr 带 credential |
| 12 | commit 前 `git diff --cached \| rg -i 'sk-\|AIza\|xoxb-\|ghp_'` 应空 | 最后防线 |

## Git / 自动化

| # | 规则 | 原因 |
|---|---|---|
| 13 | `autopilot.toml` 默认 push 关闭 | 安全默认 |
| 14 | 禁 `git push --force`，必要时只能 `force-with-lease` | 不可逆覆盖远端历史 |
| 15 | 禁绕过 hooks（`--no-verify` / `--no-gpg-sign` / `commit.gpgsign=false`），除非用户明确要求 | hooks 是最后质量门 |
| 16 | autopilot 不替用户 push 到 GitHub | 用户偏好硬规（记忆 `feedback_no_github_push.md`） |
| 17 | 跨设备代码同步走 git push/pull，不用 scp | gitignored 文件除外 |

## Vault / 状态机

| # | 规则 | 原因 |
|---|---|---|
| 18 | 待处理笔记写 `raw/`，不要绕过 watcher 直接写 `wiki/` | 破坏状态机 |
| 19 | 不要手改 `frontmatter.artifacts:` | watcher / ingest 拥有该字段 |
| 20 | NotebookLM workspace key = vault-relative POSIX path（不是 stem） | 历史漂移已修；不要回退 |
| 21 | 所有写盘走 `vault.write_atomic` / `ingest.move_to_wiki` | 避免半态被读 |

## RAG / Gateway

| # | 规则 | 原因 |
|---|---|---|
| 22 | jieba 只走 sparse 路径；dense embedding 输入保持原文 | 分词破坏多语 embedding 语义 |
| 23 | indexer 走 PollingObserver，watcher 走 FSEvents | macOS FSEvents 不允许同路径双非递归 watch |
| 24 | RAG 注入两条路径都要测：LiteLLM hook + Gemini middleware | `/v1beta/.../generateContent` 不走 LiteLLM hook |

## 文档 / 上下文

| # | 规则 | 原因 |
|---|---|---|
| 25 | `AGENTS.md` / `CLAUDE.md` / `GEMINI.md` 由 `cli_context.py` 生成；不手改 | 单源真理 |
| 26 | 架构文档与源码冲突时信源码，并把 fix 回写到对应分层 md | 记忆/文档会漂移 |
| 27 | 新增模块同步更新 [INDEX.md](INDEX.md) 路由表 + 写对应分层 md | 索引不能与正文脱节 |

## 自检 checklist（合并前）

```
[ ] uv run pytest -q                            # 全绿
[ ] uv run wikictl doctor                        # 无 RED
[ ] uv run wikictl test-matrix --local-e2e       # 本地 E2E 通过
[ ] 改外部服务？ 跑 live E2E ≥3 次               # 项目硬规
[ ] git diff 没 secret pattern                  # rg -i 'sk-|AIza|xoxb-|ghp_'
[ ] 新增/改 task → 注册 + 测试 + 文档同步
[ ] frontmatter.artifacts 没手改
[ ] commit message 不引用 cfg.api_key 等字段
```
