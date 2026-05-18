# L3 · 翻译层（OpenAI ↔ Anthropic ↔ Gemini）

把外部三家 LLM 协议折叠到一个 LiteLLM proxy 后面 + 在请求过程中注入 RAG 上下文。

## 组成

| 文件 | 职责 |
|---|---|
| `gateway/litellm_config.py` | 把 `gateway.toml` 渲染成 LiteLLM `config.yaml` |
| `gateway/launcher.py` | 装配 ASGI app：LiteLLM proxy + Gemini middleware + RAG shim |
| `gateway/rag_callback.py` | LiteLLM CustomLogger，pre-call 注入 RAG 上下文 |
| `gateway/gemini_middleware.py` | ASGI middleware，截 `/v1beta/.../generateContent` 注入上下文 |

## Provider 表

`PROVIDER_PREFIX`（`litellm_config.py`）：

```python
{ "openai": "openai",
  "anthropic": "anthropic",
  "gemini": "gemini",
  "openrouter": "openrouter" }
```

每个 backend 的 model 都被渲染成：

```yaml
- model_name: <model>
  litellm_params:
    model: <prefix>/<model>
    api_base: <optional>
    api_key: <toml api_key 或 "dummy">
```

LiteLLM 用 prefix 路由到正确 provider；`api_base` 用于自部署反向代理。

## RAG 注入：两条路径

### A. LiteLLM 客户端协议（OpenAI / Anthropic）

走 `rag_callback.py: rag_instance`。LiteLLM `proxy_logging_obj.pre_call_hook` 在请求落到 provider 前调它：

- 识别 call_type ∈ `_COMPLETION_CALL_TYPES`（含 `anthropic_messages`）。
- 抽 messages 末轮 user content → 当作 query → 命中 RAG → 拼成 system 注入。
- 注入跳过条件：query 短于 `LLMWIKI_RAG_MIN_Q`、检索为空、关闭 flag。

LiteLLM 把 callback 字符串当成相对 yaml 的文件解析；为复用包内实例，`litellm_config.py` 在 yaml 旁写 `llmwiki_rag_shim.py`，shim 只 `from llmwiki.gateway.rag_callback import rag_instance`。

### B. Gemini 原生路径

`/v1beta/models/{model}:generateContent` 不走 LiteLLM 的 pre-call hook（不同 router）。所以用 ASGI middleware 直接拦请求体：解 body → 取 `contents[-1].parts[*].text` → 同样 RAG 命中 → 把检索片段塞到 `system_instruction` 或最后一轮 user content。

详细决策见记忆 `rag_gateway.md`。

## 翻译职责边界

LiteLLM 已经负责：

- OpenAI ↔ Anthropic ↔ Gemini ↔ OpenRouter 协议互转
- streaming 转换
- tool / function-calling 协议归一

我们不重复做。我们只做：

- yaml 渲染（toml → LiteLLM model_list）
- RAG 注入
- secret 脱敏的日志

## 环境变量

| 名 | 含义 | 默认 |
|---|---|---|
| `LLMWIKI_GATEWAY_YAML` | 渲染后的 LiteLLM yaml 路径 | server.start 注入 |
| `LLMWIKI_RAG_ENABLED` | 关 RAG 注入 | `1` |
| `LLMWIKI_RAG_TOP_K` | 召回数 | gateway.toml |
| `LLMWIKI_RAG_MIN_Q` | 注入最短 query 长度 | gateway.toml |

## 测试

- `tests/test_litellm_config.py`：yaml 渲染快照。
- `tests/test_litellm_config_with_rag.py`：shim 文件生成 + callback 引用。
- `tests/test_rag_callback.py`：pre-call hook 拼接逻辑、call_type 过滤。
- `tests/test_gemini_middleware.py`：ASGI middleware 拦截 + 注入。
- `tests/e2e/test_gateway_skeleton_e2e.py`：真 gateway 起来路由可达。
- **Live**：用真 OpenAI/Anthropic/Gemini key 各跑 ≥3 次成功，确认两条注入路径都生效。

## 风险点

- LiteLLM 版本升级常改 `pre_call_hook` 签名 / `call_type` 枚举；升级时跑 `test_rag_callback.py` 全套。
- middleware 顺序：Gemini middleware 必须在 LiteLLM ASGI 之前，否则被吞。
- prompt 注入 RAG 时 system message 拼接顺序与现有 system 冲突 → 测试要覆盖"用户已经传了 system" 的场景。
- 不要让翻译层依赖 vault 写（只读 RAG 索引）；写盘是 L6 的事。
