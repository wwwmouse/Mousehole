/**
 * Minimal, dependency-free Markdown -> HTML renderer.
 * Output is always escaped before formatting, so raw user content can never
 * inject markup. Intentionally small: headings, fenced code, lists, quotes,
 * tables, inline code and bold. (Preview does not need full CommonMark.)
 */

export function escapeHtml(input: string): string {
  return input
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

function renderInline(text: string): string {
  return text
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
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

function splitRow(line: string): string[] {
  const trimmed = line.trim().replace(/^\|/, '').replace(/\|$/, '')
  return trimmed.split('|').map((cell) => cell.trim())
}

export function renderMarkdown(source: string): string {
  const escaped = escapeHtml(source.replace(/\r\n?/g, '\n'))
  const lines = escaped.split('\n')
  const out: string[] = []
  let inCode = false
  let codeLines: string[] = []
  let listTag: 'ul' | 'ol' | null = null

  const closeList = () => {
    if (listTag) {
      out.push(`</${listTag}>`)
      listTag = null
    }
  }

  for (let index = 0; index < lines.length; index += 1) {
    const line = lines[index]

    if (line.trim().startsWith('```')) {
      if (inCode) {
        out.push(`<pre class="md-code"><code>${codeLines.join('\n')}</code></pre>`)
        codeLines = []
        inCode = false
      } else {
        closeList()
        inCode = true
      }
      continue
    }

    if (inCode) {
      codeLines.push(line)
      continue
    }

    // pipe table: header row followed by a --- divider row
    if (
      isTableRow(line) &&
      index + 1 < lines.length &&
      isTableDivider(lines[index + 1])
    ) {
      closeList()
      const header = splitRow(line)
      const rows: string[][] = []
      let cursor = index + 2
      while (cursor < lines.length && isTableRow(lines[cursor])) {
        rows.push(splitRow(lines[cursor]))
        cursor += 1
      }
      out.push('<div class="md-table-wrap"><table class="md-table"><thead><tr>')
      for (const cell of header) out.push(`<th>${renderInline(cell)}</th>`)
      out.push('</tr></thead><tbody>')
      for (const row of rows) {
        out.push('<tr>')
        for (let column = 0; column < header.length; column += 1) {
          out.push(`<td>${renderInline(row[column] ?? '')}</td>`)
        }
        out.push('</tr>')
      }
      out.push('</tbody></table></div>')
      index = cursor - 1
      continue
    }

    const heading = /^(#{1,6})\s+(.*)$/.exec(line)
    if (heading) {
      closeList()
      const level = heading[1].length
      out.push(`<h${level}>${renderInline(heading[2])}</h${level}>`)
      continue
    }

    const unordered = /^\s*[-*+]\s+(.*)$/.exec(line)
    if (unordered) {
      if (listTag !== 'ul') {
        closeList()
        out.push('<ul>')
        listTag = 'ul'
      }
      out.push(`<li>${renderInline(unordered[1])}</li>`)
      continue
    }

    const ordered = /^\s*\d+\.\s+(.*)$/.exec(line)
    if (ordered) {
      if (listTag !== 'ol') {
        closeList()
        out.push('<ol>')
        listTag = 'ol'
      }
      out.push(`<li>${renderInline(ordered[1])}</li>`)
      continue
    }

    const quote = /^\s*>\s?(.*)$/.exec(line)
    if (quote) {
      closeList()
      out.push(`<blockquote>${renderInline(quote[1])}</blockquote>`)
      continue
    }

    if (line.trim() === '') {
      closeList()
      continue
    }

    closeList()
    out.push(`<p>${renderInline(line.replace(/\s+$/, ''))}</p>`)
  }

  if (inCode) {
    out.push(`<pre class="md-code"><code>${codeLines.join('\n')}</code></pre>`)
  }
  closeList()
  return out.join('\n')
}
