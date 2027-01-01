# ADR-0014: RAG 混合召回增加独立词法通道

- **状态：** 已接受（Accepted）
- **日期：** 2026-12-13
- **阶段：** Phase 7（v0.5.1 补丁）
- **相关：** ADR-0008（索引与向量）、ADR-0009（召回与重排）、ADR-0010（评测）、ARCHITECTURE §5.2.1/5.2.3

## 背景

向量召回擅长语义，但对精确符号（课程编号、模型名、API 名、版本号）区分度低：`CS301` 与 `CS201` 在 embedding 里几乎同义。旧实现还有两个叠加问题：

1. `keyword_score` 只在 `top_k` 截断**之后**参与 rerank；精确命中若向量排名在 top_k 之外，根本没机会进入候选池。
2. 纯字符 bigram 处理拉丁编号：`CS301` 与 `CS201` 共享 `CS`、`01`，误匹配率 50%。

结果：文档里有 `CS301`，回答却说“资料中未找到”，且这种召回失败是静默的。

## 决策

- **词法分拆成两路**：
  - `_tokens`：字母数字词元（`cs301`、`v0.5.0`、`3.14`），casefold + 去尾部标点，集合交集；编号不做 bigram。
  - `_cjk_bigrams`：只对 CJK 段做 bigram，不引入 jieba 等分词依赖。
  - `keyword_score` 组合两路命中率；中文与编号混合时取加权/平均。
- **词法作为一级召回列表**：`retrieve_many` 对 `heading_path + text` 计算词法分，只对 `score > 0` 的块排序；与每个 query 的向量列表一起进 RRF。
- **RRF**：`score(d) = Σ 1/(k + rank_i(d))`，`k` 默认 60（Cormack et al. 2009），可由 `RAG_RRF_K` 覆盖。
- **零 schema 变更**：词法完全在应用层计算，不改 `file_chunks`/`chunk_embeddings`，PostgreSQL 与 SQLite 兼容。

## 后果

- 精确编号/专有名词即使向量排名靠后，也能进入候选池；这是本次改动的核心收益。
- 词法只有**一个列表**，多 query 时相对向量（Q 个列表）权重较低；常见中文 bigram 可能带来噪声，必要时加最低分阈值或截断词法候选。
- **候选池 ≠ 最终上下文**：`rerank` 仍是 `0.75 × vector + 0.25 × keyword`，低向量精确块可能被高向量块压掉；端到端收益需评测确认（ADR-0010）。
- 不改变存储与迁移；新增 `RAG_RRF_K` 配置项。
- 新增 `backend/tests/test_rag_retriever.py`（4 条）：编号区分、低向量词法捞回、零匹配保持向量顺序、`rrf_k` 校验。

## 参考

- `backend/app/modules/rag/retriever.py`
- `backend/tests/test_rag_retriever.py`
- ARCHITECTURE §5.2.1 Chat 链路、§5.2.3 索引与召回
- ADR-0010 评测基线：Recall@20 13/15、context 14/15

## 修订记录（2027-01-01）

- **v0.8.2**：原「后果」中记录的两项局限已解决——多查询向量通道在 RRF 融合中按 `1/M` 归一化以与词法通道保持 1:1 均衡；`reranker.py` 保留 RRF 共识分并将 QA 人工补丁改为 `×1.15` 比例加权；新增 `_CompiledLexicalQuery` 预编译 C 级 bigram 匹配。
