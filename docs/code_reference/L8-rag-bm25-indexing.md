# L8 · 本地检索与混合 RAG 架构规格说明

本规格说明书定义了 **LLM-Wiki** 本地检索层（L8）的设计实现。解密了稠密向量检索（Dense Index）、高效分词稀疏检索（Sparse Index/BM25）、多路混合召回及去噪重排机制的代码级设计契约。

---

## ── 稀疏检索引擎：基于 BM25s 与 Jieba 中文分词 ──

系统通过 [src/llmwiki/rag/bm25_index.py](file:///Users/c/wiki/src/llmwiki/rag/bm25_index.py) 实现高准度关键词召回，以防御向量检索在特定技术名词、人名、代码函数名上容易发生的语义“幻觉”偏离。

### 1. 搜索引擎级 Jieba 分词与特征过滤 (`_tokenize`)
为了保证 BM25 倒排索引的纯净度，系统对中文及英文字符流进行严格的规范化过滤：
- **搜索引擎分词模式**：使用 `jieba.cut_for_search(text)` 对长词进行更细粒度的二次切分，大幅提高特定子词的检索覆盖度。
- **高精度标点与空白阻断**：遍历分词结果，通过 Python 内置 `unicodedata.category(first_char)` 分析首字符的 Unicode 字符属性大类：
  - **`Z`** (Separator)：空格、换行符等。
  - **`C`** (Other)：控制字符。
  - **`P`** (Punctuation)：句号、逗号、各种括号等符号。
  - 若命中上述三类，**立即抛弃**，不计入词表。
- **英文字符规范化**：通过 `isascii()` 判断。英文单词统一调用 `lower()` 小写化处理，消除大小写异同带来的检索精度漂移。

### 2. 多线程可重入安全锁
`BM25Index` 维护着本地的内存词袋。在并发（如 API Gateway 接口多路请求）读写时，系统设计了 **`threading.RLock()` 可重入排他锁** 机制：
- **重构防死锁**：当执行 `query` 读操作检测到索引标记为 `_dirty` 时，会就地触发 `_rebuild` 重新编译词袋。由于 `query` 本身在入口处已占有了当前线程的锁，普通的 `Lock` 会在 `_rebuild` 调用时发生死锁自毁；采用 `RLock` 机制允许同一个线程重入持锁，完美避免死锁漏洞。
- **并发锁粒度优化**：在批量重构 `reindex_all` 和单篇更新 `upsert` 时，**将极其消耗 CPU 的分词（`_tokenize`）运算剥离在 Lock 临界区外部**。在临界区内仅执行毫秒级的内存字典替换，将锁持有时间降到极限，保证高吞吐的 RAG 响应。

---

## ── 稠密检索引擎：ChromaDB 与 FastEmbed ──

稠密向量检索由 [src/llmwiki/rag/index.py](file:///Users/c/wiki/src/llmwiki/rag/index.py) 的 `_DenseIndex` 驱动。

### 1. 模型选择与本地轻量化
- **默认模型**：`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`
- **选用考量**：FastEmbed 官方提供的 e5 家族中文模型文件通常高达 2.2GB 以上。MiniLM 多语言模型仅 220MB，运行极快，且在 HNSW Cosine 空间里，中英文双语检索具备卓越的语义对齐能力，且免去了为 e5 拼接 `passage:/query:` 繁重前缀的开销。

### 2. ChromaDB 强一致增量更新
系统不会在每次启动时全量重扫向量库。在执行 Upsert 导入时，系统对比文件修改时间（`mtime`）进行智能抉择：
- 读取 ChromaDB 已存实体的 `metadata`。若本地文件的物理修改时间与数据库内的 mtime 相同，**自动略过向量重编码**。
- 若文件被修改，则仅针对该单篇执行 `fastembed` 重新计算并入库，保证了海量知识库下的极速同步性能。

---

## ── 多路混合检索融合 (Hybrid RAG & Rerank) ──

当 Gateway 网关收到推理用户的 Query 时，系统在 [src/llmwiki/rag/index.py:query](file:///Users/c/wiki/src/llmwiki/rag/index.py#L300) 中对稀疏和稠密检索结果进行**多路合并**：

```
                              用户 Query 提问
                                     │
                 ┌───────────────────┴───────────────────┐
                 ▼                                       ▼
       [Dense 向量检索 (Chroma)]               [Sparse 文本检索 (BM25)]
         Cosine 相似度打分                       BM25 倒排词频打分
                 │                                       │
                 ▼                                       ▼
          候选 Hit A 列表                         候选 Hit B 列表
                 │                                       │
                 └───────────────────┬───────────────────┘
                                     ▼
                              [双路多路归并]
                           ID 去重与 Score 归一化
                                     │
                                     ▼
                              [相关性去噪过滤]
                                     │
                                     ▼
                            Top-K 截断返回作为 Context
```

### 1. 评分归一化与归并
- **多路去重**：由于两个索引对同一篇文档打分体系完全不同（Chroma 返回 Cosine 距离，BM25 返回对数相似分数），系统通过文档唯一相对路径 `rel_path` 作为 Primary Key 进行去重融合。
- **混合重排序策略**：在默认融合状态下，依据两路 Hits 的相关性分阶对候选集进行权重调和，得到归一化的综合置信度 Score。

### 2. 垃圾碎片清洗与去噪
- **去噪阈值 (Filtering)**：融合后的综合相关性得分，若低于设定的最低相关性阈值，系统会在 Top-K 截断前**将其强行物理剔除**，防止检索出完全不沾边的低质量噪声，干扰大模型的生成质量。
- **Snippet 分块压缩**：为防止单篇 note 正文过长（超出上下文窗口），系统提供智能 Snippet 分块算法 `_make_snippet`，将正文清洗为空格平铺流，提取核心高频句段压缩在 400 字以内作为召回卡片。
