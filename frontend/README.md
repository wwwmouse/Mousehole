# mousehole frontend (`v1.0.0`)

mousehole 前端工作台，基于 **Vue 3.5 + TypeScript + Vite 6 + Pinia + Vue Router 4** 构建，桌面优先。

## 技术栈与设计系统

- **核心框架**：Vue 3.5、TypeScript 5.7、Vite 6、Pinia 2、Vue Router 4
- **UI 与图标**：`reka-ui`（无障碍交互原语）、`lucide-vue-next`、Atelier UI 2.0 双主题（`Alabaster Studio` 浅色默认 + `Obsidian Slate` 暗色；设计令牌与基础组件样式统一维护在 `src/styles/main.css`）
- **字体**：`@fontsource-variable/inter`、`@fontsource-variable/jetbrains-mono`、`@fontsource/instrument-serif`
- **文档与富文本渲染**：`markdown-it` + `markdown-it-footnote`，按需懒加载 `katex`（数学公式）与 `highlight.js`（代码高亮），构建时独立分包

## 常用脚本

```bash
npm install

# 开发与构建
npm run dev                                   # 启动 Vite 开发服务器 (:5173)，代理 /api -> 127.0.0.1:8000
npm run typecheck                             # vue-tsc --noEmit 类型检查
npm run build                                 # 类型检查并构建生产产物到 dist/
npm run preview                               # 预览 dist/ 生产产物（同样代理 /api）

# API 契约同步与校验
npm run api:gen                               # 基于 src/api/openapi.json 生成 src/api/openapi.generated.ts
npm run api:check                             # 校验 OpenAPI 契约与生成类型保持一致

# 测试
npm run test:unit                             # 运行 Vitest 单元测试（watch 模式：npm run test:unit:watch）
npx playwright test e2e/core-flow.spec.ts     # 运行 Playwright E2E 核心流程测试（全量：npm run test:e2e）
```

开发与预览服务器默认将 `/api` 代理到 `http://127.0.0.1:8000`，可通过环境变量 `VITE_API_PROXY` 覆盖；前端客户端统一请求 `/api/v1`。

## 目录结构

```text
src/
  api/                  API 客户端、SSE 流式对话、endpoints、OpenAPI 生成类型与契约检查
  components/           通用组件及按领域拆分的子模块
    ui/                 Atelier UI 2.0 基础交互原语（基于 reka-ui 封装）
    chat/               流式对话面板、消息渲染、引用溯源、工具调用与审批卡片
    task/               任务工作台子面板与上下文管理
    artifacts/          成果阅读/编辑、版本 Diff、局部 AI 改写
    files/              文件列表、上传与绑定交互
    file-preview/       文档预览与页码/片段高亮定位
    library/            全局资料库与检索视图组件
    mcp/                MCP 工具服务配置与状态展示
    settings/           模型供应商、工作空间与偏好设置表单
    tools/              内置工具与外部工具展示
  composables/          可复用组合式函数（useChatStream, useFilePreview, useTaskWorkspace）
  directives/           自定义指令（reveal, stagger）
  router/               Vue Router 路由表（/, /projects, /tasks, /library, /artifacts, /skills, /tools, /settings）
  stores/               Pinia 跨页状态（app, knowledge）
  styles/               Atelier UI 2.0 主题令牌、全局样式与打印样式（main.css）
  types/                第三方模块类型补充声明
  utils/                错误标准化、格式化、Markdown/KaTeX、引用定位、Diff、SSE 与排序工具
  views/                页面级视图（Home, Projects, ProjectDetail, Tasks, Task, Library, Artifacts, Skills, Tools, Settings, NotFound）
```

## API 契约约定

- 所有请求均通过 `src/api/client.ts` 发往 `/api/v1`，后端统一错误信封 `{"error":{"code","message","details"}}` 会被规范化为 `ApiError`。
- 接口类型以 `src/api/openapi.json` 生成的 `src/api/openapi.generated.ts` 为契约基准；请勿手改生成文件，更新契约后运行 `npm run api:gen` 与 `npm run api:check`。

## 构建环境说明（`vite.config.mjs` 与 `VITE_ESBUILD_FALLBACK`）

- **标准环境（默认）**：正常本地开发、CI 与生产构建始终走标准 Vite + esbuild 工具链（完整压缩、依赖预构建与 vendor 分包），不会静默降级为未压缩产物。
- **受限沙箱环境（显式开启）**：在禁止带管道子进程（`spawn EPERM`）的受限 Windows 沙箱中，可显式设置 `VITE_ESBUILD_FALLBACK=1` 启用无 esbuild 回退路径：
  - 使用 TypeScript 编译器转译 `.ts` 与 Vue SFC 脚本；
  - 绕过 Vite 在 Windows 下触发的 `net use` 路径探测；
  - 关闭依赖预构建与代码压缩。
- 项目采用 `vite.config.mjs` 并在脚本中使用 `--configLoader native`，使配置文件在启用回退模式时可直接由 Node.js 原生加载，无需依赖 esbuild 打包配置。
