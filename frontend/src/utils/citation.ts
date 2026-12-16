import type { Citation } from '@/api/types'

const MAX_QUOTE_CHARS = 240
const CLOSING_PUNCT = '”’」』）】)"\''
const HARD_SENTENCE_END = '。！？；!?\n'
const CITE_MARKER_RE = /\[(?:S\d+|[^\[\]\n]+?\s+p\.\d+)\]/g

function isDecimalOrIdentifierDot(text: string, index: number): boolean {
  const next = text[index + 1]
  if (next === undefined) return false
  // 只有紧跟空白、换行、结尾或闭合引号/括号的 `.` 才算英文句末，
  // 从而保留 `18.4%`、`v0.7.0`、`3.14` 等数字和版本号。
  if (/\s/.test(next)) return false
  if (CLOSING_PUNCT.includes(next)) {
    const afterCloser = text[index + 2]
    return afterCloser !== undefined && !/\s/.test(afterCloser)
  }
  return true
}

function isSentenceEnd(text: string, index: number): boolean {
  const ch = text[index]
  if (ch === undefined) return false
  if (HARD_SENTENCE_END.includes(ch)) return true
  if (ch === '.') return !isDecimalOrIdentifierDot(text, index)
  return false
}

function cleanQuoteText(raw: string): string {
  let cleaned = raw
    .replace(/\s+/g, ' ')
    .replace(/\s+([。！？；，、：”」』）】!?.,;:])/g, '$1')
    .replace(/\(\s*\)/g, '')
    .replace(/\[\s*\]/g, '')
    .trim()
  cleaned = cleaned.replace(/^[。！？；，、：.!?,;:\s]+/, '').trim()
  if (cleaned.length > MAX_QUOTE_CHARS) {
    cleaned = `${cleaned.slice(0, MAX_QUOTE_CHARS - 1).trimEnd()}…`
  }
  return cleaned
}

/**
 * Extract the single sentence around `offset` in plain text.
 */
export function extractSentenceAtOffset(text: string, offset: number): string {
  const normalized = text.replace(/\r\n?/g, '\n')
  if (!normalized.trim()) return ''

  const clamped = Math.max(0, Math.min(normalized.length, offset))

  // 若引用标记位于句末标点（或紧贴的右引号/括号）之后，先向前回退越过句末标点，
  // 再向左右定位所属句子的起止边界。
  let probe = clamped
  while (probe > 0 && (normalized[probe - 1] === ' ' || normalized[probe - 1] === '\t')) {
    probe -= 1
  }
  let inner = probe
  while (inner > 0 && CLOSING_PUNCT.includes(normalized[inner - 1])) {
    inner -= 1
  }

  let anchor = clamped
  let fixedEnd: number | null = null
  if (inner > 0 && isSentenceEnd(normalized, inner - 1)) {
    anchor = inner - 1
    fixedEnd = normalized[anchor] === '\n' ? anchor : probe
  }

  let start = 0
  for (let i = anchor - 1; i >= 0; i -= 1) {
    if (isSentenceEnd(normalized, i)) {
      start = i + 1
      break
    }
  }

  let end = fixedEnd ?? normalized.length
  if (fixedEnd === null) {
    for (let j = anchor; j < normalized.length; j += 1) {
      if (isSentenceEnd(normalized, j)) {
        end = normalized[j] === '\n' ? j : j + 1
        if (normalized[j] !== '\n') {
          while (end < normalized.length && CLOSING_PUNCT.includes(normalized[end])) {
            end += 1
          }
        }
        break
      }
    }
  }

  const candidate = cleanQuoteText(normalized.slice(start, end))
  if (candidate) return candidate

  // 若句子本身为空（例如引用孤立在标点或空白里），回退取相邻前文一句。
  if (anchor > 0) {
    let fallbackStart = 0
    for (let i = anchor - 2; i >= 0; i -= 1) {
      if (isSentenceEnd(normalized, i)) {
        fallbackStart = i + 1
        break
      }
    }
    return cleanQuoteText(normalized.slice(fallbackStart, anchor))
  }
  return ''
}

