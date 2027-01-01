# mousehole

[![CI](https://github.com/wwwmouse/Mousehole/actions/workflows/ci.yml/badge.svg)](https://github.com/wwwmouse/Mousehole/actions/workflows/ci.yml)
![Version](https://img.shields.io/badge/version-v1.0.0-2554ff)
![License](https://img.shields.io/badge/license-MIT-0e8a64)
![Python](https://img.shields.io/badge/Python-3.14-3776ab)
![Vue](https://img.shields.io/badge/Vue-3.5-42b883)

> 面向个人的轻量 **Local-first 资料查询与文档交付工作台**：把资料组织、可核查的混合 RAG、流式工作模式对话、受控 MCP 外部工具与版本化成果交付沉淀在同一个本地工作空间里。

当前版本 **`v1.0.0`**（以根级 [`VERSION`](VERSION) 为单一事实源），详细演进路线与发版记录见 [ROADMAP](docs/ROADMAP.md) 与 [CHANGELOG](docs/CHANGELOG.md)。

---

## 界面预览

**Task 三栏工作台（流式对话 / 语法高亮 / `[S#]` 引用 / KaTeX 公式与版本化成果画布）**

![Task 三栏工作台](docs/assets/task.png)

| Home 今日工作室（极简开工台与 7 日悬浮数据卡） | Library 全局资料库内容快查（跨文档混合召回） |
| --- | --- |
| ![Home 今日工作室](docs/assets/home.png) | ![Library 全局内容快查](docs/assets/library-search.png) |

| Tools MCP 工具库（连接器与三级信任策略） | 引用溯源、PDF 解析构成与切片治理（HITL） |
| --- | --- |
| ![Tools MCP 工具库](docs/assets/tools.png) | ![引用溯源与切片治理](docs/assets/citation-preview.png) |

---

## 核心特性

- **多格式解析与透明混合 RAG**：支持 PDF（文本层 + VLM OCR 智能分流与跨页章节路径继承）、Word、Excel、Markdown、CSV、网页 URL 入库（SSRF 防护）；统一转为 Markdown 结构分块，采用向量 + 词法（精确词元 + 中文 bigram）混合 RRF 召回与多跳配额保护，并提供切片人工编辑与 QA 补丁（HITL，重索引保留人工结果）。
- **可核查的引用溯源闭环**：所有回答与成果中的 `[S#]` 引用均由服务端校验，点击引用直接置顶对应原句并跳转高亮原文段落、表格行或切片；杜绝无依据回答伪装来源。
- **独立版本化成果画布与便携导出**：Artifact 独立于聊天记录持久化，新版本不覆盖历史；支持画布直接编辑追加版本、AI 局部改写、LCS 行级 Diff、引用快照继承、`markdown-it` + KaTeX 公式 + 语法高亮渲染，以及零重依赖 **DOCX / Markdown 单成果导出**与**整项目 `.zip` 便携归档导出**（含原文件、对话记录、成果全版本与引用索引，彻底反数据锁定）。
- **单循环流式对话、高质量内置 Skill 与受控 MCP 工具**：统一工作模式流式多工具调用，内置 7 个源自高星开源范式（`anthropics/skills`、`danielmiessler/fabric`）的中文文档/研究 Skill 与零依赖标准 MCP（`2025-03-26`）Client（Streamable HTTP / 本地 `stdio`）；工具库支持逐工具 `直通 / 审批 / 禁用` 三级策略，开放网络（`openWorldHint=true`）、远程服务、写操作与未标注工具默认走对话内嵌人工审批卡片，无 Shell、无任意文件系统访问。
- **全局资料库快查与轻量化热配置**：在资料库或 `Ctrl+K` 命令面板中免建任务直接跨文档全文检索（Embedding 不可用时自动降级词法检索），支持带命中文件一键建任务；Settings 支持自定义 OpenAI 兼容 Provider、Embedding（Ollama / OpenAI 双协议）与 OCR 热配置及一键系统健康诊断。
- **Atelier UI 2.0 双主题工作台**：默认浅色 **Alabaster Studio** + 暗色 **Obsidian Slate** 双主题切换，基于 `reka-ui` 无头原语与自托管字体，桌面优先、三栏高密度专注体验。

---

## 快速开始（Docker，推荐）

前提：本机已安装并启动 Docker Desktop（或 Docker Engine + Compose），且 `8090` 端口可用。

```bash
git clone https://github.com/wwwmouse/Mousehole.git
cd Mousehole
cp .env.example .env          # Windows PowerShell 使用：copy .env.example .env
docker compose up -d --build  # 构建镜像并后台启动全部服务
```

启动完成后打开 **[http://localhost:8090](http://localhost:8090)**（首次启动自动执行 Alembic 数据库迁移、降权至非 root `appuser` 并初始化默认 Workspace 与 7 个内置 Skill）。

### 三种部署配置对照（无需强依赖 Ollama）

mousehole 支持按本机硬件条件自由组合云端与本地模型，全部在网页 **设置（Settings）** 中热配置，无需改代码：

| 方案 | 对话模型（Chat） | 向量检索（Embedding） | 扫描件 OCR（可选） | 适用人群 |
| --- | --- | --- | --- | --- |
| **纯云端（零本地算力，最快上手）** | DeepSeek / OpenAI / 硅基流动 / 阿里云百炼 / OpenRouter | OpenAI 兼容 `/v1/embeddings`（如硅基流动 `BAAI/bge-m3` 或 OpenAI） | 云端多模态视觉 API，或暂关 OCR（纯文字 PDF 不受影响） | 轻薄本 / 无独显 / 第一次试用 |
| **混合模式（推荐）** | 云端强推理模型（如 DeepSeek） | 本机 Ollama `bge-m3`（`http://host.docker.internal:11434/api`） | 本机 Ollama `qwen3-vl:4b-instruct` 或关闭 | 兼顾高质量回答与零向量调用费用 |
| **全本地隐私模式** | 本机 Ollama / LM Studio / vLLM（支持无 API Key） | 本机 Ollama `bge-m3` | 本机 Ollama `qwen3-vl:4b-instruct` | 离线 / 敏感文档全本地闭环 |

### 3 分钟首次使用路径

1. **配置模型**：打开 `http://localhost:8090`，进入 **设置（Settings）**，填入任意一个对话模型（如 DeepSeek / 硅基流动 API Key 或本机 Ollama）并点击「测试连接」→ 设为默认模型；
2. **导入资料**：进入 **资料库（Library）** 上传 1 份 PDF / Word / Markdown（或点击「抓取网页」），点开文档预览可一键「开始索引」（小文档即使不索引也可直接对话，长文档建索引后支持跨文档混合 RAG 与全文快查）；
3. **提问与沉淀成果**：新建一个 **项目 / 任务** 关联资料，在工作模式下提问（也可勾选任意内置 Skill 一键发送），点击回答里的 `[S#]` 直接核对原文段落/页码，再点「存为成果」即可在右侧画布修订、对比 Diff 并导出 `.docx` / `.md` 或整项目 `.zip`。

> 所有 API Key 与 MCP 凭证仅保存在本机 `data/` 目录（POSIX 下自动收紧为 `0600`），接口只返回掩码，绝不入 Git、也不随备份或项目导出包泄露；默认仅监听回环地址 `127.0.0.1`。

### 常见问题（FAQ）

<details>
<summary><strong>1. 我没装 Ollama，能不能直接用？</strong></summary>

可以。Ollama 并非必选项：对话模型直接用 DeepSeek / OpenAI / 硅基流动等云端接口即可；Embedding 也可在 **设置 → 知识库向量与 OCR** 中切为 `OpenAI 兼容 (/v1/embeddings)` 协议；若暂时不配 Embedding，小文档可直接全文对话，已索引文档的全局快查也会自动降级为词法检索。

</details>

<details>
<summary><strong>2. Docker 容器里怎么连宿主机上的 Ollama / LM Studio？</strong></summary>

容器里的 `localhost` / `127.0.0.1` 指的是容器自身。连接宿主机上的本地服务请把地址改成 `http://host.docker.internal:11434`（LM Studio 默认 `http://host.docker.internal:1234/v1`），并确保本地服务允许来自容器网段的访问（如 Ollama 设置 `OLLAMA_HOST=0.0.0.0`）。

</details>

<details>
<summary><strong>3. 为什么扫描版 PDF 解析不到文字，或出现失败页？</strong></summary>

纯文字 PDF 由 PyMuPDF 直接提取，无需 OCR；扫描图片页需要开启 OCR 并配置支持视觉输入的模型（推荐 `qwen3-vl:4b-instruct` 等非思考变体，避免思考 token 耗尽导致空输出）。配好后在文件预览卡片点击「重新解析并索引」即可强制重跑失败页。

</details>

<details>
<summary><strong>4. 在设置里换了 Embedding 模型后，需要重建索引吗？</strong></summary>

需要。不同向量模型的维度与向量空间不兼容，切换 Embedding 模型后，对已有重要资料点击「重建索引」即可刷新自动切片（你在切片治理里手工编辑的切片和 QA 补丁会被永久保留，不会被覆盖）。

</details>

<details>
<summary><strong>5. 以后不用 mousehole 了，我的资料和成果会被锁死吗？</strong></summary>

不会。单份成果支持随时导出标准 `.docx` / `.md`；进入任意项目详情页点击「**导出项目 (.zip)**」，即可一键打包原始资料文件、Markdown 对话记录、所有历史版本成果与 `citations/index.json` 引用索引，脱离本软件也能长期阅读与复用。

</details>

---

## 技术栈与架构一览

| 层面 | 选型与边界 |
| --- | --- |
| **前端** | Vue 3.5 + TypeScript + Vite 6 + Pinia + `reka-ui` + `markdown-it` / KaTeX / `highlight.js` |
| **后端** | FastAPI + Python 3.14 + Pydantic v2 + SQLAlchemy 2.x + Alembic + `httpx` |
| **存储与队列** | PostgreSQL 16（含 `FOR UPDATE SKIP LOCKED` 后台索引队列与租约心跳回收）+ 内容寻址本地文件存储 |
| **外部连接** | 零新增依赖标准 MCP（`2025-03-26`）Client（`stdio` 环境白名单隔离 + Streamable HTTP 真流式 SSE） |
| **质量门禁** | GitHub Actions CI：版本号校验 + OpenAPI 前后端编译期契约防漂移 + Ruff + SQLite / PG16 实库测试 + 前端构建与双套 Playwright E2E |

---

## 运维、备份与开发指南

<details>
<summary><strong>常用 Docker 命令与开发热更新模式</strong></summary>

```bash
docker compose up -d --build   # 改代码后重建并启动
docker compose up -d           # 启动已有容器
docker compose ps              # 查看服务状态与端口
docker compose logs -f backend # 跟踪后端日志
docker compose stop            # 停止容器（保留数据）
docker compose down            # 删除容器（保留数据卷；切勿加 -v）
```

**开发热更新模式**（与生产模式共用数据卷，勿同时启动）：

```bash
docker compose down
docker compose -f docker-compose.dev.yml up -d
# 前端 http://localhost:5173，后端 http://localhost:8000
```

</details>

<details>
<summary><strong>数据位置与跨平台备份 / 恢复</strong></summary>

| 数据 | 位置 |
| --- | --- |
| 数据库 | Docker 卷 `mousehole_pgdata` |
| 上传原文件 | `storage/`（内容寻址） |
| 本地配置与密钥 | `data/provider_config.json`、`data/runtime_services.json`、`data/mcp_config.json`（不入 Git） |
| 备份目录 | `backups/<timestamp>/` |

```powershell
# Windows PowerShell（如遇系统脚本执行策略限制，可改用 powershell -ExecutionPolicy Bypass -File .\scripts\backup.ps1）
.\scripts\backup.ps1                                      # 备份 database.sql + storage.tar.gz + manifest.json
.\scripts\restore.ps1 -BackupDir .\backups\<时间戳> -Force  # 覆盖恢复
```

```bash
# Linux / macOS（与 Windows 产物格式完全互通）
./scripts/backup.sh
./scripts/restore.sh ./backups/<timestamp> --force
```

备份默认排除 `data/` 目录（不包含任何 API Key 或 MCP 凭证），恢复后在 Settings / 工具库重新填写即可。

</details>

<details>
<summary><strong>本地测试与全栈验证命令</strong></summary>

```powershell
# 首次本地跑测试前安装后端运行与测试依赖：
# .\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt -r backend/requirements-dev.txt -c backend/requirements.lock

# 后端：版本/契约校验 + SQLite 快测 + PostgreSQL 实库集成
.\backend\.venv\Scripts\python.exe scripts/check_version.py
.\backend\.venv\Scripts\python.exe scripts/export_openapi.py --check
.\backend\.venv\Scripts\python.exe -m pytest -q -m "not postgres"

cd backend
$env:TEST_DATABASE_URL="postgresql+pg8000://mousehole:mousehole@localhost:5433/mousehole_test"
.\.venv\Scripts\python.exe -m pytest -q -m postgres

# 前端：OpenAPI 类型校验 + 类型检查 + 单元测试 + 生产构建
cd ..\frontend
npm run api:check
npm run typecheck
npm run test:unit
npm run build

# Playwright E2E（Mock API 与真实后端全栈冒烟）
npx playwright test e2e/core-flow.spec.ts
cd ..
.\backend\.venv\Scripts\python.exe scripts/run_fullstack_e2e.py
```

</details>

---

## 文档导航

- [演进路线（ROADMAP）](docs/ROADMAP.md) · [版本变更（CHANGELOG）](docs/CHANGELOG.md)
- [系统架构（ARCHITECTURE）](docs/ARCHITECTURE.md) · [数据模型（DATA_MODEL）](docs/DATA_MODEL.md)
- [架构决策记录（ADR）](docs/adr/README.md) · [工程约束（AGENTS.md）](AGENTS.md)
- 历史阶段归档：[Phase 1–4](docs/archive/phase-1-4/README.md) · [Phase 5](docs/archive/phase-5/README.md) · [Phase 6](docs/archive/phase-6/README.md) · [Phase 7](docs/archive/phase-7/README.md) · [Phase 8](docs/archive/phase-8/README.md) · [Phase 9](docs/archive/phase-9/README.md) · [Phase 10](docs/archive/phase-10/README.md) · [MVP 归档](docs/archive/mvp/INDEX.md)

## License

本项目基于 [MIT License](LICENSE) 开源。
