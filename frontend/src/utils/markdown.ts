/**
 * Publication-grade Markdown -> HTML renderer built on markdown-it, KaTeX,
 * markdown-it-footnote, and tree-shaken highlight.js core languages.
 *
 * Security guarantees:
 *   - `html: false` (raw HTML tags are always escaped)
 *   - strict link allowlist (`http://`, `https://`, and internal footnote anchors `#fn...`)
 *   - external links always get `target="_blank" rel="noopener noreferrer" class="md-link"`
 *   - citation buttons only rewrite plain text tokens (skipping code blocks & math)
 */

import hljs from 'highlight.js/lib/core'
import bash from 'highlight.js/lib/languages/bash'
import c from 'highlight.js/lib/languages/c'
import cpp from 'highlight.js/lib/languages/cpp'
import css from 'highlight.js/lib/languages/css'
import diff from 'highlight.js/lib/languages/diff'
import go from 'highlight.js/lib/languages/go'
import java from 'highlight.js/lib/languages/java'
import javascript from 'highlight.js/lib/languages/javascript'
import json from 'highlight.js/lib/languages/json'
import markdownLang from 'highlight.js/lib/languages/markdown'
import python from 'highlight.js/lib/languages/python'
import rust from 'highlight.js/lib/languages/rust'
import sql from 'highlight.js/lib/languages/sql'
import typescript from 'highlight.js/lib/languages/typescript'
import xml from 'highlight.js/lib/languages/xml'
import yaml from 'highlight.js/lib/languages/yaml'
import MarkdownIt, { type MarkdownIt as MarkdownItInstance, type Token } from 'markdown-it'
import footnote from 'markdown-it-footnote'

import type { Citation } from '@/api/types'
import { markdownMathPlugin } from './markdownMath'

hljs.registerLanguage('python', python)
hljs.registerLanguage('py', python)
hljs.registerLanguage('typescript', typescript)
hljs.registerLanguage('ts', typescript)
hljs.registerLanguage('javascript', javascript)
hljs.registerLanguage('js', javascript)
hljs.registerLanguage('json', json)
hljs.registerLanguage('bash', bash)
hljs.registerLanguage('sh', bash)
hljs.registerLanguage('shell', bash)
hljs.registerLanguage('sql', sql)
hljs.registerLanguage('yaml', yaml)
hljs.registerLanguage('yml', yaml)
hljs.registerLanguage('xml', xml)
hljs.registerLanguage('html', xml)
hljs.registerLanguage('css', css)
hljs.registerLanguage('markdown', markdownLang)
hljs.registerLanguage('md', markdownLang)
hljs.registerLanguage('diff', diff)
hljs.registerLanguage('go', go)
hljs.registerLanguage('rust', rust)
hljs.registerLanguage('rs', rust)
hljs.registerLanguage('java', java)
hljs.registerLanguage('c', c)
hljs.registerLanguage('cpp', cpp)