function maskCodeSegments(markdown: string): string {
  const chars = markdown.split('')
  const lines = markdown.split('\n')
  let cursor = 0
  let inFence = false

  for (const line of lines) {
    const lineEnd = cursor + line.length
    if (/^\s*```/.test(line)) {
      for (let i = cursor; i < lineEnd; i += 1) chars[i] = ' '
      inFence = !inFence
    } else if (inFence) {
      for (let i = cursor; i < lineEnd; i += 1) chars[i] = ' '
    }
    cursor = lineEnd + 1
  }

  return chars.join('').replace(/`[^`\n]+`/g, (segment) => ' '.repeat(segment.length))
}

function stripInlineMarkdown(raw: string): string {
  return raw
    .replace(CITE_MARKER_RE, '')
    .replace(/!\[([^\]]*)\]\([^)]+\)/g, '$1')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/\*([^*]+)\*/g, '$1')
    .replace(/__([^_]+)__/g, '$1')
    .replace(/_([^_]+)_/g, '$1')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/<br\s*\/?>/gi, ' ')
}

function isTableLine(line: string): boolean {
  return /^\s*\|.*\|\s*$/.test(line)
}

function splitMarkdownCells(line: string): string[] {
  const placeholder = '\u0000PIPE\u0000'
  const masked = line.trim().replace(/\\\|/g, placeholder)
  return masked
    .replace(/^\|/, '')
    .replace(/\|$/, '')
    .split('|')
    .map((cell) => cell.trim().replaceAll(placeholder, '|'))
}

