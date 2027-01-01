# ADR-0015: 正式版 UI 设计系统（Atelier UI 2.0）

- **状态：** 已接受（Accepted）
- **日期：** 2026-12-14
- **阶段：** Phase 8（v0.6.0 · 正式版 UI）
- **相关：** [ADR-0013](0013-transitional-ui.md)、[AGENTS.md §5](../../AGENTS.md)、[ARCHITECTURE.md §3.2 / §4.1](../ARCHITECTURE.md)、[`frontend/src/styles/main.css`](../../frontend/src/styles/main.css)

## 背景

Phase 7 交付前的界面属于过渡期 UI（见 [ADR-0013](0013-transitional-ui.md)），长期迭代中暴露出五类结构性问题：

1. **视觉同质化与可读性约束**：长期采用暗色单主题配暖色强调色，缺乏层次分离；全站大量页面使用同款大方框网格堆砌。
2. **字体与图标体系散乱**：页面内混用过多字体与手写 SVG，且部分日期与中文文本误用等宽字体，缺乏排版节制。
3. **工作流与原型不区分**：入口页、全局资产索引、项目档案与高频任务工作台缺乏结构区分；Task 页面操作与产出查看被强行割裂。
4. **缺少全局效率挂载点**：缺少跨页面的快速检索入口（命令面板）与异步任务聚合面板，长文档 PDF 的知识库解析/切片状态表达也过于生硬。
5. **维护同步成本**：若单独维护一份冗长的 `DESIGN.md`，极易随迭代再次与真实代码产生两套事实源。

## 决策

1. **双主题体系（Alabaster Studio + Obsidian Slate）**：
   - 浅色默认 **Alabaster Studio**（暖雪花石膏纸面 `#f6f5f1` / `#ffffff`）+ 暗色 **Obsidian Slate**（深空石墨色阶 `#0f1219` / `#131720` / `#1b212e` / `#232a3a`），切换状态由 Pinia 持久化至 `localStorage`。
   - 统一采用**深钴蓝主色**（`--accent` `#2554ff` / `#6890ff`），并为知识资产分离独立语义色（成果翠绿 `--tone-emerald`、资料青蓝 `--tone-teal`、项目与技能紫罗兰 `--tone-violet`）。

2. **双动效语域（Dual-Register Motion）**：
   - **展示与导航语域**（今日桌面、项目画廊、命令面板、弹窗/抽屉）：允许克制的环境光感、弹簧反馈与渐入节奏。
   - **专注阅读语域**（三栏任务工作台、Markdown 对话与成果正文、切片检查器、文件预览）：严格保持静止、克制、零视觉干扰。

3. **双声部自托管排版 + 统一矢量图标**：
   - 严格收敛为「展示衬线（`Instrument Serif` + 中文宋体）+ 清晰无衬线（`Inter Variable` + 中文系统字体）」双声部主字体；`JetBrains Mono Variable` 严格限定于版本号、引用编号 `[S#]`、Token 计数、代码块与快捷键徽标，不得用于日期或装饰性英文小标。
   - 字体全部通过 `@fontsource` 本地打包（不依赖外部 CDN），图标统一为 `lucide-vue-next`。

4. **基础组件原语与页面差异化原型**：
   - 抽象 `frontend/src/components/ui/` 基础原语（`UiButton / UiBadge / UiTabs / UiField / UiEmpty / UiTable / UiSplitPane`）。
   - 明确区分四种页面原型：开放式**今日工作室桌面**（`HomeView`）、**高密度索引页**（`Tasks / Projects / Library / Artifacts / Skills`）、**项目档案页**（`ProjectDetailView`）、**三栏沉浸任务工作台**（`TaskView`：左资料上下文与任务切换 / 中对话流 / 右成果与配置检查器）。
   - 顶栏与任务工作台提供全局命令面板（`Ctrl+K`）与后台任务中心（`ActivityCenter`），并新增 `/artifacts` 成果馆（配合只读后端索引接口 `GET /api/v1/artifacts`，不改动数据库表结构）。

5. **设计原则归口 ADR，设计令牌归口代码**：
   - 不额外维护独立的 `docs/DESIGN.md`；设计原则与工程约定写死在本 ADR，颜色、字号、间距、阴影、动效曲线以 [`frontend/src/styles/main.css`](../../frontend/src/styles/main.css) 为唯一事实源。

## 后果

- **得到**：彻底统一的双主题视觉语言、更贴合 Local-first 工作空间的清晰信息密度、专注阅读与轻量导航分离、无外部字体网络依赖的离线可用性。
- **约束与注意事项**：
  - 所有组件必须使用语义 CSS 变量（`--bg-*`、`--text-*`、`--rule`、`--accent`、`--tone-*`、`--danger` 等），严禁在 `.vue` 中硬编码浅/暗单侧颜色值。
  - **禁止在 Vue `<style scoped>` 中编写 `:global(html[data-theme=...])` 规则**（Vue 编译阶段会剥离属性后代语义导致整页透明度或样式错乱）；需要主题差异时优先走 CSS 变量，或通过组件 Root class / Prop 控制。
- **重评估时机**：未来若引入正式的插件扩展区、工作流可视化画布或多主题自定义系统，需新增 ADR 并扩展原生 CSS Token 层级。

## 参考

- [`frontend/src/styles/main.css`](../../frontend/src/styles/main.css)
- [`frontend/src/stores/app.ts`](../../frontend/src/stores/app.ts)
- [`frontend/src/components/ui/`](../../frontend/src/components/ui)
- [`docs/archive/phase-8/README.md`](../archive/phase-8/README.md)

## 修订记录（2027-01-01）

- **v0.8.0**：新增侧边栏「工具库」页面（`/tools`）用于管理 MCP 连接器与逐工具审批策略。
- **v0.9.3–v1.0.0**：引入无样式无障碍原语 `reka-ui` 构建 `UiSelect / UiTooltip / UiPopover / UiSkeleton` 并将 `Modal.vue` 迁移至 `reka-ui` `Dialog`；正文渲染内核升级为 `markdown-it` + 按需懒加载 KaTeX + `highlight.js`。
