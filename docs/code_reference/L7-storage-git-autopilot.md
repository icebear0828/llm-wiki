# L7 · 自动驾驶同步与 Git 安全网关规格说明

本规格说明书定义了 **LLM-Wiki** 存储与同步层（L7）的核心安全防护设计，深度剖析了防抖动非阻塞式 Git 自动驾驶事务、多重凭证泄漏阻断网关和基于 R2 CDN 的文件重试推送机制。

---

## ── GitAutopilot 安全防爆网关设计 ──

系统自动提交引擎由 [src/llmwiki/git_autopilot.py](file:///Users/c/wiki/src/llmwiki/git_autopilot.py) 驱动。在个人多设备同步场景下，自动 Stage/Commit 给用户带来极大便利，但也带来了将本地 API Token 或 R2 密钥误传至 GitHub 的巨大隐患。为此，系统设计了**最高安全级别的防误触/防泄漏过滤网关**。

### 1. 规则契约：拒绝清单绝对优先 (Denylist Wins Allowlist)
自动驾驶在扫描待提交文件时，实施三阶段过滤校验：

```
                              待提交候选文件 (rel_path)
                                         │
                 ┌───────────────────────┴───────────────────────┐
                 ▼                                               ▼
         [1. 拒绝清单过滤]                                [2. 准入清单过滤]
      (Denylist Matches?)                              (Allowlist Matches?)
                 │                                               │
        ┌────────┴────────┐                             ┌────────┴────────┐
        ▼                 ▼                             ▼                 ▼
     [命中]            [未命中]                      [命中]            [未命中]
        │                 │                             │                 │
        ▼                 ▼                             ▼                 ▼
   🚨 阻断 Staging     [继续]                       ✅ 允许 Stage    🚫 拦截 Staging
                    (进入下一校验)
```

- **第一阶段：拒绝清单校验 (`_is_denied_path`)**
  - **顶级敏感配置文件**：强制屏蔽 `r2.toml`、`autopilot.toml`、`im.toml`、`imagen.toml`、`gateway.toml`。
  - **环境变量与密钥文件**：匹配所有包含 `.env` 的文件，或以 `.pem`、`.crt`、`.key`、`.secret` 等结尾的典型证书密钥文件。
  - **启发式特征阻断**：若后缀属于代码/配置特征（`.toml/.json/.yaml/.txt/.ini/.cfg`），且文件名中包含 `token`、`secret`、`credential` 或 `key` 任何一个敏感词，**一律强力阻断**。
  - **vendor 软目录阻断**：强制拦截对第三方 submodule 目录 `vendor/` 下任何文件的 auto-stage。
- **第二阶段：准入清单校验 (`_is_allowed_path`)**
  - 仅放行 `raw/`、`wiki/`、`assets/`、以及 `.llmwiki/` 目录下的资产。
  - 仅放行根目录下的 `pyproject.toml`、`uv.lock` 和 `.md` 文件。

### 2. 防爆阻断退出契约
在调用 `git add` 之前，系统会解析 `git status --porcelain` 获得的待办，若在被拒绝清单（`denied`）中发现了任何一个敏感文件，**自动驾驶立即主动熔断，拒绝执行任何 commit 或 push 操作**，并在终端和日志中发出高危警报，确保密钥绝不流出本地。

---

## ── 5秒防抖与非阻塞式提交事务 ──

为了规避频繁写入文件时产生海量的琐碎 commit，`GitAutopilot` 在 watchdog 事件层设计了**带防抖机制的异步调度事务**：

```python
class GitAutopilot:
    def __init__(self, vault: Vault, cfg: AutopilotConfig) -> None:
        self._timer: threading.Timer | None = None
        self._lock = threading.Lock()
        self._debounce_seconds = 5.0  # 核心防抖窗口定为 5.0 秒

    def _bump(self) -> None:
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
            self._timer = threading.Timer(self._debounce_seconds, self._run_transaction)
            self._timer.start()
```

- **双防抖策略**：文件修改后，`label_watcher` 优先过滤 200ms 以内的文件读写事件。随后在 Git 保存层，由 `GitAutopilot` 实施 5.0 秒的累积防抖。如果在 5 秒内再次发生笔记资产更新，原定时器立刻作废，重新开启 5 秒窗口。
- **原子提交事务 (`_run_transaction`)**：
  1. 定时器被触发后，执行非阻塞式 `git status` 提取待 stage 列表。
  2. 经过安全网关判定，组装安全的文件名。
  3. 执行 `git add` 并通过 `git commit -m "[Auto] sync: wiki notes update"` 记录。
  4. **Push 策略**：若 `autopilot.toml` 中配置了 `[push] enabled = true`，系统才会发起远程推送。默认情况仅保证本地 Git 历史强一致，**绝不擅自越权执行强制推送（--force）**。

---

## ── R2 CDN 上传与重试容错契约 ──

对于多模态生成任务产出的海量富媒体资产（如音频 MP3、幻灯片 PDF），直接存入 Git 仓库会导致仓库体积无限膨胀。系统在 [src/llmwiki/r2.py](file:///Users/c/wiki/src/llmwiki/r2.py) 模块中集成了非对称 Cloudflare R2 对象存储推送服务。

### 1. 配置物理隔离
- `r2.toml` 存储于 Vault 根级，独立配置 `access_key_id`、`secret_access_key`、`endpoint_url` 和 `bucket` 桶名称。
- 该文件在 `GitAutopilot` 级被完全阻断，防止凭证在团队协作或开源时被意外同步。

### 2. 块上传与重试容错
- **上传机制**：采用 `boto3` 客服端，对所有 assets 附件建立唯一 Key 值（基于 `assets/<type>/filename`）。
- **容错降级**：若发生网络波动或 Cloudflare 响应超时（408/502/504），boto3 内置连接池会自动触发多级退避重试。若重试仍失败，Ingest 模块捕获该异常，无缝降级为**本地 Attachment 模式**（即不删除本地文件，在 markdown 头部回写 Obsidian 短链格式 `![[assets/path]]`），保障离线使用和极端的网络抗震能力。
