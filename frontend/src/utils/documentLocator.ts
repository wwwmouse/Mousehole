const TABLE_DIVIDER_RE = /^\s*\|?[\s:|-]+\|?\s*$/
const PAGE_MARKER_RE = /^---\s*第\s*\d+\s*页\s*---$/

export interface LocatorBlock {
  tag: string
  text: string
}

export interface PlainTextRange {
  start: number
  end: number
}

function isPipeRow(line: string): boolean {
  return /^\s*\|.*\|\s*$/.test(line)
}

function isDividerLine(line: string): boolean {
  return isPipeRow(line) && TABLE_DIVIDER_RE.test(line) && line.includes('-')
}

/**
 * Check whether text contains at least one valid Markdown pipe table.
 */
export function hasMarkdownTable(text: string): boolean {
  if (!text) return false
  const lines = text.replace(/\r\n?/g, '\n').split('\n')
  for (let i = 0; i < lines.length - 1; i += 1) {
    if (isPipeRow(lines[i]) && isDividerLine(lines[i + 1])) return true
  }
  return false
}

function parseDelimitedRows(text: string, delimiter: string): string[][] {
  const rows: string[][] = []
  let row: string[] = []
  let field = ''
  let inQuotes = false

  for (let i = 0; i < text.length; i += 1) {
    const ch = text[i]
    if (inQuotes) {
      if (ch === '"') {
        if (text[i + 1] === '"') {
          field += '"'
          i += 1
        } else {
          inQuotes = false
        }
      } else {
        field += ch
      }
      continue
    }

    if (ch === '"') {
      inQuotes = true
    } else if (ch === delimiter) {
      row.push(field)
      field = ''
    } else if (ch === '\n') {
      row.push(field)
      rows.push(row)
      row = []
      field = ''
    } else {
      field += ch
    }
  }

  if (field.length > 0 || row.length > 0) {
    row.push(field)
    rows.push(row)
  }

  return rows.filter((cells) => cells.some((cell) => cell.trim() !== ''))
}

function sanitizeTableCell(raw: string): string {
  return raw
    .replace(/\r\n?/g, '\n')
    .replace(/\n/g, '<br>')
    .replace(/\|/g, '\\|')
    .trim()
}

/**
 * Convert CSV (or TSV) content into a clean Markdown pipe table for readable rendering.
 */
export function csvToMarkdownTable(
  text: string,
  maxRows = 500,
  maxCols = 40,
): string {
  const cleaned = text.replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n').trim()
  if (!cleaned) return ''

  const firstLine = cleaned.split('\n', 1)[0] ?? ''
  const delimiter = !firstLine.includes(',') && firstLine.includes('\t') ? '\t' : ','
  const parsed = parseDelimitedRows(cleaned, delimiter)
  if (parsed.length === 0) return cleaned

  const rawCols = Math.max(...parsed.map((row) => row.length))
  const cols = Math.min(rawCols, maxCols)
  const rows = Math.min(parsed.length, maxRows)
  const truncatedRows = parsed.length > maxRows
  const truncatedCols = rawCols > maxCols

  const matrix = parsed.slice(0, rows).map((cells) => {
    const padded = Array.from({ length: cols }, (_, idx) =>
      sanitizeTableCell(cells[idx] ?? ''),
    )
    return padded
  })

  if (matrix.length === 0) return cleaned
  const header = matrix[0].some(Boolean)
    ? matrix[0]
    : Array.from({ length: cols }, (_, idx) => `列${idx + 1}`)

  const lines = [
    `| ${header.join(' | ')} |`,
    `| ${Array.from({ length: cols }, () => '---').join(' | ')} |`,
  ]
  for (const row of matrix.slice(1)) {
    lines.push(`| ${row.join(' | ')} |`)
  }
  if (truncatedRows || truncatedCols) {
    lines.push(
      '',
      `*（表格预览已截断：仅显示前 ${rows} 行 / ${cols} 列）*`,
    )
  }
  return lines.join('\n')
}

/**
 * Normalize Markdown / table / plain text into comparable lowercase single-spaced text.
 */