export function escapeHtml(input: string): string {
  return input
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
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

const SAFE_LINK_RE = /^(?:https?:\/\/|#fn(?:ref)?(?:-[a-z0-9_-]+-)?\d+(?::\d+)?$)/i
const DOC_ID_SANITIZE_RE = /[^a-zA-Z0-9_-]/g
const TASK_ITEM_RE = /^\[( |x|X)\]\s+/
const CITATION_BRACKET_RE = /\[([^\[\]\n]{1,300}?)\]/g

function findCitationIndex(rawInner: string, citations: Citation[]): number {
  const sMatch = /^S(\d+)$/.exec(rawInner)
  if (sMatch) {
    const sid = `S${sMatch[1]}`
    return citations.findIndex((c) => c.source_id === sid)
  }
  const pageMatch = /^(.+?)\s+p\.(\d+)$/.exec(rawInner)
  if (pageMatch) {
    const filename = pageMatch[1].trim()
    const pageNo = Number(pageMatch[2])
    return citations.findIndex(
      (c) => c.filename === filename && c.page_no === pageNo,
    )
  }
  return -1
}

function buildCodeBlockHtml(rawCode: string, rawLang: string): string {
  const lang = rawLang.trim().split(/\s+/)[0]?.toLowerCase() ?? ''
  const label = escapeHtml(lang || 'code')
  const trimmedCode = rawCode.replace(/\n$/, '')
  let highlighted: string
  let langClass = 'hljs'
  if (lang && hljs.getLanguage(lang)) {
    try {
      highlighted = hljs.highlight(trimmedCode, { language: lang, ignoreIllegals: true }).value
      langClass = `hljs language-${escapeHtml(lang)}`
    } catch {
      highlighted = escapeHtml(trimmedCode)
    }
  } else {
    highlighted = escapeHtml(trimmedCode)
  }
  return [
    '<div class="md-code-block">',
    `<div class="md-code-head"><span class="md-code-lang">${label}</span><button type="button" class="md-code-copy" data-copy-code>复制</button></div>`,
    `<pre class="md-code"><code class="${langClass}">${highlighted}</code></pre>`,
    '</div>',
  ].join('')
}

function applyTaskLists(md: MarkdownItInstance): void {
  md.core.ruler.after('inline', 'task_lists', (state) => {
    const tokens = state.tokens
    for (let i = 2; i < tokens.length; i += 1) {
      const inlineToken = tokens[i]
      const paraOpen = tokens[i - 1]
      const listItemOpen = tokens[i - 2]
      if (
        inlineToken.type !== 'inline' ||
        paraOpen.type !== 'paragraph_open' ||
        listItemOpen.type !== 'list_item_open' ||
        !inlineToken.children?.length
      ) {
        continue
      }
      const firstChild = inlineToken.children[0]
      if (firstChild.type !== 'text') continue
      const match = TASK_ITEM_RE.exec(firstChild.content)
      if (!match) continue

      const checked = match[1].toLowerCase() === 'x'
      firstChild.content = firstChild.content.slice(match[0].length)

      const checkboxToken = new state.Token('task_checkbox', 'input', 0)
      checkboxToken.meta = { checked }
      inlineToken.children.unshift(checkboxToken)

      listItemOpen.attrJoin('class', 'md-task-item')
      // Mark enclosing bullet_list_open once (avoid duplicate class names)
      for (let j = i - 3; j >= 0; j -= 1) {
        if (tokens[j].type === 'bullet_list_open') {
          const existing = String(tokens[j].attrGet('class') ?? '')
          if (!existing.split(/\s+/).includes('md-task-list')) {
            tokens[j].attrJoin('class', 'md-task-list')
          }
          break
        }
        if (tokens[j].type === 'ordered_list_open') break
      }
    }
  })

  md.renderer.rules.task_checkbox = (tokens, idx) => {
    const checked = Boolean(tokens[idx].meta?.checked)
    return `<input type="checkbox" class="md-task-checkbox" disabled${checked ? ' checked' : ''} aria-label="${checked ? '已完成' : '未完成'}" />`
  }
}

function applyCitations(md: MarkdownItInstance): void {
  md.core.ruler.after('task_lists', 'mousehole_citations', (state) => {
    const citations = (state.env as { citations?: Citation[] } | undefined)?.citations
    if (!citations?.length) return

    for (const blockToken of state.tokens) {
      if (blockToken.type !== 'inline' || !blockToken.children?.length) continue
      const nextChildren: Token[] = []
      for (const child of blockToken.children) {
        if (child.type !== 'text' || !child.content.includes('[')) {
          nextChildren.push(child)
          continue
        }
        const text = child.content
        CITATION_BRACKET_RE.lastIndex = 0
        let lastIndex = 0
        let mutated = false
        let match: RegExpExecArray | null
        while ((match = CITATION_BRACKET_RE.exec(text)) !== null) {
          const inner = match[1]
          const citeIdx = findCitationIndex(inner, citations)
          if (citeIdx < 0) continue
          mutated = true
          if (match.index > lastIndex) {
            const before = new state.Token('text', '', 0)
            before.content = text.slice(lastIndex, match.index)
            nextChildren.push(before)
          }
          const citeToken = new state.Token('citation_button', 'button', 0)
          citeToken.meta = {
            idx: citeIdx,
            inner,
            citation: citations[citeIdx],
          }
          nextChildren.push(citeToken)
          lastIndex = match.index + match[0].length
        }
        if (!mutated) {
          nextChildren.push(child)
        } else if (lastIndex < text.length) {
          const tail = new state.Token('text', '', 0)
          tail.content = text.slice(lastIndex)
          nextChildren.push(tail)
        }
      }
      blockToken.children = nextChildren
    }
  })

  md.renderer.rules.citation_button = (tokens, idx) => {
    const meta = tokens[idx].meta as { idx: number; inner: string; citation: Citation }
    const cite = meta.citation
    const titleParts = [`${cite.filename} 第 ${cite.page_no} 页`]
    if (cite.heading_path) titleParts.push(cite.heading_path)
    const title = escapeHtml(titleParts.join(' · '))
    return `<button type="button" class="md-cite" data-cite-idx="${meta.idx}" title="${title}">[${escapeHtml(meta.inner)}]</button>`
  }
}

function applySafeTableCellBreaks(md: MarkdownItInstance): void {
  const BR_RE = /<br\s*\/?>/gi
  md.core.ruler.after('mousehole_citations', 'safe_table_br', (state) => {
    let inTableCell = false
    for (const token of state.tokens) {
      if (token.type === 'th_open' || token.type === 'td_open') {
        inTableCell = true
        continue
      }
      if (token.type === 'th_close' || token.type === 'td_close') {
        inTableCell = false
        continue
      }
      if (!inTableCell || token.type !== 'inline' || !token.children?.length) continue
      const nextChildren: Token[] = []
      for (const child of token.children) {
        if (child.type !== 'text' || !BR_RE.test(child.content)) {
          nextChildren.push(child)
          continue
        }
        BR_RE.lastIndex = 0
        const parts = child.content.split(BR_RE)
        parts.forEach((part, idx) => {
          if (idx > 0) {
            nextChildren.push(new state.Token('hardbreak', 'br', 0))
          }
          if (part) {
            const textTok = new state.Token('text', '', 0)
            textTok.content = part
            nextChildren.push(textTok)
          }
        })
      }
      token.children = nextChildren
    }
  })
}

function createMarkdownRenderer(): MarkdownItInstance {
  const md = new MarkdownIt({
    html: false,
    linkify: false,
    typographer: false,
    breaks: true,
  })

  md.validateLink = (url: string) => SAFE_LINK_RE.test(url.trim())

  md.use(footnote)
  md.use(markdownMathPlugin)
  applyTaskLists(md)
  applyCitations(md)
  applySafeTableCellBreaks(md)

  const defaultLinkOpen =
    md.renderer.rules.link_open ??
    ((tokens, idx, options, _env, self) => self.renderToken(tokens, idx, options))

  md.renderer.rules.link_open = (tokens, idx, options, env, self) => {
    const token = tokens[idx]
    const href = String(token.attrGet('href') ?? '')
    if (/^https?:\/\//i.test(href)) {
      token.attrSet('target', '_blank')
      token.attrSet('rel', 'noopener noreferrer')
      token.attrJoin('class', 'md-link')
    }
    return defaultLinkOpen(tokens, idx, options, env, self)
  }

  // Block Markdown image rendering (`![alt](url)`) to prevent external tracking/exfiltration.
  md.renderer.rules.image = (tokens, idx, options, env, self) => {
    const token = tokens[idx]
    const alt = token.children?.length
      ? self.renderInlineAsText(token.children, options, env).trim()
      : (token.content ?? '').trim()
    const label = alt ? `[图片：${escapeHtml(alt)}]` : '[图片]'
    return `<span class="md-img-blocked" title="已阻止加载外部图片">${label}</span>`
  }

  md.renderer.rules.fence = (tokens, idx) => {
    const token = tokens[idx]
    return `${buildCodeBlockHtml(token.content, token.info)}\n`
  }

  md.renderer.rules.code_block = (tokens, idx) => {
    return `${buildCodeBlockHtml(tokens[idx].content, '')}\n`
  }

  md.renderer.rules.table_open = () => '<div class="md-table-wrap"><table class="md-table">\n'
  md.renderer.rules.table_close = () => '</table></div>\n'

  md.renderer.rules.footnote_ref = (tokens, idx, options, env, slf) => {
    const id = slf.rules.footnote_anchor_name?.(tokens, idx, options, env, slf) ?? ''
    const caption = slf.rules.footnote_caption?.(tokens, idx, options, env, slf) ?? ''
    let refid = id
    const meta = (tokens[idx].meta ?? {}) as { subId?: number }
    if ((meta.subId ?? 0) > 0) refid += `:${meta.subId}`
    return `<sup class="footnote-ref"><a href="#fn${id}" id="fnref${refid}" class="md-footnote-link">${caption}</a></sup>`
  }

  return md
}

const renderer = createMarkdownRenderer()

export interface RenderMarkdownOptions {
  citations?: Citation[]
  docId?: string
}

export function renderMarkdown(
  source: string,
  citationsOrOptions?: Citation[] | RenderMarkdownOptions,
): string {
  const normalized = (source ?? '').replace(/\r\n?/g, '\n')
  const env: { citations?: Citation[]; docId?: string } = {}
  if (Array.isArray(citationsOrOptions)) {
    env.citations = citationsOrOptions
  } else if (citationsOrOptions) {
    env.citations = citationsOrOptions.citations
    if (citationsOrOptions.docId) {
      const safeDocId = citationsOrOptions.docId.replace(DOC_ID_SANITIZE_RE, '')
      if (safeDocId) env.docId = safeDocId
    }
  }
  return renderer.render(normalized, env)
}
