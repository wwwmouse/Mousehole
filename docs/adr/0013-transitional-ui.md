# ADR-0013: 过渡期 UI 不维护设计文档

- **状态：** 已被取代（Superseded by [ADR-0015](0015-atelier-ui-system.md)）
- **日期：** 2026-12-10
- **阶段：** Phase 7 后续
- **相关：** AGENTS.md §5、ARCHITECTURE.md §3.2

## 背景

UI 经历多轮重做，仍会继续调整；维护独立设计文档容易与代码脱节，且当前阶段重点是功能与数据治理。

## 决策

- 当前界面为过渡期实现，不维护 DESIGN.md / UI_GUIDE.md 等 UI 设计文档。
- 界面以 frontend/src 为唯一事实源；设计令牌在 frontend/src/styles/main.css。
- README 截图仅作展示，不构成规范；UI 变更后重新截图即可。
- 正式版 UI 由后续阶段单独处理，届时再建立设计文档。

## 后果

- 设计决策只存在于代码与提交历史；新人需要读代码理解 UI。
- 避免“文档与代码两套 UI”的漂移。
- 正式版 UI 阶段需要补一份设计文档（或重新引入 DESIGN.md）。
- README 截图需要随 UI 更新，否则会误导。

## 参考

- AGENTS.md §5 UI 说明
- ARCHITECTURE.md §3.2 前端核心模块

## 修订记录（2026-12-14）

- Phase 8（v0.6.0）正式版 UI（Atelier UI 2.0）交付，本决策被 [ADR-0015](0015-atelier-ui-system.md) 取代。
