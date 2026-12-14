# Phase 8 归档：v0.6.0「正式版 UI（Atelier UI 2.0）」

> **状态：** 已交付（2026-12-14），冻结，只读。  
> **上游：** 阶段总览与后续计划见 [`docs/ROADMAP.md`](../../ROADMAP.md)；设计系统决策见 [`ADR-0015`](../../adr/0015-atelier-ui-system.md)；版本变更见 [`docs/CHANGELOG.md`](../../CHANGELOG.md)。

## 1. 要解决的问题

1. **视觉同质化与暗色压抑**：过渡期 UI 长期停留在单一暗色 + 暖琥珀配色的卡片网格形态，排版字体杂乱，缺乏交互反馈与层次区分。
2. **页面原型与核心骨架脱节**：今日入口、项目档案、资产索引与高频任务工作台结构雷同；Task 页面工作流被强行割裂在 Tab 中，缺少左/中/右并行视角。
3. **缺少高效检索与资产出口**：缺乏全局命令面板、后台知识库任务统一入口以及全工作空间只读成果索引。
4. **阅读与文档解析体验细节粗糙**：Markdown 引用块失效、代码块无法复制、成果标题多重重复、文件总览仍使用生硬的白色算式方框（`总页数 = 文本页 + OCR 页 | 切片`）。

## 2. 采用的手段

### 2.1 设计系统与基础原语
- 建立 **Atelier UI 2.0** 双主题设计系统：浅色默认 **Alabaster Studio** + 暗色 **Obsidian Slate**，主色深钴蓝配实体语义色（翠绿成果 / 青蓝资料 / 紫罗兰项目与技能）。
- 采用**双动效语域**：欢迎、项目、浮层富有动效表现力；任务对话、成果正文、切片检查维持绝对静止与专注。
- 引入自托管字体（`Inter Variable`、`Instrument Serif`、`JetBrains Mono Variable`）与 `lucide-vue-next` 图标；严格收敛为双声部正文/标题字体 + 技术遥测专用等宽字体。
- 抽取 `frontend/src/components/ui/` 原语库（`UiButton / UiBadge / UiTabs / UiField / UiEmpty / UiTable / UiSplitPane`）。

### 2.2 壳层、全局工具与差异化页面原型
- **应用壳层**：收拢侧边栏、毛玻璃顶栏、全局命令面板（`Ctrl+K` / `Cmd+K`，支持跨任务/项目/资料快速跳转）与顶栏后台任务中心（`ActivityCenter`）。
- **今日工作室桌面（`HomeView`）**：去方框化开放式编辑排版，聚焦问候、核心指标、可切换 7 日活跃/Token 柱状图与近期动态。
- **三栏沉浸任务工作台（`TaskView`）**：左侧 `TaskSourcesPane`（含可用资料、构成比例条与快捷任务切换）、中间 `ChatPanel`（瘦身遥测栏、悬停复制回答）、右侧可拖拽 `TaskInspectorPane`（成果阅读器与禅模式弹窗 / 任务配置）。
- **资产与详情页**：重构 `ProjectsView`、`ProjectDetailView`（档案卡 + 时间线/任务/资料/成果分区）、`TasksView`、`LibraryView`、`ArtifactsView`（联动行高亮 + 右侧预览抽屉）、`SkillsView`、`SettingsView`（视觉化主题切换）与 `NotFoundView`。
- **后端只读成果索引接口**：新增 `GET /api/v1/artifacts`（含 schema、repository、service 及单测，不修改数据库表结构）。

### 2.3 阅读精度与文件知识库可视化升级
- 重构 `FilePreviewModal` 中的 `FileIndexCard`：废弃白底加减方框与暗色硬编码色值，改为无框横向双区（4 阶段管线、PDF 文本层/OCR/失败比例条与图例 + 切片密度指标）。
- 修复 `markdown.ts` 中 `escapeHtml` 导致 `>` 引用失效的 Bug，补齐围栏代码块语言标识与一键复制、分割线及斜体渲染；单系列成果头合并并自动剔除正文冗余首行 H1。
- 清理零引用遗留组件（`TiltCard.vue`、`PageHeader.vue`、`KnowledgeProgressDock.vue`）。

## 3. 交付记录与参考提交

| 批次 | 内容 | 提交 |
|---|---|---|
| 后端契约 | 全局成果只读索引接口 `GET /api/v1/artifacts` 与前端 API 类型 | `1329c99` |
| 设计基座 | 双主题设计系统、自托管字体、图标与基础 UI 原语 | `b80d104` |
| 应用壳层 | 导航壳层、命令面板、后台任务中心与全套浮层交互 | `29a0d58` |
| 任务工作台 | 三栏任务工作台、对话流与成果检查器 | `9473f7b` |
| 全局页面 | 今日桌面与项目/资料库/成果馆/技能库/全部任务/设置页 | `3bd8117` |
| 细节打磨 | PDF 总览重构、Markdown 引用修复与代码复制、工作台信息瘦身、统一排版与冗余清理 | `24513a0`、`21b1002`、`b17e4bc` |

## 4. 验收结果

- **后端测试**：SQLite `pytest -m "not postgres"` **233 passed**（含新增成果索引 API 用例）。
- **前端构建与单测**：`vue-tsc --noEmit` 0 错误、`vitest run` **98 passed**（10 个测试文件，含 `ui.spec.ts` 与 `markdown.spec.ts`）、`vite build` 正常产出。
- **E2E 与双主题视觉核验**：Playwright `core-flow` 核心闭环通过；已逐页核对浅色（Alabaster Studio）与暗色（Obsidian Slate）下的今日桌面、任务工作台、文件总览弹窗、成果馆与项目档案视觉效果。

## 5. 非目标

- 移动端与小屏响应式适配（维持桌面优先定位）。
- 数据库表结构修改与 Alembic 迁移。
- 可视化拖拽编排画布、富文本所见即所得编辑器与自定义多主题配色市场。
