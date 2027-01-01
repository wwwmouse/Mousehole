# ADR-0011: 知识库队列：SKIP LOCKED + worker 心跳

- **状态：** 已接受（Accepted）
- **日期：** 2026-12-01
- **阶段：** Phase 7
- **相关：** docs/archive/phase-7/README.md §5.2、ADR-0002

## 背景

索引早期是单线程后台任务：大 PDF 看不到页数与分流，失败没有原因，进程重启后任务卡死。需要可观测、可恢复、可重试的队列。

## 决策

- **状态机**：index_jobs 扩展为知识流水线任务：pending → running → completed / failed / cancelled；阶段 queued → prepare_pages → normalize → chunk → embed → done。
- **领取**：PostgreSQL FOR UPDATE SKIP LOCKED；worker 线程池 + 心跳 + 失联回收。
- **页级进度**：total / processed / current_page / current_route / native_pages / ocr_pages / failed_pages；处理中逐页更新。
- **失败语义**：失败码 + 中文重试建议；取消 ≠ 失败；重试有退避窗口。
- **前端**：Library 浮窗（常态隐藏）显示阶段、页数、分流、切片进度、失败原因与建议，支持取消/重试。
- **SQLite**：仅测试路径。

## 后果

- 依赖 PostgreSQL 的 SKIP LOCKED；SQLite 下只能测逻辑，不能测并发领取。
- 多副本调度未做；若要多副本，需保证 worker 心跳与回收的时钟一致。
- 重启后任务可恢复；正在处理的任务可能被回收重试，需要幂等。
- 队列状态只能由 worker 修改，前端只读。

## 参考

- docs/archive/phase-7/README.md §5.2 状态机与队列
- ARCHITECTURE.md rag/queue.py claim、rag/worker.py

## 修订记录（2027-01-01）

- **v0.6.1 / v1.0.0**：`v0.6.1` 统一 `prepare_pages` 与 `index` 入队入口；`v1.0.0` 将租约续期升级为原子条件更新（`UPDATE ... WHERE locked_by = :worker_id`）并通过迁移 `w3x4y5z6a7b8` 新增 `uq_index_jobs_active_file` 部分唯一索引防重复入队；原关联的 [ADR-0002](0002-in-process-scheduler.md) 已被 [ADR-0022](0022-personal-workspace-focus-and-single-track-chat.md) 取代。
