# ADR-0016: 文档解析边界：Markdown 中间层收敛与 PDF 纯扫描页无字兜底

- **状态：** 已接受（Accepted）
- **日期：** 2026-12-17
- **阶段：** Phase 9（v0.7.0 · 内核体验与信任闭环）
- **相关：** [ADR-0006](0006-rag-text-and-ocr.md)（局部修订）、[ADR-0007](0007-rag-chunking.md)（局部修订）、[ARCHITECTURE.md §5.2.2](../ARCHITECTURE.md)

## 背景

[ADR-0007](0007-rag-chunking.md) 已确立“所有文档先转 Markdown 再分块”，[ADR-0006](0006-rag-text-and-ocr.md) 确立了“图片覆盖率 ≥ 70% 走 VLM OCR、其余走文本层”。但在实际资料库使用中暴露出两类结构性短板：

1. **Markdown 中间层半落地**：Word / Excel / URL 已转成标准 Markdown，但原生 PDF 矢量表格与 CSV 仍以拍平纯文本提取；VLM OCR Prompt 也未明确要求输出 Markdown 表格；独立 `blockquote` 在分块落库时甚至与 `file_chunks` CHECK 约束冲突。结果使表格型 PDF / CSV 在预览与切片面板中难以扫读，也削弱了引用行级定位的价值。
2. **PDF 扫描路由单一阈值盲区与过度工程风险**：纯靠 `image_coverage >= 70%` 会漏掉“无文字层但留白较大 / 半页扫描（覆盖率约 15%–69%）”的页面；但若为了图文各半的页面在内核用 PyMuPDF 几何图元硬写复杂“三路启发式裁剪（面积/长宽比/跨页水印去重）”与手动整页 OCR 开关，规则在矢量图表、切片图与叠放排版面前依然脆弱且极易拖慢解析。

## 决策

1. **全链路落齐 Markdown 统一中间层**
   - **原生 PDF 矢量表格提取**：通过 PyMuPDF `page.find_tables()` 检测有效网格表格（过滤 1×1 装饰框与全空幽灵列），转成标准 Markdown 管道表并按坐标去除表格区域内的重复文本块（`backend/app/modules/document/pdf_markdown.py`）。
   - **CSV 转 Markdown 表格**：`parse_csv_to_markdown` 统一输出带转义与显式截断提示的 Markdown 管道表。
   - **VLM OCR Markdown 化与前端对齐**：更新 `VlmOcrClient` 默认提示词，要求将标题、列表与表格转写为标准 Markdown；前端文件预览的 PDF「文字」视图与表格类切片统一走 `MarkdownText` 渲染为 HTML 表格。
   - **持久化块类型归一化**：`structure_chunker.py` 在输出切片前将 `blockquote` 等非持久化块类型归一化至 `paragraph`，保持数据库 `ck_file_chunks_file_chunk_block_type_valid` 约束稳定而不引入迁移。

2. **OCR 路由保持极简双条件，拒绝内核复杂启发式与手动重跑开关**
   - 保留 `image_coverage >= 70%` 作为高图扫描页主条件；新增**纯扫描页无字兜底**（`text_chars < 30 and image_coverage >= 15%` → `ROUTE_OCR`），精准捞起半页扫描与仅带页码/水印的扫描件。
   - **主动放弃**：不在内核编写复杂的图元面积/长宽比三路裁剪路由，也不在 UI 添加「手选强制整页 OCR」开关。

3. **能力边界约定**
   - Markdown 表格中间层用于**结构保真、人眼核验、行级定位与普通检索**；大 Excel / 宽表的聚合统计、排序与透视计算不靠文本切片硬扛，交由后续工具扩展处理。

## 后果

- **得到**：Word / Excel / CSV / 网页 / PDF 原生矢量表格 / VLM OCR 页全部统一汇入 Markdown 结构流，前端原文预览与切片面板均可直接渲染清晰表格，半页扫描件不再被 70% 阈值静默漏掉。
- **失去 / 代价**：极少数图文混排且文字字数正常（≥ 30 字）但内嵌关键截图表格（15%–69% 覆盖率）的 PDF 页面，仍默认走原生文本层；用户需知可按需下调环境变量 `OCR_IMAGE_COVERAGE_THRESHOLD`。
- **重评估时机**：当项目明确需要生产级复杂多栏、跨页合并单元格或矢量图表/公式版面还原时，应通过可扩展解析接口接入专业版面分析引擎（如 Docling、MinerU 或专用 Document-VLM API），而不是在内核堆砌启发式规则。

## 参考

- [`backend/app/modules/document/pdf_markdown.py`](../../backend/app/modules/document/pdf_markdown.py)
- [`backend/app/modules/document/pdf_router.py`](../../backend/app/modules/document/pdf_router.py)
- [`backend/app/modules/document/parsers.py`](../../backend/app/modules/document/parsers.py)
- [`backend/app/modules/rag/structure_chunker.py`](../../backend/app/modules/rag/structure_chunker.py)
