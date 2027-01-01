# ADR-0008: RAG 索引与向量：bge-m3 + PostgreSQL JSON，不引入 pgvector

- **状态：** 已接受（Accepted）
- **日期：** 2026-11-29
- **阶段：** Phase 6
- **相关：** DATA_MODEL.md §6、docs/archive/phase-6/README.md

## 背景

需要语义召回，但项目定位是本地优先、单机、少依赖；引入 pgvector 或外部向量库会增加部署与迁移成本。

## 决策

- **Embedding**：Ollama bge-m3（1024 维），本地推理，无外部 API 依赖。
- **向量存储**：chunk_embeddings.vector 以 JSON 存 PostgreSQL；不引入 pgvector、不引入外部向量数据库。
- **检索范围**：按当前 Task 可用文件过滤后再召回，避免跨文件污染。
- **SQLite**：仅测试路径；生产/开发使用 PostgreSQL。
- **规模策略**：先在应用层计算相似度；当单库 chunk 数或召回延迟超过阈值时，再评估 pgvector（触发条件，不在当前范围）。

## 后果

- 零新增基础设施，部署简单；向量与业务数据同库，事务一致。
- 相似度在应用层计算，chunk 数大时内存与 CPU 成本上升；当前 139 块规模可接受。
- JSON 向量占空间、无法用数据库索引加速；需要监控规模。
- 换 embedding 模型会导致全量重嵌入，必须版本化模型名。

## 参考

- DATA_MODEL.md §6 检索索引
- docs/archive/phase-6/README.md §4.2 RAG 预处理侧

## 修订记录（2027-01-01）

- **v0.9.2–v1.0.0**：Embedding 支持 Ollama 与 OpenAI `/v1/embeddings` 双协议，可通过 `data/runtime_services.json` 热配置并复用共享 `httpx.Client` 连接池；新增全局资料库跨文件检索接口（`POST /api/v1/rag/search`）；应用层相似度改用 Python 3.14 `math.sumprod`（约 3.9× 提速）；明确 `pgvector` 重评估阈值为单库切片超过 `20,000` 块或检索 P95 > `800ms`。
