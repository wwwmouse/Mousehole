/**
 * Minimal, dependency-free Markdown -> HTML renderer.
 * Output is always escaped before formatting, so raw user content can never
 * inject markup. Intentionally small: headings, fenced code (with language &
 * copy trigger), lists, grouped blockquotes, horizontal rules, tables,
 * inline code, bold and italic. (Preview does not need full CommonMark.)
 */

import type { Citation } from '@/api/types'

export function escapeHtml(input: string): string {
  return input
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

function findCitationIndex(
  rawBracketInner: string,
  citations: Citation[],
): number {
  const sMatch = /^S(\d+)$/.exec(rawBracketInner)
  if (sMatch) {
    const sid = `S${sMatch[1]}`
    return citations.findIndex((c) => c.source_id === sid)
  }
  const pageMatch = /^(.+?)\s+p\.(\d+)$/.exec(rawBracketInner)
  if (pageMatch) {
    const escapedFilename = pageMatch[1].trim()
    const pageNo = Number(pageMatch[2])
    return citations.findIndex(
      (c) => escapeHtml(c.filename) === escapedFilename && c.page_no === pageNo,
    )
  }
  return -1
}

function renderInline(text: string, citations?: Citation[]): string {
  const codeSpans: string[] = []
  const protectedText = text.replace(/`([^`]+)`/g, (_match, code: string) => {
    const token = `\u0000CODE_${codeSpans.length}\u0000`
    codeSpans.push(`<code>${code}</code>`)
    return token
  })

  const linkSpans: string[] = []
  const withLinks = protectedText.replace(
    /\[([^\[\]\n]+)\]\((https?:\/\/[^\s"'<>()]+)\)/g,
    (_match, label: string, url: string) => {
      const token = `\u0000LINK_${linkSpans.length}\u0000`
      const safeLabel = label
        .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
        .replace(/(^|[^*])\*([^*\n]+)\*(?!\*)/g, '$1<em>$2</em>')
      linkSpans.push(
        `<a href="${url}" target="_blank" rel="noopener noreferrer" class="md-link">${safeLabel}</a>`,
      )
      return token
    },
  )

  let formatted = withLinks
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[^*])\*([^*\n]+)\*(?!\*)/g, '$1<em>$2</em>')

  if (citations?.length) {
    formatted = formatted.replace(
      /\[([^\[\]\n]{1,300}?)\]/g,
      (full, inner: string) => {
        const idx = findCitationIndex(inner, citations)
        if (idx < 0) return full
        const cite = citations[idx]
        const titleParts = [`${cite.filename} 第 ${cite.page_no} 页`]
        if (cite.heading_path) titleParts.push(cite.heading_path)
        const title = escapeHtml(titleParts.join(' · '))
        return `<button type="button" class="md-cite" data-cite-idx="${idx}" title="${title}">[${inner}]</button>`
      },
    )
  }

  return formatted
    .replace(/\u0000LINK_(\d+)\u0000/g, (_match, idx: string) => {
      return linkSpans[Number(idx)] ?? ''
    })
    .replace(/\u0000CODE_(\d+)\u0000/g, (_match, idx: string) => {
      return codeSpans[Number(idx)] ?? ''
    })
}

function isTableRow(line: string): boolean {
  return /^\s*\|.*\|\s*$/.test(line)
}

function isTableDivider(line: string): boolean {
  return (
    isTableRow(line) &&
    /^\s*\|?[\s:|-]+\|?\s*$/.test(line) &&
    line.includes('-')
  )
}

const _ESCAPED_PIPE = '\u0000PIPE\u0000'

function splitRow(line: string): string[] {
  const masked = line.trim().replace(/\\\|/g, _ESCAPED_PIPE)
  const trimmed = masked.replace(/^\|/, '').replace(/\|$/, '')
  return trimmed
    .split('|')
    .map((cell) => cell.trim().replaceAll(_ESCAPED_PIPE, '|'))
}

function renderTableCell(cell: string, citations?: Citation[]): string {
  return renderInline(cell, citations).replace(
    /&lt;br\s*\/?&gt;/gi,
    '<br />',
  )
}

function buildCodeBlock(codeLines: string[], lang: string): string {
  const label = lang || 'code'
  return [
    '<div class="md-code-block">',
    `<div class="md-code-head"><span class="md-code-lang">${label}</span><button type="button" class="md-code-copy" data-copy-code>复制</button></div>`,
    `<pre class="md-code"><code>${codeLines.join('\n')}</code></pre>`,
    '</div>',
  ].join('')
}

/**
 * Strip a leading `# Title` line when it duplicates the enclosing card/drawer heading.
 */
export function stripDuplicateHeading(content: string, title: string): string {
  const trimmedTitle = title.trim()
  if (!content || !trimmedTitle) return content
  const lines = content.replace(/\r\n?/g, '\n').split('\n')
  const firstIdx = lines.findIndex((line) => line.trim() !== '')
  if (firstIdx === -1) return content
  const match = /^#\s+(.+?)\s*$/.exec(lines[firstIdx])
  if (match && match[1].trim() === trimmedTitle) {
    return lines.slice(firstIdx + 1).join('\n').replace(/^\n+/, '')
  }
  return content
}

export function renderMarkdown(source: string, citations?: Citation[]): string {
  const escaped = escapeHtml(source.replace(/\r\n?/g, '\n'))
  const lines = escaped.split('\n')
  const out: string[] = []
  let inCode = false
  let codeLang = ''
  let codeLines: string[] = []
  let listTag: 'ul' | 'ol' | null = null
  let quoteLines: string[] = []

  const closeList = () => {
    if (listTag) {
      out.push(`</${listTag}>`)
      listTag = null
    }
  }

  const closeQuote = () => {
    if (quoteLines.length > 0) {
      const inner = quoteLines.map((item) => renderInline(item, citations)).join('<br />')
      out.push(`<blockquote><p>${inner}</p></blockquote>`)
      quoteLines = []
    }
  }

  for (let index = 0; index < lines.length; index += 1) {
    const line = lines[index]
    const trimmed = line.trim()

    if (inCode) {
      if (/^```\s*$/.test(trimmed)) {
        out.push(buildCodeBlock(codeLines, codeLang))
        codeLines = []
        codeLang = ''
        inCode = false
      } else {
        codeLines.push(line)
      }
      continue
    }

    const fenceOpen = /^```([\w.+-]*)\s*$/.exec(trimmed)
    if (fenceOpen) {
      closeList()
      closeQuote()
      inCode = true
      codeLang = fenceOpen[1] ?? ''
      continue
    }

    // pipe table: header row followed by a --- divider row
    if (
      isTableRow(line) &&
      index + 1 < lines.length &&
      isTableDivider(lines[index + 1])
    ) {
      closeList()
      closeQuote()
      const header = splitRow(line)
      const rows: string[][] = []
      let cursor = index + 2
      while (cursor < lines.length && isTableRow(lines[cursor])) {
        rows.push(splitRow(lines[cursor]))
        cursor += 1
      }
      out.push('<div class="md-table-wrap"><table class="md-table"><thead><tr>')
      for (const cell of header) out.push(`<th>${renderTableCell(cell, citations)}</th>`)
      out.push('</tr></thead><tbody>')
      for (const row of rows) {
        out.push('<tr>')
        for (let column = 0; column < header.length; column += 1) {
          out.push(`<td>${renderTableCell(row[column] ?? '', citations)}</td>`)
        }
        out.push('</tr>')
      }
      out.push('</tbody></table></div>')
      index = cursor - 1
      continue
    }

    const quote = /^\s*&gt;\s?(.*)$/.exec(line)
    if (quote) {
      closeList()
      quoteLines.push(quote[1])
      continue
    }

    closeQuote()

    if (/^\s*(?:---+|\*\*\*+|___+)\s*$/.test(line)) {
      closeList()
      out.push('<hr />')
      continue
    }

    const heading = /^(#{1,6})\s+(.*)$/.exec(line)
    if (heading) {
      closeList()
      const level = heading[1].length
      out.push(`<h${level}>${renderInline(heading[2], citations)}</h${level}>`)
      continue
    }

    const unordered = /^\s*[-*+]\s+(.*)$/.exec(line)
    if (unordered) {
      if (listTag !== 'ul') {
        closeList()
        out.push('<ul>')
        listTag = 'ul'
      }
      out.push(`<li>${renderInline(unordered[1], citations)}</li>`)
      continue
    }

    const ordered = /^\s*\d+\.\s+(.*)$/.exec(line)
    if (ordered) {
      if (listTag !== 'ol') {
        closeList()
        out.push('<ol>')
        listTag = 'ol'
      }
      out.push(`<li>${renderInline(ordered[1], citations)}</li>`)
      continue
    }

    if (trimmed === '') {
      closeList()
      continue
    }

    closeList()
    out.push(`<p>${renderInline(line.replace(/\s+$/, ''), citations)}</p>`)
  }

  if (inCode) {
    out.push(buildCodeBlock(codeLines, codeLang))
  }
  closeQuote()
  closeList()
  return out.join('\n')
}
