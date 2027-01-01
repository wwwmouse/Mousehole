# ADR-0006: RAG 文本来源：页级文本 + 扫描页 OCR

- **状态：** 已修订（Amended by [ADR-0016](0016-document-parsing-and-markdown-boundary.md)）
- **日期：** 2026-11-29
- **阶段：** Phase 6
- **相关：** docs/archive/phase-6/README.md、ARCHITECTURE.md

## 背景

培养方案等资料可能是扫描版 PDF，没有文本层；另有 242 页级别的长手册。没有文本就无法检索，OCR 失败也不能伪装成空文本。

## 决策

- **文本层优先**：PyMuPDF 提取每页文本；同时渲染页图用于预览与 OCR。
- **按页判断扫描**：页图覆盖率 ≥ 70% 视为扫描页，进入 OCR；其余走文本层。
- **OCR 引擎**：Qwen3-VL（Ollama OpenAI 兼容接口），页级调用，逐页处理。
- **落库字段**：page_text / page_no / text_source / confidence；页级进度与失败页数显式记录。
- **失败语义**：单页 OCR 失败不丢失其余页；任务显式记录失败页数，不把空文本当成功。
- **图像预算**：OCR 页图按 OCR_VLM_MAX_PIXELS 降采样，避免图像 token 挤满 VLM 上下文导致返回空文本。
- OCR 在 backend 进程内后台线程处理，不阻塞上传与聊天。

## 后果

- OCR 较慢但可完成；大 PDF 处理时间长，需要页级进度与取消/重试。
- text_source 是引用与排障的关键字段；前端需要展示“文本页/OCR 页”分流。
- OCR 质量受版式影响；版面还原、表格结构还原不在本阶段范围。
- 失败页会降低召回覆盖，评测时需要区分“没索引”与“索引了但没召回”。

## 参考

- docs/archive/phase-6/README.md §4.2 输入：OCR
- ARCHITECTURE.md OCR 链路

## 修订记录（2026-12-17）

- **局部修订（由 [ADR-0016](0016-document-parsing-and-markdown-boundary.md) 修订）**：
  1. 扫描页路由在 `覆盖率 ≥ 70%` 基础上补充**纯扫描页无字兜底**（`text_chars < 30 且 覆盖率 ≥ 15%` 走 OCR）；
  2. 原生 PDF 文本层现通过 PyMuPDF `find_tables()` 提取矢量表格转标准 Markdown，VLM OCR 提示词亦要求输出标准 Markdown 表格。其余页级存储、失败语义与图像预算决策不变。

## 修订记录（2027-01-01）

- **v0.9.2–v1.0.0**：默认 VLM 模型收敛为 `qwen3-vl:4b-instruct`，补充 `OCR_ENABLED` 开关与 `?reparse=true` 重解析支持；支持通过 `data/runtime_services.json` 热配置本地或云端 VLM OCR 服务；迁移 `w3x4y5z6a7b8` 新增 `uq_ocr_jobs_active_file` 部分唯一索引防止重复活跃 OCR 任务。
