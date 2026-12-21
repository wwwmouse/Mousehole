# mousehole

> 面向个人用户的 **Local-first AI Workspace**：把资料、任务、执行过程和成果沉淀在同一个持续存在的工作空间里；同时定位为「强主张内核 + 薄扩展缝」的可扩展 AI 工作台基座，既可开箱自用，也可快速孵化垂直 AI 应用场景。

**状态：v0.9.1 已交付（Phase 10「外部连接能力 · MCP Client」+ 单循环流式 Agent 重构、OCR 重解析闭环与双层 RAG 评测基线）：统一流式 `tool_call_delta` 单循环 Agent（零厂商特判、`MAX_TOOL_ROUNDS` 预算收口、副作用审计不可擦除）、零依赖标准 MCP Client、侧边栏「工具库（`/tools`）」、对话流交错渲染与审批防误关、安全 Markdown 外链、非思考视觉 OCR 默认模型与失败页一键重解析、`EmbeddingClient` 连接池复用、可复用双层 RAG 评测脚本，以及覆盖 SQLite / PostgreSQL 62 用例 / 前端的 GitHub Actions CI。** 后续阶段规划见 [演进路线](docs/ROADMAP.md)，变更记录见 [CHANGELOG](docs/CHANGELOG.md)。

## 核心闭环

```text
创建 Project → 上传多份资料 → 创建 Task → 组织上下文
      → 模型分析 → 生成独立版本化 Artifact → 重启后继续复用
```

- Workspace → Project → Task → Execution → Artifact；
- File 提供资料，Conversation 记录交流；
- 纯本地优先，数据默认保存在本机。

## 界面预览

| Home | All Tasks |
| --- | --- |
| ![Home](docs/assets/home.png) | ![All Tasks](docs/assets/all-tasks.png) |

| Projects | Task |
| --- | --- |
| ![Projects](docs/assets/projects.png) | ![Task](docs/assets/task.png) |

## 快速开始（Docker，推荐）

### 第一次启动

前提：安装并启动 Docker Desktop；本机 8090 端口可用。

```powershell
cd E:\VScode\Mousehole
copy .env.example .env        # 环境变量模板；.env 不入 Git
docker compose up -d --build  # 构建镜像并后台启动全部服务
```

打开 **http://localhost:8090**。首次启动会自动执行数据库迁移并创建默认 Workspace。

首次使用还需要在 **Settings** 配置 Provider（DeepSeek / OpenAI / Ollama）并点「测试连接」；API Key 保存在本机 `data/provider_config.json`，接口只返回掩码。

> Docker 模式连接宿主机 Ollama 时，地址用 `http://host.docker.internal:11434`；本机直跑 backend 时用 `http://127.0.0.1:11434`。`OLLAMA_BASE_URL` 在 `.env` 中配置。

### 日常使用（重点）

**第一次启动成功后，以后只需要保证 Docker Desktop 正在运行，然后打开 8090 即可，不用敲任何命令。**

- 三个容器都使用 `restart: unless-stopped`，Docker 启动时会自动恢复；
- 如果执行过 `docker compose stop` 或 `down`，需要执行一次 `docker compose up -d`；
- 改代码后需要 `docker compose up -d --build`；
- 永远不要执行 `docker compose down -v`（会删除数据库卷）。

### 常用 Docker 命令

```powershell
docker compose up -d --build   # 改代码后：重建镜像并启动
docker compose up -d           # 启动已有容器（不重建）
docker compose ps              # 查看容器状态与端口
docker compose logs -f backend # 跟踪后端日志
docker compose stop            # 停止容器，保留数据
docker compose start           # 启动已停止的容器
docker compose down            # 删除容器，保留数据卷
```

- 只更新 Docker Desktop：容器通常会自动恢复；没起来就执行一次 `docker compose up -d`；
- 更新代码：`docker compose up -d --build`；
- 更新 PostgreSQL 镜像（可选）：先备份，再 `docker compose pull postgres`、`docker compose up -d`。

### 开发模式（热更新）

生产模式和开发模式共用 project name 与数据卷，**不要同时启动**。

```powershell
docker compose down
docker compose -f docker-compose.dev.yml up -d
# 前端 http://localhost:5173，后端 http://localhost:8000，保存代码自动热更新
```

回到生产模式：

```powershell
docker compose -f docker-compose.dev.yml down
docker compose up -d
```

### 数据与备份

| 数据 | 位置 |
|---|---|
| 数据库 | Docker 卷 `mousehole_pgdata` |
| 上传文件 | `storage/` |
| Provider 配置/API Key | `data/provider_config.json`（明文，勿提交） |
| MCP 连接器与工具策略 | `data/mcp_config.json`（明文凭证，勿提交） |
| 备份 | `backups/<timestamp>/` |

```powershell
.\scripts\backup.ps1                                      # 备份数据库 + storage
.\scripts\restore.ps1 -BackupDir .\backups\<时间戳> -Force  # 覆盖恢复
```

