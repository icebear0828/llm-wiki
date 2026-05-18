# L0 · 控制层 / CLI

`wikictl` 是唯一公开命令面板。所有运维路径（init、start、status、doctor、test-matrix、上下文文件生成）都走这里。

## 源码

| 文件 | 职责 |
|---|---|
| `src/llmwiki/cli.py` | Typer app + 全部子命令注册 |
| `src/llmwiki/cli_context.py` | 生成 `AGENTS.md` / `CLAUDE.md` / `GEMINI.md` |
| `src/llmwiki/config.py` | 顶层配置入口（vault 发现、子配置加载） |

入口：`pyproject.toml [project.scripts] wikictl = "llmwiki.cli:app"`。

## 子命令分组

| 组 | 命令（示例） | 用途 |
|---|---|---|
| 仓库 | `wikictl init`, `wikictl doctor`, `wikictl test-matrix` | 初始化、健康、回归矩阵 |
| daemon | `wikictl daemon start/stop/status` | 拉起 watcher + indexer + IM + gateway |
| 子系统 init | `wikictl gateway init`, `wikictl im init`, `wikictl imagen init`, `wikictl stt init`, `wikictl autopilot init` | 写空 toml 模板 |
| 子系统 run | `wikictl gateway start`, `wikictl im http`, `wikictl im telegram` | 起单一进程 |
| Vault | `wikictl ingest <path>`, `wikictl graph audit` | 手工触发 raw→wiki / 链接审计 |
| RAG | `wikictl rag query`, `wikictl rag status`, `wikictl rag reindex` | 查询与运维 |
| Context | `wikictl context render` | 生成跨工具 agent 文件 |

实际命名以 `wikictl --help` 为准。

## 控制契约

- **vault 发现**：所有命令优先用 `Vault.discover(cwd)`，沿 git root 向上找；脚本里也尽量传 `Path` 而非依赖 cwd。
- **配置加载**：`gateway.toml` / `im.toml` / `imagen.toml` / `stt.toml` / `autopilot.toml` 都从 vault 根读。缺文件时给可恢复错误（"先跑 init"）。
- **退出码**：CLI 失败必须非零；测试用 `CliRunner` 断言 `exit_code`。
- **不修改用户 git config**：任何 CLI 子命令禁止 `git config --global`。

## test-matrix

`wikictl test-matrix` 是回归网关，组合：

- `uv run pytest -q`（mock 单测）
- 可选 `--local-e2e`（`tests/e2e -m "e2e and not live"`）
- 可选 `--live`（`tests/e2e -m "e2e and live"`，需凭证）

CI 走前两层；外部服务改动必须本地走 `--live` 并满足 3 连通（见 [90-testing.md](90-testing.md)）。

## doctor

`wikictl doctor` 巡检：vault 结构、4 toml 存在与权限、`vendor/notebooklm` 构建产物、NotebookLM session 文件、RAG 索引目录、autopilot 配置健全性。任何 RED 项必须修，不允许"已知 RED 跳过"。

## context render

`cli_context.py` 用单一模板生成：

- `AGENTS.md`（多 agent 共享）
- `CLAUDE.md`（Claude Code）
- `GEMINI.md`（gemini-cli）

修改时同步动模板与 `tests/test_cli_context.py`。手编生成文件不会持久（下次 render 被覆盖）。

## 测试

- `tests/test_cli.py`：子命令冒烟。
- `tests/test_cli_context.py`：上下文 render 快照。
- `tests/test_doctor.py`：健康项规则。
- `tests/test_test_matrix.py`：矩阵分支与组合参数。

## 风险点

- 子命令多 → 新增请放进 `cli.py` 的合适分组，并加 `test_cli.py` 冒烟。
- 配置默认值散落 → 各子系统 `config.py` 是真源，CLI 只读不重定义。
- 不要让 CLI 直接做长时间外部 IO；调度交给 daemon / task。
