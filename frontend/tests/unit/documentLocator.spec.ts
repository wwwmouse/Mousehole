import { describe, expect, it } from 'vitest'

import {
  csvToMarkdownTable,
  extractChunkMatchLines,
  hasMarkdownTable,
  locatePlainTextRange,
  scoreBlockIndices,
} from '@/utils/documentLocator'

describe('documentLocator helpers', () => {
  it('detects markdown pipe tables accurately', () => {
    expect(hasMarkdownTable('| 部门 | 金额 |\n| --- | --- |\n| 研发 | 100 |')).toBe(true)
    expect(hasMarkdownTable('普通段落 | 不是表格')).toBe(false)
  })

  it('converts CSV with quoted commas, escaped quotes and newlines into markdown table', () => {
    const csv = '\uFEFF部门,指标,"备注,说明"\n研发中心,"1,200","含""引号""\n第二行"'
    const md = csvToMarkdownTable(csv)
    expect(md).toContain('| 部门 | 指标 | 备注,说明 |')
    expect(md).toContain('| --- | --- | --- |')
    expect(md).toContain('| 研发中心 | 1,200 | 含"引号"<br>第二行 |')
  })

  it('skips repeated table headers and continuation markers when extracting chunk match lines', () => {
    const chunk = [
      '*(表格续)*',
      '| 科目 | Q1 | Q2 |',
      '| --- | --- | --- |',
      '| 云基础设施 | 320 万 | 480 万 |',
      '| 安全合规 | 95 万 | 110 万 |',
    ].join('\n')

    const lines = extractChunkMatchLines(chunk, 'table')
    expect(lines).toEqual(['云基础设施 320 万 480 万', '安全合规 95 万 110 万'])
  })

  it('locates table rows in rich preview using heading scope and cluster scoring', () => {
    const blocks = [
      { tag: 'h2', text: 'Sheet: 收入概览' },
      { tag: 'tr', text: '云基础设施 100 万 120 万' },
      { tag: 'tr', text: '合计 100' },
      { tag: 'h2', text: 'Sheet: 成本明细' },
      { tag: 'tr', text: '人力成本 500 万 520 万' },
      { tag: 'tr', text: '云基础设施 320 万 480 万' },
      { tag: 'tr', text: '合计 100' },
    ]
    const chunkText = [
      '| 科目 | Q1 | Q2 |',
      '| --- | --- | --- |',
      '| 云基础设施 | 320 万 | 480 万 |',
      '| 合计 | 100 |',
    ].join('\n')

    const hits = scoreBlockIndices(
      blocks,
      chunkText,
      'Sheet: 成本明细',
      'table',
    )
    expect(hits).toEqual([5, 6])
  })

  it('falls back to heading block if chunk body was edited and no lines match', () => {
    const blocks = [
      { tag: 'h2', text: '第一章 背景' },
      { tag: 'p', text: '原有正文内容' },
      { tag: 'h2', text: '第二章 核心结论' },
      { tag: 'p', text: '另一段完全不同的文字' },
    ]
    const hits = scoreBlockIndices(
      blocks,
      '人工修订过的完全不同摘要',
      '主文档 > 第二章 核心结论',
      'paragraph',
    )
    expect(hits).toEqual([2])
  })

  it('locates exact chunk text or falls back to PDF page marker in plain text', () => {
    const fullText = [
      '--- 第 1 页 ---',
      '封面内容。',
      '--- 第 2 页 ---',
      '第一段说明。\n第二段核心数据：全年增长 24.5%。\n第三段总结。',
    ].join('\n\n')

    const hit = locatePlainTextRange(
      fullText,
      '第二段核心数据：全年增长 24.5%。',
      2,
    )
    expect(hit).not.toBeNull()
    expect(fullText.slice(hit!.start, hit!.end)).toBe('第二段核心数据：全年增长 24.5%。')

    const pageFallback = locatePlainTextRange(fullText, 'OCR 找不到这段文本', 2)
    expect(pageFallback).not.toBeNull()
    expect(fullText.slice(pageFallback!.start, pageFallback!.end)).toBe('--- 第 2 页 ---')
  })

  it('falls back to page heading in rich preview when PDF text tab lacks exact snippet', () => {
    const blocks = [
      { tag: 'h4', text: '第 1 页' },
      { tag: 'p', text: '第一页文本' },
      { tag: 'h4', text: '第 2 页' },
      { tag: 'p', text: '第二页被 OCR 改写的内容' },
    ]
    const hits = scoreBlockIndices(blocks, '无法命中的残缺片段', null, 'paragraph', 2)
    expect(hits).toEqual([2])
  })
})
