# L5 · 调用工具层

llmwiki 的"工具"分四类：**task/* registry**（json-schema 类比的输入契约）、**skills**（领域操作）、**外部服务客户端**（STT / Imagen）、**RAG 上下文工具**（文件 + 缓存）。

## 1. task/* registry

`src/llmwiki/tasks/__init__.py: TASK_REGISTRY` 是单源真理：

```python
TASK_REGISTRY: dict[str, TaskFn] = {
    "audio": audio.run, "report": report.run, "slides": slides.run,
    "video": video.run, "flashcards": flashcards.run,
    "transcribe": transcribe.run, "gen-image": gen_image.run,
    "source-add": source_add.run, "quiz": quiz.run,
    "infographic": infographic.run, "data-table": data_table.run,
    "chat": chat.run, "arxiv": arxiv.run, "youtube": youtube.run,
}
```

每个 task 的"json schema"是：

| 字段 | 来源 |
|---|---|
| 输入 | `note: NoteLike`（frontmatter + body 经 `tasks/_types.py` 协议化） |
| 副作用边界 | 写 `assets/<task>/<...>`, 更新 `frontmatter.artifacts`, 创建/复用 NotebookID |
| 返回 | `dict[str, Path]`（产物路径，供 ingest 校验） |
| 触发器 | `raw/<note>.md` frontmatter `tags: [task/<name>]` |

注册新 task：

1. 在 `src/llmwiki/tasks/<name>.py` 实现 `def run(note: NoteLike, ...) -> dict[str, Path]`。
2. 在 `__init__.py` 注册名 → 函数。
3. 在 `notecraft.py: _EXPECTED_EXTS` 加扩展名（如果走 vendor）。
4. 写 `tests/test_<name>_task.py` + 必要时在 `tests/e2e/run-real-e2e.sh` 加一组。

## 2. skills/wikicraft

`skills/wikicraft/SKILL.md` 是个 Claude Code skill，定位"内容编织"：

- 把 `raw/` 笔记吸收进 `wiki/` 的双向链网；
- 维护 alias、source provenance、wikilink 完整性；
- 子命令：absorb / weave / find-missing / audit / cleanup。

边界：

- **不替代** `wikictl ingest`（机械搬运）。
- **不替代** task/*（多模态产物生成）。
- **不直接** 写 wiki/ 跳过 watcher 状态机 —— skill 也走 vault 接口。

详细行为约定见记忆 `wikicraft_skill.md`。

## 3. 外部服务客户端

| 客户端 | 文件 | 协议 |
|---|---|---|
| STT (Whisper) | `stt/client.py`, `stt/config.py` | OpenAI Whisper API 兼容（含自部署 endpoint） |
| Imagen | `imagen/client.py`, `imagen/config.py` | OpenAI Images / Gemini Images |

模式：

- `config.py` 拉 toml → dataclass；
- `client.py` 抽到一个 `Client.transcribe(...)` / `Client.generate(...)`；
- 失败用 sanitized 异常（不带 token）；
- 给 task wrapper：`tasks/transcribe.py`、`tasks/gen_image.py`。

测试：

- `tests/test_stt_client.py`、`test_stt_cli.py`（mock httpx）。
- `tests/test_imagen_client.py`、`test_imagen_cli.py`（mock）。
- Live：`tests/e2e/test_live_stt_e2e.py`、`test_live_imagen_e2e.py`，连真服务，**3 连通**。

详细决策（CDN/TLS flake、扩展名探活）见记忆 `im_stt_imagen.md`。

## 4. RAG 工具：file + cache

`rag/` 是"用文件做工具调用结果缓存"的典型：

| 组件 | 文件 | 类比 |
|---|---|---|
| Dense | `rag/index.py: _DenseIndex` | Chroma + MiniLM 多语 embedding（CN+EN） |
| Sparse | `rag/bm25_index.py` | jieba 分词 + bm25s |
| 融合 | `rag/index.py: WikiIndex` | RRF（Reciprocal Rank Fusion） |
| 索引服务 | `rag/indexer_service.py` | PollingObserver 增量更新 |

设计原则（详见记忆 `rag_hybrid_design.md`）：

- **jieba 只走 sparse 路径**；dense embedding 输入保持原文，不分词。
- **PollingObserver 而非 Observer**：避免与 LabelWatcher 在 wiki/ 上抢 FSEvents 非递归 watch（macOS 限制）。
- **mtime 短路**：indexer 跳过 mtime 未变文件。
- **orphan cleanup**：删除的笔记同时清理 Chroma + BM25。
- **score 归一化** 后再做 RRF。

工具调用面板：

- 命令行：`wikictl rag query <q>`, `wikictl rag status`, `wikictl rag reindex`。
- 编程：`from llmwiki.rag.index import get_index; idx.search(q, k=5)`。
- 翻译层注入：见 [40-translation-layer.md](40-translation-layer.md)。

测试：

- `tests/test_rag_index.py`、`test_bm25_index.py`、`test_rag_indexer_service.py`、`test_rag_callback.py`、`test_rag_cli.py`。
- `tests/test_daemon_indexer_wiring.py`：daemon 启动时正确挂 indexer。

## 测试矩阵（本层）

| 子层 | mock 单测 | live E2E |
|---|---|---|
| task registry | `test_tasks.py`, `test_*_task.py` | `tests/e2e/run-real-e2e.sh` |
| skills/wikicraft | （内容任务，多走人审） | 通过 RAG 查询验证 |
| STT/Imagen | `test_stt_*`, `test_imagen_*` | `test_live_stt_e2e.py`, `test_live_imagen_e2e.py` |
| RAG | `test_rag_*` | local e2e in daemon |

## 风险点

- task 越多越容易让 ingest / vault 漏校验某种产物 → 新任务务必跑 `wikictl graph audit`。
- jieba 第一次加载会 build prefix dict（已 `setLogLevel(60)` 静音）；冷启动延迟在 indexer 服务上可见。
- Chroma 模型本地下载体积大；改 embedding 模型要权衡冷启动 + magnitude（详见 `rag_hybrid_design.md`）。
- skill / task / wikictl 三条入口都能动 wiki/；都必须经 `vault` 接口，不要自创路径。
