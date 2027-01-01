# ADR-0007: RAG 分块：Markdown 结构优先 + 原子保护

- **状态：** 已修订（Amended by [ADR-0016](0016-document-parsing-and-markdown-boundary.md)）
- **日期：** 2026-12-01
- **阶段：** Phase 6–7
- **相关：** docs/archive/phase-7/README.md §5.2、ADR-0008

## 背景

早期按页 + 字符切，标题、段落、表格、代码、公式没有结构概念，关键信息被切断；表格跨行切开后会丢表头，向量被稀释。

## 决策

- **唯一中间表示**：所有来源（PDF 文本、Word/Excel、Markdown/TXT）先转 Markdown，再分块；不在解析器里直接切。
- **结构解析**：markdown_blocks 解析 heading / paragraph / list / table / code / math / table_page，记录 heading_path 与页码区间。
- **结构优先 + 递归兜底**：目标 800 字、最小 200 字、原子硬上限 4000 字、兜底重叠 80 字；超长段落按“段落 → 换行 → 句末标点 → 字符数”递归切。
- **原子块**：真实 Markdown 表格 / 代码 / 公式内部不截断。
- **PDF 表格页**：启发式文本行按行切到 900 字，避免整页向量稀释；不得丢行。
- **不跨页**：切片不跨页；page_start 必须是引用页，跨页内容保留起止页。
- 实现入口：structure_chunker.split_markdown（chunker.split_pages 仅保留兼容入口）。

## 后果

- 800 字是目标而非硬约束；原子块可能显著超过目标。
- PDF 表格页按行切可能重复表头或丢上下文，需要评测验证。
- 跨页内容被拆成多块，引用需要 page_start/page_end 表达范围。
- 分块参数变更必须重跑评测（ADR-0010），不能只看单次演示。

## 参考

- docs/archive/phase-7/README.md §5.2 统一中间表示
- ARCHITECTURE.md 分块链路（structure_chunker / markdown_blocks）

## 修订记录（2026-12-17）

- **局部修订（由 [ADR-0016](0016-document-parsing-and-markdown-boundary.md) 修订）**：Phase 9（v0.7.0）已正式补齐“唯一中间表示”的剩余缺口（原生 PDF 矢量表格、CSV、VLM OCR 与网页正文统一转标准 Markdown），并在 `structure_chunker` 输出层将 `blockquote` 等非持久化块类型归一化为 `paragraph` 以满足数据库约束。核心结构分块规则与参数保持不变。

## 修订记录（2027-01-01）

- **v0.9.2**：新增 PDF 目录书签提取（`extract_pdf_toc_headings`）与跨页 `heading_path` 继承（包含 `table_page` 表格页），保留跨页章节与表格的标题层级语义。
