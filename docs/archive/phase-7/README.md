# Phase 7 归档：v0.5.0「知识库与数据治理」

> **状态：** 已交付（2026-12-01），冻结，只读。  
> **来源：** 原 `docs/ROADMAP.md` 的 Phase 7 章节，逐字保留。  
> **上游：** 阶段总览与后续计划见 [`docs/ROADMAP.md`](../../ROADMAP.md)；决策理由见 [`docs/adr/`](../../adr/README.md)；版本变更见 [`docs/CHANGELOG.md`](../../CHANGELOG.md)。

## 原文规格（保留原章节编号）

### 5.1 要解决的问题

RAG 已是核心入口，但仍停留在「能检索」：

1. **格式窄**：只能吃 PDF / Markdown，Word / Excel 资料进不来。
2. **切得碎**：按页 + 字符切，标题、段落、表格、代码、公式没有结构概念，关键信息被切开。
3. **不可观测 / 不可恢复**：索引是单线程后台任务；大 PDF 看不到页数与 OCR/文本分流，失败没有原因与重试建议，进程重启后任务卡死。
4. **不可干预**：切片是黑盒，切错只能整篇重建，缺少 HITL 兜底。

### 5.2 采用的手段

**多格式接入（M1）**

- 新增 Word（.docx）与 Excel（.xlsx）：标题层级、列表、表格、合并单元格 → Markdown。
- `.doc/.xls` 明确拒绝（415）并提示另存为 `.docx/.xlsx`，不做静默降级。

**统一中间表示（M2）**

- 所有来源先转 Markdown：PDF 页文本、Word/Excel 转换结果、Markdown/TXT 原文。
- `markdown_blocks` 解析出 heading / paragraph / list / table / code / math / table_page，记录 `heading_path` 与页码区间。
- 结构优先 + 递归兜底：目标 800 字、最小 200 字、原子硬上限 4000 字、兜底重叠 80 字；超长段落按「段落 → 换行 → 句末标点 → 字符数」递归切。
- 真实 Markdown 表格 / 代码 / 公式为原子块，内部不截断；PDF 表格页（启发式文本行）按行切到 900 字，避免整页向量稀释。
- 切片不跨页：页码是引用的一部分，跨页合并会让 citation 指错页。

**状态机与队列（M3）**

- `index_jobs` 扩展为知识流水线任务：`pending → running → completed / failed / cancelled`，阶段 `queued → prepare_pages → normalize → chunk → embed → done`。
- 页级进度与分流：`total/processed/current_page/current_route/native_pages/ocr_pages/failed_pages`，处理中逐页更新，完成后统一显示两侧页数。
- PostgreSQL `FOR UPDATE SKIP LOCKED` 领取任务；worker 线程池 + 心跳 + 失联回收；SQLite 仅测试路径。
- 失败码 + 中文重试建议；取消 ≠ 失败；重试有退避窗口。
- 前端 Library 浮窗（常态隐藏）显示阶段、页数、分流、切片进度、失败原因与建议，并支持取消/重试。

**HITL 切片治理（M4）**

- Project 文件「切片」入口 → 切片列表（页码、章节、类型、字数、auto/manual/qa）。
- 编辑切片：先重嵌入成功再落库，失败整体回滚；编辑后的自动切片移入人工编号区间。
- 新增 QA 补丁：独立切片参与召回并小幅加权，上下文标记「人工补丁」。
- 重索引只重建自动切片，人工 / QA 永久保留。

### 5.3 里程碑与验收

| 里程碑 | 内容 | 结果 |
|---|---|---|
| **M1 多格式** | Word/Excel → Markdown；旧格式显式拒绝 | 上传/预览/索引可用；`.doc/.xls` 415 且提示另存为 |
| **M2 统一表示与分块** | Markdown 结构块 + 结构优先/递归兜底 | 800 字目标、原子保护、页码与章节正确；PDF 表格页按行切到 900 字 |
| **M3 队列与状态机** | SKIP LOCKED 队列、worker、页级进度、失败兜底 | 多文件并行；大 PDF 进度可见；失联可回收；失败有原因 + 建议 + 重试 |
| **M4 HITL** | 切片列表/编辑/QA 补丁/删除 | 编辑重嵌入；重索引保留人工切片；QA 可召回 |
| **M5 验证** | SQLite + Postgres + 真实评测 + E2E | 228 SQLite / 62 Postgres / 88 前端单测 / 3 E2E（2026-12-10 复验；E2E 用例已对齐当前 Home 布局）；同日 15 条评测复测：Recall@20 13/15（86.7%）、context 14/15（93.3%）、MRR 0.3527 / context MRR 0.3933 |

评测说明：开发库同一份 94 页培养方案、同一 bge-m3、15 条固定问题；新流水线与旧切片达到相同召回（13/15、14/15），context MRR 0.3862 → 0.3933。首次尝试整页表格 chunk 时掉到 12/15，改为表格页按行切后恢复，说明「表格不可截断」针对真实 Markdown 结构，PDF 表格页需要更细粒度。

### 5.4 关键规则

- Markdown 是唯一中间表示；任何格式先转换再分块，不在解析器里直接切。
- 真实表格/代码/公式不可内部截断；PDF 表格页按行切分，但不得丢行。
- 切片不跨页；`page_start` 必须是引用页。
- 人工切片与 QA 补丁不被重索引删除；编辑必须先嵌入成功再落库。
- 索引任务只能通过队列状态机流转；失败必须留 `error_code + retry_hint`。
- OCR 页图按像素上限降采样（`OCR_VLM_MAX_PIXELS`），避免图像 token 挤满 VLM 上下文导致返回空文本。
- 新增运行参数只进 `Settings`，业务模块禁止 `os.getenv`。

### 5.5 非目标

- pgvector / 外部向量库；query rewrite 与独立重排模型训练；扫描件版面/表格结构还原。
- Office 导出、`.doc/.xls` 旧格式、图片 OCR（Word/Excel 内嵌图片）。
- 多副本调度；跨文件全局检索；正式版 UI 重做（不并入本阶段）。
- 文档标签 / 文档画像：按产品要求移除，不保留 `file_profiles`、`doc_type`、`keywords` 接口。

---

