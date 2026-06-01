# L0-L1 · 命令行控制与配置中心详细规格说明

本规格说明书定义了 **LLM-Wiki** 控制层与配置层（L0-L1）的命令行工具链 `wikictl` 注册体系、上下文渲染引擎、多维健康诊断和自动化回归测试矩阵的代码级契约。

---

## ── CLI 子命令注册与路由树 ──

系统命令行入口定义于 [pyproject.toml](file:///Users/c/wiki/pyproject.toml) 中的 `[project.scripts]` 段，绑定到 [src/llmwiki/cli.py](file:///Users/c/wiki/src/llmwiki/cli.py) 的 `app` 对象：
```toml
[project.scripts]
wikictl = "llmwiki.cli:app"
```

### 命令组模块化设计
在 `cli.py` 中，子命令并非全部就地定义，而是通过 [cli_commands/](file:///Users/c/wiki/src/llmwiki/cli_commands) 文件夹进行模块化切分。

```mermaid
graph TD
    wikictl[wikictl APP] --> core[core 子命令]
    wikictl --> gateway[gateway 子命令组]
    wikictl --> im[im 子命令组]
    wikictl --> notecraft[notecraft 子命令组]
    wikictl --> rag[rag 子命令组]
    wikictl --> autopilot[autopilot 子命令组]
    wikictl --> graph[graph 链接审计]
    wikictl --> health[health / doctor / test-matrix]
```

#### 1. Core 级命令 (核心入口)
- **`wikictl init`**：由 `cli_commands/core.py:init` 实现。用于初始化当前目录为合法的 LLM-Wiki 知识库，自动生成 `raw/`、`wiki/`、`assets/`、以及 `.obsidian/` 配置，确保符合 Obsidian bidirection-link 短链接和附件路径配置。
- **`wikictl ingest <path>`**：由 `cli_commands/core.py:ingest` 实现。手动触发对指定 raw 笔记或文件夹的单向状态机迁移。
- **`wikictl status`**：由 `cli_commands/core.py:status` 调度，快速列出当前 raw/wiki 笔记数量、挂起任务总数。

#### 2. 分组命令子系统 (Sub-App Registrations)
系统子系统均采用子 App 注册机制，其子命令挂载在对应的子类上：

| CLI 命令组 | 绑定 Python 入口 | 模块源码位置 |
| :--- | :--- | :--- |
| `wikictl gateway` | `gateway_app` | [cli_commands/gateway.py](file:///Users/c/wiki/src/llmwiki/cli_commands/gateway.py) |
| `wikictl im` | `im_app` | [cli_commands/im.py](file:///Users/c/wiki/src/llmwiki/cli_commands/im.py) |
| `wikictl notecraft` | `notecraft_app` | [cli_commands/notecraft.py](file:///Users/c/wiki/src/llmwiki/cli_commands/notecraft.py) |
| `wikictl rag` | `rag_app` | [cli_commands/rag.py](file:///Users/c/wiki/src/llmwiki/cli_commands/rag.py) |
| `wikictl autopilot` | `autopilot_app` | [cli_commands/autopilot.py](file:///Users/c/wiki/src/llmwiki/cli_commands/autopilot.py) |
| `wikictl stt` | `stt_app` | [cli_commands/stt.py](file:///Users/c/wiki/src/llmwiki/cli_commands/stt.py) |
| `wikictl imagen` | `imagen_app` | [cli_commands/imagen.py](file:///Users/c/wiki/src/llmwiki/cli_commands/imagen.py) |
| `wikictl arxiv` | `arxiv_app` | [cli_commands/source_imports.py](file:///Users/c/wiki/src/llmwiki/cli_commands/source_imports.py) |
| `wikictl youtube` | `youtube_app` | [cli_commands/source_imports.py](file:///Users/c/wiki/src/llmwiki/cli_commands/source_imports.py) |

---

## ── Context Render 跨工具上下文引擎 ──

上下文渲染引擎由 [src/llmwiki/cli_context.py](file:///Users/c/wiki/src/llmwiki/cli_context.py) 驱动，主要为各种主流的 LLM Agent（如 Claude Code, Gemini CLI, Cursor）生成高度对齐的上下文描述。

### 1. 文件生成映射契约
该引擎维护以下文件映射：
- **主数据源**：`AGENTS.md` (主上下文，写入数据并在头部添加 `<!-- llmwiki:cli-context -->` 签名)
- **别名挂载**：`CLAUDE.md` 和 `GEMINI.md`。它们并不是复制品，而是通过 Python 的 `Path.symlink_to` 机制建立的**软链接（Symlinks）**。

### 2. 核心算法流 (Render Pipeline)
```python
def context_regen(vault_root: Path) -> None:
    # 1. 动态扫描 tasks/ 下注册的 task tags 列表
    tasks = _load_tasks()
    # 2. 渲染目录树。若系统安装有 tree 命令行工具，优先使用 tree -L 2，否则使用内置 _python_tree walk
    tree_str = _render_tree(vault_root)
    # 3. 模板字符串替换，生成最终 Markdown 内容
    content = _agents_md(vault_root, tasks)
    # 4. 安全写入 AGENTS.md（包含 fsync 确保写入物理磁盘）
    # 5. 自动维护 CLAUDE.md / GEMINI.md 的符号链接，如有残留非软链接文件则 unlink 后重建
```

---

## ── `doctor` 全面巡检健康契约 ──

`wikictl doctor` 巡检引擎定义在 [cli_commands/health.py:doctor](file:///Users/c/wiki/src/llmwiki/cli_commands/health.py)。它通过强类型检查保障本地开发和生产运行没有安全隐患。

### 1. 关键检查项与契约说明
```
[RED] - 致命错误。系统判定必须阻断当前启动，给出修复方案并返回退出码 1。
[YELLOW] - 警告项。不阻断运行，但可能在大流量或特定任务中产生异常。
[GREEN] - 正常通过。
```

- **Vault 物理目录结构**：必须包含 `raw/`、`wiki/`、`assets/`，且必须可读可写。
- **配置文件完整性**：依次扫描 `gateway.toml`、`im.toml`、`imagen.toml`、`stt.toml`、`autopilot.toml`。对于缺失文件，如果提供了默认模板则给出快速初始化建议（例如 `wikictl gateway init`）。
- **Git 自动驾驶安全性校验**：
  - 检查 `autopilot.toml` 的配置。如果启用 `[push] enabled = true`，强制检查是否定义了安全的 `remote` 和分支，且必须定义阻断硬推送（`--force`）的保护。
- **NotebookLM Session 状态**：
  - 检索 `.llmwiki/notebooks.json` 和 `.llmwiki/sources.json` 的有效性。
  - 读取 NotebookLM session cookie 是否过期。
- **RAG 离线索引服务检查**：
  - 验证本地 SQLite 数据库或本地 BM25 序列化文件是否可载入，且文件权限正常。

---

## ── `test-matrix` 自动化回归矩阵 ──

`wikictl test-matrix` 是本系统最核心的发布守卫门禁，代码位于 [cli_commands/health.py:test_matrix](file:///Users/c/wiki/src/llmwiki/cli_commands/health.py)。它采用分层门禁来执行集成验证。

### 1. 回归矩阵的分层组合

```
┌───────────────────────────────────────────────────────────────┐
│              Level 1: 离线单元测试 (Pytest Mocking)             │
│              Command: `uv run pytest -q -m "not e2e"`         │
├───────────────────────────────────────────────────────────────┤
│              Level 2: 本地轻量端到端 (Local E2E)              │
│              Command: `uv run pytest tests/e2e -m "not live"` │
├───────────────────────────────────────────────────────────────┤
│    [LIVE GATE] Level 3: 真实外部服务 E2E (Credential E2E)      │
│              Command: `uv run pytest tests/e2e -m "live"`     │
└───────────────────────────────────────────────────────────────┘
```

### 2. Live 真实服务运行红线 (STOP Gate)
- **不信 Mock**：在集成或修改 `notecraft`、`stt`、`imagen`、`gateway` 以及第三方 SDK 后，**单元测试里的 Mock Pass 没有任何证明力度**。
- **三连通准则**：必须通过 `wikictl test-matrix --live` 或 `pytest -m live` 对第三方 API 服务（Google Gemini, OpenAI, Whisper, R2 Storage 等）发起**连续 3 次以上的真实调用**，且全部成功。
- **退出契约**：如果这 3 次调用中出现任何一次由于密钥过期、网络抖动或解析异常导致的失败，回归矩阵均判定为 FAIL，禁止向用户汇报“改好了”。