function cleanBlockLinePrefix(line: string): string {
  return line
    .replace(/^\s*(?:>\s*)+/, '')
    .replace(/^\s*#{1,6}\s+/, '')
    .replace(/^\s*(?:[-*+]|\d+\.)\s+/, '')
}

function isBlockBoundaryLine(line: string): boolean {
  const trimmed = line.trim()
  if (!trimmed) return true
  if (/^#{1,6}\s+/.test(trimmed)) return true
  if (/^```/.test(trimmed)) return true
  if (isTableLine(line)) return true
  if (/^(?:---+|\*\*\*+|___+)$/.test(trimmed)) return true
  return false
}

function findMarkerInMasked(masked: string, citation: Citation): RegExpExecArray | null {
  const candidates: RegExp[] = []
  if (citation.source_id) {
    const escaped = citation.source_id.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    candidates.push(new RegExp(`\\[${escaped}\\]`))
  }
  const escapedFile = citation.filename.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  candidates.push(new RegExp(`\\[${escapedFile}\\s+p\\.${citation.page_no}\\]`))

  for (const regex of candidates) {
    const hit = regex.exec(masked)
    if (hit) return hit
  }
  return null
}

/**
 * Extract the cited sentence from raw assistant Markdown when clicked via footer chips.
 */
export function extractCitationSentenceFromMarkdown(
  markdown: string,
  citation: Citation,
): string | null {
  if (!markdown) return null
  const normalized = markdown.replace(/\r\n?/g, '\n')
  const masked = maskCodeSegments(normalized)
  const hit = findMarkerInMasked(masked, citation)
  if (!hit) return null

  const lines = normalized.split('\n')
  let lineIndex = 0
  let lineStart = 0
  for (let i = 0; i < lines.length; i += 1) {
    const lineEnd = lineStart + lines[i].length
    if (hit.index >= lineStart && hit.index <= lineEnd) {
      lineIndex = i
      break
    }
    lineStart = lineEnd + 1
  }

  const targetLine = lines[lineIndex] ?? ''
  if (isTableLine(targetLine)) {
    const cells = splitMarkdownCells(targetLine)
      .map((cell) => cleanQuoteText(stripInlineMarkdown(cell)))
      .filter(Boolean)
    if (cells.length === 0) return null
    const joined = cells.join(' · ')
    return joined.length > MAX_QUOTE_CHARS
      ? `${joined.slice(0, MAX_QUOTE_CHARS - 1).trimEnd()}…`
      : joined
  }

  let startLine = lineIndex
  while (startLine > 0) {
    const cur = lines[startLine]
    if (/^\s*(?:[-*+]|\d+\.)\s+/.test(cur)) break
    const prev = lines[startLine - 1]
    if (isBlockBoundaryLine(prev)) break
    startLine -= 1
  }

  let endLine = lineIndex
  while (endLine + 1 < lines.length) {
    const next = lines[endLine + 1]
    if (isBlockBoundaryLine(next) || /^\s*(?:[-*+]|\d+\.)\s+/.test(next)) break
    endLine += 1
  }

  const sentinel = '\u0000CITE_HIT\u0000'
  const offsetInLine = hit.index - lineStart
  const before = targetLine.slice(0, offsetInLine)
  const after = targetLine.slice(offsetInLine + hit[0].length)
  const patchedLine = `${before}${sentinel}${after}`

  const blockLines: string[] = []
  for (let i = startLine; i <= endLine; i += 1) {
    const rawLine = i === lineIndex ? patchedLine : lines[i]
    blockLines.push(cleanBlockLinePrefix(rawLine))
  }

  const stripped = stripInlineMarkdown(blockLines.join(' '))
  const markerPos = stripped.indexOf(sentinel)
  if (markerPos < 0) return null

  const cleanBlock = stripped.replace(sentinel, '')
  const sentence = extractSentenceAtOffset(cleanBlock, markerPos)
  return sentence || null
}

/**
 * Extract the surrounding sentence (or table row) directly from a rendered `.md-cite` button.
 */
export function extractSentenceFromCiteButton(citeBtn: HTMLButtonElement): string | null {
  const cell = citeBtn.closest('td, th')
  if (cell) {
    const row = cell.closest('tr')
    if (!row) return null
    const cellTexts: string[] = []
    for (const child of Array.from(row.children)) {
      const text = collectDomTextExcludingCitations(child, null).text
      const cleaned = cleanQuoteText(text)
      if (cleaned) cellTexts.push(cleaned)
    }
    if (cellTexts.length === 0) return null
    const joined = cellTexts.join(' · ')
    return joined.length > MAX_QUOTE_CHARS
      ? `${joined.slice(0, MAX_QUOTE_CHARS - 1).trimEnd()}…`
      : joined
  }

  const block = citeBtn.closest('p, li, blockquote, h1, h2, h3, h4, h5, h6')
  if (!block) return null
  const { text, markerOffset } = collectDomTextExcludingCitations(block, citeBtn)
  if (markerOffset < 0) return null
  const sentence = extractSentenceAtOffset(text, markerOffset)
  return sentence || null
}

function collectDomTextExcludingCitations(
  root: Element,
  targetBtn: HTMLButtonElement | null,
): { text: string; markerOffset: number } {
  let buffer = ''
  let markerOffset = -1
  const skipNestedLists = root.tagName === 'LI'

  const walk = (node: Node): void => {
    if (node.nodeType === Node.TEXT_NODE) {
      buffer += node.textContent ?? ''
      return
    }
    if (node.nodeType !== Node.ELEMENT_NODE) return
    const el = node as Element
    if (el === targetBtn) {
      markerOffset = buffer.length
      return
    }
    if (el.classList.contains('md-cite') || el.matches('button[data-cite-idx]')) {
      return
    }
    if (el.tagName === 'BR') {
      buffer += ' '
      return
    }
    if (skipNestedLists && el !== root && (el.tagName === 'UL' || el.tagName === 'OL')) {
      return
    }
    for (const child of Array.from(el.childNodes)) {
      walk(child)
    }
  }

  walk(root)
  return { text: buffer, markerOffset }
}
