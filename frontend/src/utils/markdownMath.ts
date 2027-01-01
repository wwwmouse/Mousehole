/**
 * Self-contained markdown-it plugin for KaTeX inline (`$...$`) and display (`$$...$$`) math.
 * Implements strict Pandoc-style currency guards so prices like `$100` or `$50 - $80`
 * are never misparsed as formulas.
 */
import katex from 'katex'
import 'katex/dist/katex.min.css'
import type { MarkdownIt, StateBlock, StateInline } from 'markdown-it'

function isWhitespace(ch: number): boolean {
  return ch === 0x20 || ch === 0x09 || ch === 0x0a || ch === 0x0d
}

function isAsciiDigit(ch: number): boolean {
  return ch >= 0x30 && ch <= 0x39
}

function isAsciiAlnum(ch: number): boolean {
  return (
    isAsciiDigit(ch) ||
    (ch >= 0x41 && ch <= 0x5a) ||
    (ch >= 0x61 && ch <= 0x7a)
  )
}

function mathInlineRule(state: StateInline, silent: boolean): boolean {
  const start = state.pos
  const src = state.src
  if (src.charCodeAt(start) !== 0x24 /* $ */) return false

  // Ignore `$$` (handled as block or literal) and escaped `\$` (markdown-it handles escape).
  if (start + 1 < state.posMax && src.charCodeAt(start + 1) === 0x24) {
    return false
  }
  // Opening `$` must not be immediately preceded by an alphanumeric char (e.g. `foo$bar`).
  if (start > 0 && isAsciiAlnum(src.charCodeAt(start - 1))) {
    return false
  }
  // Opening `$` must not be immediately followed by whitespace.
  if (start + 1 >= state.posMax || isWhitespace(src.charCodeAt(start + 1))) {
    return false
  }
  // Standalone currency guard: e.g. `$50`, `$12.50，`, `$1,200 ` followed by
  // whitespace or prose punctuation must stay literal so it cannot swallow a later `$x+y$`.
  const afterOpen = src.slice(start + 1, Math.min(state.posMax, start + 24))
  if (/^\d+(?:[.,]\d+)*(?=[\s,，。；;、：:！？!?)）\]】–—~]|-(?:\s|\$|\d)|$)/.test(afterOpen)) {
    return false
  }

  let match = start + 1
  while ((match = src.indexOf('$', match)) !== -1 && match < state.posMax) {
    // Skip escaped dollar signs `\$`.
    let backslashes = 0
    let pos = match - 1
    while (pos >= start && src.charCodeAt(pos) === 0x5c) {
      backslashes += 1
      pos -= 1
    }
    if (backslashes % 2 === 1) {
      match += 1
      continue
    }

    // Closing `$` cannot be preceded by whitespace.
    if (isWhitespace(src.charCodeAt(match - 1))) {
      match += 1
      continue
    }
    // Closing `$` cannot be immediately followed by a digit (avoids `$50 - $80`).
    if (match + 1 < state.posMax && isAsciiDigit(src.charCodeAt(match + 1))) {
      return false
    }

    const content = src.slice(start + 1, match)
    if (!content.trim() || content.includes('\n')) {
      return false
    }

    // Single-dollar currency guard: bare numbers like `$100$` or `$1,200.00$` aren't useful math;
    // more importantly, `$50 and $80` has spaces around `and`, where the segment between `$`
    // is `50 and ` (fails trailing-whitespace check above). This extra guard handles `$100–$200`
    // where the closing `$` is followed by digits (already blocked above) and `$100-$200`
    // where there is a leading number followed by dash/punctuation only.
    if (/^\d+(?:[.,]\d+)?\s*[-–—~到至与和]/.test(content)) {
      return false
    }

    if (!silent) {
      const token = state.push('math_inline', 'math', 0)
      token.markup = '$'
      token.content = content
    }
    state.pos = match + 1
    return true
  }

  return false
}

function mathBlockRule(
  state: StateBlock,
  startLine: number,
  endLine: number,
  silent: boolean,
): boolean {
  let pos = state.bMarks[startLine] + state.tShift[startLine]
  let max = state.eMarks[startLine]
  if (pos + 2 > max) return false
  if (state.src.slice(pos, pos + 2) !== '$$') return false

  pos += 2
  const firstLine = state.src.slice(pos, max)
  const trimmedFirst = firstLine.trim()

  // Single-line display math: `$$E = mc^2$$`
  if (trimmedFirst.endsWith('$$') && trimmedFirst.length >= 2) {
    const content = trimmedFirst.slice(0, -2).trim()
    if (!content) return false
    if (silent) return true
    const token = state.push('math_block', 'math', 0)
    token.block = true
    token.content = content
    token.map = [startLine, startLine + 1]
    token.markup = '$$'
    state.line = startLine + 1
    return true
  }

  // Multi-line display math
  let nextLine = startLine
  let found = false
  let lastLineContent = ''

  while (nextLine + 1 < endLine) {
    nextLine += 1
    pos = state.bMarks[nextLine] + state.tShift[nextLine]
    max = state.eMarks[nextLine]
    if (pos < max && state.tShift[nextLine] < state.blkIndent) {
      break
    }
    const lineText = state.src.slice(pos, max)
    const trimmed = lineText.trim()
    if (trimmed === '$$') {
      found = true
      break
    }
    if (trimmed.endsWith('$$')) {
      lastLineContent = lineText.slice(0, lineText.lastIndexOf('$$'))
      found = true
      break
    }
  }

  if (!found) return false
  if (silent) return true

  const middleLines = state.getLines(startLine + 1, nextLine, state.tShift[startLine], true)
  const parts = [firstLine, middleLines, lastLineContent].filter((p) => p !== '')
  const content = parts.join('\n').trim()

  const token = state.push('math_block', 'math', 0)
  token.block = true
  token.content = content
  token.map = [startLine, nextLine + 1]
  token.markup = '$$'
  state.line = nextLine + 1
  return true
}

function renderKatex(tex: string, displayMode: boolean): string {
  try {
    return katex.renderToString(tex, {
      displayMode,
      throwOnError: false,
      strict: 'ignore',
      trust: false,
      maxSize: 20,
      maxExpand: 300,
    })
  } catch {
    return tex
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
  }
}

export function markdownMathPlugin(md: MarkdownIt): void {
  md.inline.ruler.after('escape', 'math_inline', mathInlineRule)
  md.block.ruler.after('blockquote', 'math_block', mathBlockRule, {
    alt: ['paragraph', 'reference', 'blockquote', 'list'],
  })
  md.renderer.rules.math_inline = (tokens, idx) =>
    `<span class="md-math-inline">${renderKatex(tokens[idx].content, false)}</span>`
  md.renderer.rules.math_block = (tokens, idx) =>
    `<div class="md-math-block">${renderKatex(tokens[idx].content, true)}</div>\n`
}