export function normalizeForMatch(text: string): string {
  return text
    .replace(/\*\(表格续\)\*/g, ' ')
    .replace(/\*\(代码续\)\*/g, ' ')
    .replace(/<!--[\s\S]*?-->/g, ' ')
    .replace(/<br\s*\/?>/gi, ' ')
    .replace(/\\\|/g, ' ')
    .replace(/\|/g, ' ')
    .replace(/(?:^|\s)#{1,6}\s+/g, ' ')
    .replace(/[*`]/g, '')
    .replace(/(?:^|\s)-{3,}(?=\s|$)/g, ' ')
    .replace(/[,\t]/g, ' ')
    .toLowerCase()
    .replace(/\s+/g, ' ')
    .trim()
}

/**
 * Extract normalized match lines from a RAG chunk, skipping repeated Markdown table headers
 * and divider rows so continued table chunks match their real data rows.
 */
export function extractChunkMatchLines(
  chunkText: string,
  blockType?: string | null,
): string[] {
  if (!chunkText) return []
  const rawLines = chunkText.replace(/\r\n?/g, '\n').split('\n')
  const isTableChunk =
    blockType === 'table' ||
    blockType === 'table_page' ||
    hasMarkdownTable(chunkText)

  const skipIndexes = new Set<number>()
  if (isTableChunk) {
    for (let i = 0; i < rawLines.length; i += 1) {
      if (isDividerLine(rawLines[i])) {
        skipIndexes.add(i)
        if (i > 0 && isPipeRow(rawLines[i - 1])) {
          // 仅当分界线后面存在实际数据行时才跳过表头，避免单行空表头切片完全失配
          const hasDataBelow = rawLines
            .slice(i + 1)
            .some((line) => isPipeRow(line) && !isDividerLine(line))
          if (hasDataBelow) skipIndexes.add(i - 1)
        }
      }
    }
  }

  const result: string[] = []
  for (let i = 0; i < rawLines.length; i += 1) {
    if (skipIndexes.has(i)) continue
    const raw = rawLines[i].trim()
    if (!raw || raw === '*(表格续)*' || raw === '*(代码续)*' || PAGE_MARKER_RE.test(raw)) {
      continue
    }
    const normalized = normalizeForMatch(raw)
    if (normalized.length >= 2) result.push(normalized)
  }
  return result
}

function findHeadingRange(
  blocks: LocatorBlock[],
  headingPath?: string | null,
): { start: number; end: number; headingIdx: number } | null {
  const leaf = headingPath
    ?.split('>')
    .map((part) => part.trim())
    .filter(Boolean)
    .pop()
  if (!leaf) return null

  const target = normalizeForMatch(leaf)
  if (!target) return null

  for (let i = 0; i < blocks.length; i += 1) {
    const tag = blocks[i].tag.toLowerCase()
    if (!/^h[1-6]$/.test(tag)) continue
    const level = Number(tag.slice(1))
    const text = normalizeForMatch(blocks[i].text)
    if (text === target || text.includes(target) || target.includes(text)) {
      let end = blocks.length
      for (let j = i + 1; j < blocks.length; j += 1) {
        const nextTag = blocks[j].tag.toLowerCase()
        if (/^h[1-6]$/.test(nextTag) && Number(nextTag.slice(1)) <= level) {
          end = j
          break
        }
      }
      return { start: i, end, headingIdx: i }
    }
  }
  return null
}

function matchBlockToLines(blockNorm: string, chunkLines: string[]): number {
  if (!blockNorm) return 0
  let bestScore = 0
  for (const line of chunkLines) {
    if (blockNorm === line) {
      bestScore = Math.max(bestScore, line.length + 10)
    } else if (line.length >= 4 && blockNorm.includes(line)) {
      bestScore = Math.max(bestScore, line.length)
    } else if (blockNorm.length >= 6 && line.includes(blockNorm)) {
      bestScore = Math.max(bestScore, blockNorm.length)
    }
  }
  return bestScore
}

function findBestCluster(
  blocks: LocatorBlock[],
  chunkLines: string[],
  startIdx: number,
  endIdx: number,
): number[] {
  const hits: { index: number; score: number }[] = []
  for (let i = startIdx; i < endIdx; i += 1) {
    const norm = normalizeForMatch(blocks[i].text)
    const score = matchBlockToLines(norm, chunkLines)
    if (score > 0) hits.push({ index: i, score })
  }
  if (hits.length === 0) return []

  // 将邻近命中聚成簇（间距 <= 5 个块），优先选择命中总分与密度最高的一簇，
  // 避免诸如 "合计 100" 之类的短行误撞到前面其他工作表或章节。
  const clusters: { items: number[]; score: number }[] = []
  let current: { items: number[]; score: number } = {
    items: [hits[0].index],
    score: hits[0].score,
  }
  for (let i = 1; i < hits.length; i += 1) {
    const hit = hits[i]
    const prevIdx = current.items[current.items.length - 1]
    if (hit.index - prevIdx <= 5) {
      current.items.push(hit.index)
      current.score += hit.score
    } else {
      clusters.push(current)
      current = { items: [hit.index], score: hit.score }
    }
  }
  clusters.push(current)

  clusters.sort((a, b) => {
    if (b.items.length !== a.items.length) return b.items.length - a.items.length
    return b.score - a.score
  })
  return clusters[0].items
}

/**
 * Score and pick block indexes inside a rendered rich preview that best match a chunk.
 */
export function scoreBlockIndices(
  blocks: LocatorBlock[],
  chunkText: string | null,
  headingPath?: string | null,
  blockType?: string | null,
  pageNo?: number | null,
): number[] {
  if (blocks.length === 0) return []
  const headingRange = findHeadingRange(blocks, headingPath)
  const chunkLines = chunkText ? extractChunkMatchLines(chunkText, blockType) : []

  if (chunkLines.length > 0 && headingRange) {
    const scoped = findBestCluster(
      blocks,
      chunkLines,
      headingRange.start,
      headingRange.end,
    )
    if (scoped.length > 0) return scoped
  }

  if (chunkLines.length > 0) {
    const globalHits = findBestCluster(blocks, chunkLines, 0, blocks.length)
    if (globalHits.length > 0) return globalHits
  }

  if (headingRange) return [headingRange.headingIdx]

  if (pageNo && pageNo > 0) {
    const pageRe = new RegExp(`第\\s*${pageNo}\\s*页`)
    const pageIdx = blocks.findIndex(
      (b) => /^h[1-6]$/i.test(b.tag) && pageRe.test(b.text),
    )
    if (pageIdx >= 0) return [pageIdx]
  }
  return []
}

/**
 * Locate the character range of a chunk (or fallback PDF page marker) in plain text.
 */
export function locatePlainTextRange(
  fullText: string,
  chunkText: string | null,
  pageNo?: number | null,
): PlainTextRange | null {
  if (!fullText) return null
  const trimmedChunk = chunkText?.trim() ?? ''
  if (trimmedChunk) {
    const exactIdx = fullText.indexOf(trimmedChunk)
    if (exactIdx >= 0) {
      return { start: exactIdx, end: exactIdx + trimmedChunk.length }
    }

    const lines = trimmedChunk
      .replace(/\r\n?/g, '\n')
      .split('\n')
      .map((line) => line.trim())
      .filter((line) => line.length >= 6 && !PAGE_MARKER_RE.test(line))

    const longLines = lines.filter((line) => line.length >= 8)
    const anchors = longLines.length > 0 ? longLines : lines

    if (anchors.length >= 2) {
      const firstIdx = fullText.indexOf(anchors[0])
      if (firstIdx >= 0) {
        const lastAnchor = anchors[anchors.length - 1]
        const lastIdx = fullText.indexOf(lastAnchor, firstIdx)
        if (lastIdx >= firstIdx && lastIdx - firstIdx <= trimmedChunk.length * 2 + 200) {
          return { start: firstIdx, end: lastIdx + lastAnchor.length }
        }
        return { start: firstIdx, end: firstIdx + anchors[0].length }
      }
    }

    const sorted = [...anchors].sort((a, b) => b.length - a.length)
    for (const candidate of sorted) {
      const idx = fullText.indexOf(candidate)
      if (idx >= 0) {
        return { start: idx, end: idx + candidate.length }
      }
    }
  }

  if (pageNo && pageNo > 0) {
    const pageMarker = `--- 第 ${pageNo} 页 ---`
    const idx = fullText.indexOf(pageMarker)
    if (idx >= 0) {
      return { start: idx, end: idx + pageMarker.length }
    }
  }
  return null
}

/**
 * Smoothly center `target` inside its dedicated scrollable `container` without scrolling
 * ancestor containers (keeping pinned headers like `.citation-quote` in view).
 */
export function scrollChildIntoContainer(
  container: HTMLElement | null,
  target: HTMLElement | null,
): void {
  if (!container || !target) return
  const containerRect = container.getBoundingClientRect()
  const targetRect = target.getBoundingClientRect()
  const relativeTop = targetRect.top - containerRect.top + container.scrollTop
  const desiredTop = relativeTop - container.clientHeight / 2 + targetRect.height / 2
  const maxTop = Math.max(0, container.scrollHeight - container.clientHeight)
  container.scrollTo({
    top: Math.max(0, Math.min(maxTop, desiredTop)),
    behavior: 'smooth',
  })
}

/**
 * Highlight matched paragraphs or table rows inside a rendered `.md-content` preview
 * and scroll the preview container to center the first hit.
 */
export function highlightAndScrollRichPreview(
  container: HTMLElement | null,
  options: {
    chunkText?: string | null
    headingPath?: string | null
    blockType?: string | null
    pageNo?: number | null
  },
): { matched: boolean; count: number } {
  if (!container) return { matched: false, count: 0 }

  for (const prev of Array.from(container.querySelectorAll('.preview-hit'))) {
    prev.classList.remove('preview-hit')
  }

  const root = container.querySelector('.md-content') ?? container
  const elements = Array.from(
    root.querySelectorAll<HTMLElement>(
      'h1, h2, h3, h4, h5, h6, p, li, blockquote, pre.md-code, tbody tr',
    ),
  ).filter((el) => {
    // 跳过 blockquote 内部重复的 p，仅在 blockquote 无子 p 时保留
    if (el.tagName === 'BLOCKQUOTE' && el.querySelector('p')) return false
    return true
  })

  if (elements.length === 0) return { matched: false, count: 0 }

  const blocks: LocatorBlock[] = elements.map((el) => ({
    tag: el.tagName.toLowerCase(),
    text: el.textContent ?? '',
  }))

  const matchedIndexes = scoreBlockIndices(
    blocks,
    options.chunkText ?? null,
    options.headingPath ?? null,
    options.blockType ?? null,
    options.pageNo ?? null,
  )
  if (matchedIndexes.length === 0) return { matched: false, count: 0 }

  for (const idx of matchedIndexes) {
    elements[idx]?.classList.add('preview-hit')
  }
  const firstHit = elements[matchedIndexes[0]] ?? null
  scrollChildIntoContainer(container, firstHit)
  return { matched: true, count: matchedIndexes.length }
}