备份默认不包含 Provider API Key，恢复后需要在 Settings 重新填写。

## 测试

```powershell
# 后端（SQLite 快测支持从仓库根目录或 backend/ 运行 + Postgres 集成）
.\backend\.venv\Scripts\python.exe -m pytest -q -m "not postgres"   # 当前 296 passed（根路径与 backend/ 均支持）
cd backend
$env:TEST_DATABASE_URL="postgresql+pg8000://mousehole:mousehole@localhost:5433/mousehole_test"
.\.venv\Scripts\python.exe -m pytest -q -m postgres                 # 当前 62 passed

# 前端构建与单测
cd ..\frontend
npm run typecheck
npm run test:unit                                     # 当前 118 passed
npm run build

# Playwright E2E（Mock API，不调用真实模型；支持启动本地 vite preview 后指定 PLAYWRIGHT_BASE_URL）
npm run test:e2e                                      # 当前 3 passed（1 skipped: real-model）
```

E2E 默认使用系统 Edge（`channel: 'msedge'`）；无 Edge 时执行 `npx playwright install chromium` 并调整 `playwright.config.ts`。

## 主要能力

- **Atelier UI 2.0 双主题工作台**：浅色默认 **Alabaster Studio** + 暗色 **Obsidian Slate**，支持一键切换；展示面温和灵动，阅读与成果检查面严格冷静零干扰；自托管字体与 `lucide-vue-next` 图标。
- **高效全局导航**：`Ctrl+K` / `Cmd+K` 全局命令面板（任务/项目/资料跨页直达）、顶栏后台任务中心（`ActivityCenter`）、`Projects` / `All Tasks` / `Library` / `Artifacts` / `Skills` 差异化索引与档案视图。
- Project / Task / File 管理，支持 PDF / Word / Excel / Markdown / TXT / JSON / YAML / CSV / HTML / CSS；
- 知识库：文档统一转 Markdown，结构优先分块（标题/表格/代码/公式原子保护），PDF 文本/OCR 分流；混合召回（向量 + 词法 RRF）；
- 知识库任务：PostgreSQL SKIP LOCKED 队列、worker 心跳与失联回收、页级进度与 `文本层 / OCR` 构成可视化、失败原因 + 重试建议；
- 切片治理：切片列表/编辑重嵌入、QA 补丁、重索引保留人工结果；QA 召回加权；
- Skill Library：名称必填，描述/指令/System Prompt 可选；创建时可直接上传文件或文件夹；
- 三栏 Task 工作台：左侧可用资料与比例构成条 + 快捷任务切换，中间 SSE 流式对话与 Markdown 代码块复制，右侧可拖拽成果检查器（支持全屏禅模式阅读）；
- **外部工具与人工审批（MCP Client）**：零依赖标准 MCP（`2025-03-26`）Client（Streamable HTTP 真流式 SSE / 本地 `stdio` 最小环境白名单与 `stderr` 排空）、侧边栏「工具库（`/tools`）」与逐工具三级信任策略（`直通 / 审批 / 禁用`）、统一动态 `ToolRegistry` 及对话流内嵌人工审批卡片；
- **Artifact 画布与信任闭环**：独立版本化成果与全局成果馆（`/artifacts`），支持画布编辑追加版本、局部改写与 LCS Diff、导出至资料库；引用原句置顶与表格/切片直达，支持小文档全量切片引用与 URL 网页抓取入库（SSRF 防护）；
- Execution：确定性 Pipeline、状态/阶段进度、取消、文件快照、失败显式；
- Home 今日工作室（极简开工台 + 2×2 继续工作卡片 + 全宽 7 日活跃/Token 切换柱状图）、Project 档案时间线、Library 拖放上传与筛选排序；
- Docker 生产/开发交付、数据持久化、备份恢复、Playwright E2E 与 GitHub Actions CI（Ruff + SQLite + PostgreSQL 16 + 前端）。

## 文档

- [演进路线](docs/ROADMAP.md) · [版本变更](docs/CHANGELOG.md)
- [架构](docs/ARCHITECTURE.md) · [数据模型](docs/DATA_MODEL.md)
- [架构决策（ADR）](docs/adr/README.md)
- [工程约束](AGENTS.md)
- 阶段归档：[Phase 1–4](docs/archive/phase-1-4/README.md) · [Phase 5](docs/archive/phase-5/README.md) · [Phase 6](docs/archive/phase-6/README.md) · [Phase 7](docs/archive/phase-7/README.md) · [Phase 8](docs/archive/phase-8/README.md) · [Phase 9](docs/archive/phase-9/README.md) · [Phase 10](docs/archive/phase-10/README.md) · [MVP 原始文档](docs/archive/mvp/INDEX.md)

> 现行规范以 `ROADMAP.md` + `ARCHITECTURE` / `DATA_MODEL` + `ADR` 为准；阶段归档已冻结，仅供参考。

