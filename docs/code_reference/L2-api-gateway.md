# L2-L4 · 对外 API 与 RAG 智能路由网关规格说明

本规格说明书定义了 **LLM-Wiki** 对外 API 与网关层（L2-L4）的核心设计，包括基于 LiteLLM 的多模型协议转发网关、基于 ASGI 的 Gemini 协议逆向中间件、以及多模态消息网关（Telegram / HTTP Endpoint）的代码级流转机制。

---

## ── LiteLLM 模型网关与 Dynamic Shim 机制 ──

系统通过 [src/llmwiki/gateway/litellm_config.py](file:///Users/c/wiki/src/llmwiki/gateway/litellm_config.py) 动态渲染 LiteLLM 所需的 `config.yaml`。为了允许 LiteLLM 在其隔离的 YAML 加载沙箱中正常引用系统内部的 RAG 回调实例，本系统设计了 **RAG Shim 机制**。

### 1. RAG Shim 动态生成
- **产生背景**：LiteLLM 的回调模块加载器（`litellm.proxy.types_utils.utils.get_instance_fn`）在解析回调字符串时，必须基于配置文件所在目录。
- **解决机制**：在调用 `write_config` 时，系统在输出 YAML 文件的同级目录下，同步释放一个极轻量的 Python 模块 `llmwiki_rag_shim.py`，其内部只含有一行：
  ```python
  from llmwiki.gateway.rag_callback import rag_instance  # noqa: F401
  ```
- **回调路径绑定**：将 LiteLLM 的 `callbacks` 配置项硬编码指向 `llmwiki_rag_shim.rag_instance`，从而在 LiteLLM 进程启动加载配置时，完美切入系统本地的 RAG 服务。

---

## ── RAG Context 注入设计与 ASGI 拦截状态机 ──

系统对传入的推理请求分为两大核心路由路径以提供 RAG 支持：

```
                              推理请求 (POST /chat/completions)
                                             │
                       ┌─────────────────────┴─────────────────────┐
                       ▼                                           ▼
             [路径 A: OpenAI / Anthropic]                      [路径 B: Gemini]
                       │                                           │
                       ▼                                           ▼
              LiteLLM CustomLogger                      GeminiRAGMiddleware (ASGI)
             (rag_callback.py Hook)                     (gemini_middleware.py Hook)
                       │                                           │
                       └─────────────────────┬─────────────────────┘
                                             ▼
                                     提取 Query 检索词
                                             │
                                             ▼
                                     BM25 倒排索引检索
                                             │
                                             ▼
                                    装配 & 重新注入 Prompt
```

### 1. 路径 A (OpenAI & Anthropic)：`rag_callback.py`
通过接入 LiteLLM 的 `CustomLogger` (由 `litellm.integrations.custom_logger` 派生)，在模型推理前执行回调注入。
- **Query 提取**：从 `messages` 列表的最后一个 `user` 角色的 `content` 中，逆向递归解构提取出纯文本（支持 text parts 嵌套数组解构）。
- **工具调用避险**：`_has_tools` 检测。若请求中带有 `tools`、`functions` 或非空的 `tool_choice`，系统判定该调用为特定智能体工具链，**强制跳过 RAG 注入**，以防污染工具参数。
- **强制跳过标头**：客户端可通过在 Headers 中携带 `x-llmwiki-skip-rag: true` 来单次绕过 RAG 检索。

### 2. 路径 B (Gemini 协议逆向伪装中间件)：`gemini_middleware.py`
- **问题定义**：LiteLLM 独有的 Google Endpoints （如 `:generateContent`）是由专门的 Fast API 路由处理的，**完全绕过了 `pre_call_hook` 拦截钩子**。
- **中间件设计**：`GeminiRAGMiddleware` 作为一个纯粹的 ASGI 中间件拦截器。
- **非阻塞式 Body 注入流**：
  1. 通过 `_read_body(receive)` 完整、非阻塞地消费 HTTP Request 的二进制 Chunks。
  2. 解析 JSON Body，并应用 `_extract_query_from_contents` 检索 Gemini 规范中的 `contents` 消息体。
  3. 执行本地 RAG 检索，利用 `_inject_gemini` 将格式化好的上下文文档作为前置 system/user info 编织进请求的 parts 结构中。
  4. 采用 `_replay_receive` 生成一个新的 `ASGIReceive` 闭包重播流。由于 Body 长度发生改变，必须调用 `_replace_content_length` 重新计算并注入正确的 `content-length` 头部。
  5. 将更新后的 ASGI Scope 和重播流传导给后续的 FastAPI / LiteLLM 处理层。

---

## ── 多模态 IM 消息与通知网关 ──

外部消息网关（L2）主要负责将外界输入（Telegram / HTTP Ingest）引入 Vault 流水线中，源码位于 [src/llmwiki/im/](file:///Users/c/wiki/src/llmwiki/im/)。

### 1. HTTP Endpoint 摄入契约 (`im/http_endpoint.py`)
- **路由入口**：`POST /ingest`
- **输入多态支持**：
  - **JSON 文本**：自动提取 `title`、`content` 和 `source`，通过 `Vault` 以 `im-{timestamp}.md` 的格式写入 `raw/` 目录。
  - **Multipart 音频文件**：若上传的为音频类型（符合 `_VOICE_EXTS` 后缀扩展名过滤），则先将音频落地于 `assets/` 附件区，随后生成带有 `#task/transcribe` 和 `#task/audio` 标签的 pending 笔记写入 `raw/` 以触发下级 Pipeline。

### 2. Telegram Bot 全双工适配器 (`im/telegram_bot.py`)
- **后台异步调度**：采用 `python-telegram-bot` 的守护轮询机制，利用 `wikictl im telegram` 命令拉起。
- **核心命令契约**：
  - `/start`：激活会话，进行密钥验证。
  - `/query <text>`：将检索词转发给 RAG 模块，直接实时格式化 markdown 输出回答。
  - 直接发送音频消息（Voice/Audio Message）：Bot 自动下载 TG 服务器上的临时音频，存入 `assets/`，自动构造待转写卡片并落库至 `raw/`。
