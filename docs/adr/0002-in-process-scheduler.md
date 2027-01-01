# ADR-0002: 单进程调度器，不引入消息队列

- **状态：** 已被取代（Superseded by [ADR-0022](0022-personal-workspace-focus-and-single-track-chat.md)）
- **日期：** 2026-11-22
- **阶段：** Phase 3
- **相关：** ARCHITECTURE.md §5、ADR-0011

## 背景

Phase 3 需要 Execution 的排队、状态机、取消与重试。单用户、本地、任务量小，引入 Redis/RabbitMQ 会显著增加部署与运维成本。

## 决策

- 调度器运行在 backend 进程内（进程内 Scheduler）。
- 任务状态、阶段、失败原因落 PostgreSQL；重启后从数据库恢复。
- 不引入消息队列、Redis 或独立 worker 服务。
- Phase 7 的知识库流水线改用 PostgreSQL SKIP LOCKED 队列（见 ADR-0011），仍不引入外部 MQ。

## 后果

- 部署简单：docker compose 即可。
- 进程重启会丢失内存中的调度态，需要依靠 DB 状态恢复；正在执行的任务可能被标记失败并等待重试。
- 无法横向扩展；多副本时会重复领取，需切换到 SKIP LOCKED 或外部 MQ。
- 长任务不能完全隔离，CPU 密集解析必须放线程池（已做）。

## 参考

- ARCHITECTURE.md §5 执行链路
- ADR-0011 知识库队列

## 修订记录（2026-12-22）

- `v0.9.2` 中 [ADR-0022](0022-personal-workspace-focus-and-single-track-chat.md) 彻底移除 `Execution` 模块与进程内调度器，所有任务单轨收敛至流式 Chat，本决策已被取代（知识库队列仍由 [ADR-0011](0011-knowledge-queue.md) 承载）。
