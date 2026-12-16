import { describe, expect, it } from 'vitest'

import { escapeHtml, renderMarkdown, stripDuplicateHeading } from '@/utils/markdown'

describe('markdown renderer', () => {
  it('escapes raw HTML before formatting', () => {
    const html = renderMarkdown('<script>alert(1)</script> **safe**')
    expect(html).not.toContain('<script>')
    expect(html).toContain('&lt;script&gt;alert(1)&lt;/script&gt;')
    expect(html).toContain('<strong>safe</strong>')
    expect(escapeHtml('a > b & "c"')).toBe('a &gt; b &amp; &quot;c&quot;')
  })

  it('renders single and grouped blockquotes cleanly', () => {
    const html = renderMarkdown('> 第一行引用\n> 第二行引用\n\n普通段落')
    expect(html).toContain('<blockquote><p>第一行引用<br />第二行引用</p></blockquote>')
    expect(html).toContain('<p>普通段落</p>')
  })

  it('renders horizontal rules, bold, italic, and preserves inline code spans', () => {
    const html = renderMarkdown('重点 *斜体* 与 **加粗** 和 `a * b * c`\n\n---')
    expect(html).toContain('<em>斜体</em>')
    expect(html).toContain('<strong>加粗</strong>')
    expect(html).toContain('<code>a * b * c</code>')
    expect(html).toContain('<hr />')
  })

  it('renders fenced code blocks with language tag and copy button', () => {
    const html = renderMarkdown('```python\nprint("hi")\n```')
    expect(html).toContain('<div class="md-code-block">')
    expect(html).toContain('<span class="md-code-lang">python</span>')
    expect(html).toContain('data-copy-code')
    expect(html).toContain('<pre class="md-code"><code>print(&quot;hi&quot;)</code></pre>')
  })

  it('falls back to "code" label when fence has no language', () => {
    const html = renderMarkdown('```\nplain\n```')
    expect(html).toContain('<span class="md-code-lang">code</span>')
  })

  it('renders pipe tables with inline formatting, escaped pipes and <br> line breaks', () => {
    const html = renderMarkdown('| 列 | 值 |\n| --- | --- |\n| **A** \\| 组 | `1`<br>第二行 |')
    expect(html).toContain('<table class="md-table">')
    expect(html).toContain('<strong>A</strong> | 组')
    expect(html).toContain('<code>1</code><br />第二行')
  })

  it('strips duplicate leading H1 matching artifact title while preserving distinct headings', () => {
    expect(stripDuplicateHeading('# 总结报告\n\n正文内容', '总结报告')).toBe('正文内容')
    expect(stripDuplicateHeading('# 其他标题\n\n正文内容', '总结报告')).toBe('# 其他标题\n\n正文内容')
  })

  it('renders matched inline citations as clickable buttons while keeping inline code raw', () => {
    const html = renderMarkdown(
      '结论成立 [S1]，详见 [report.pdf p.3]，但 `[S1]` 代码内不转换。',
      [
        {
          file_id: 'f1',
          filename: 'report.pdf',
          page_no: 3,
          source_id: 'S1',
          chunk_id: 'c1',
          heading_path: '第二章 > 核心结论',
        },
      ],
    )
    expect(html).toContain('class="md-cite" data-cite-idx="0"')
    expect(html).toContain('>[S1]</button>')
    expect(html).toContain('>[report.pdf p.3]</button>')
    expect(html).toContain('<code>[S1]</code>')
  })
})
