import { describe, expect, it } from 'vitest'

import {
  extractCitationSentenceFromMarkdown,
  extractSentenceAtOffset,
} from '@/utils/citation'

describe('citation sentence extraction', () => {
  it('extracts Chinese sentence when citation is before or after punctuation', () => {
    const beforePunct = '前期背景介绍。第二季度营收达到 18.4% 同比增长。后续展望。'
    expect(
      extractSentenceAtOffset(beforePunct, beforePunct.indexOf('同比增长')),
    ).toBe('第二季度营收达到 18.4% 同比增长。')

    const afterPunct = '前期背景介绍。第二季度营收达到 18.4% 同比增长。 后续展望。'
    expect(
      extractSentenceAtOffset(afterPunct, afterPunct.indexOf('后续展望')),
    ).toBe('第二季度营收达到 18.4% 同比增长。')
  })

  it('ignores decimal points and version numbers when detecting English sentence ends', () => {
    const text =
      'First check v0.7.0 release notes. Revenue grew 18.4% YoY in Q2. Next sentence here.'
    const offsetInsideSecond = text.indexOf('in Q2') + 2
    expect(extractSentenceAtOffset(text, offsetInsideSecond)).toBe(
      'Revenue grew 18.4% YoY in Q2.',
    )

    const offsetAfterSecond = text.indexOf('Next sentence') - 1
    expect(extractSentenceAtOffset(text, offsetAfterSecond)).toBe(
      'Revenue grew 18.4% YoY in Q2.',
    )
  })

  it('handles closing quotes and consecutive citation markers in markdown', () => {
    const md =
      '前言说明。\n\n团队明确指出“核心指标已全部达标。”[S1][S2] 下一句总结如下。\n\n```ts\nconst x = "[S1]"\n```'
    const quote = extractCitationSentenceFromMarkdown(md, {
      file_id: 'f1',
      filename: 'report.pdf',
      page_no: 2,
      source_id: 'S1',
    })
    expect(quote).toBe('团队明确指出“核心指标已全部达标。”')
  })

  it('extracts full table row summary when citation sits inside a markdown table', () => {
    const md = [
      '| 部门 | Q2 营收 | 同比 |',
      '| --- | --- | --- |',
      '| 研发中心 | 1200 万 [S1] | +18.4% |',
      '| 市场部 | 800 万 | +5.2% |',
    ].join('\n')

    const quote = extractCitationSentenceFromMarkdown(md, {
      file_id: 'f2',
      filename: 'budget.xlsx',
      page_no: 1,
      source_id: 'S1',
    })
    expect(quote).toBe('研发中心 · 1200 万 · +18.4%')
  })

  it('returns null when citation marker only appears in code or is absent', () => {
    const md = '正文未直接标注引用，`[S1]` 仅出现在代码里。'
    expect(
      extractCitationSentenceFromMarkdown(md, {
        file_id: 'f1',
        filename: 'report.pdf',
        page_no: 1,
        source_id: 'S1',
      }),
    ).toBeNull()
  })

  it('falls back to [filename p.N] format when source_id is absent', () => {
    const md = '第一条无关内容。详细预算见附件数据 [budget.xlsx p.2]。'
    expect(
      extractCitationSentenceFromMarkdown(md, {
        file_id: 'f2',
        filename: 'budget.xlsx',
        page_no: 2,
      }),
    ).toBe('详细预算见附件数据。')
  })
})
