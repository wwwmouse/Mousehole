import { describe, expect, it } from 'vitest'

import { diffLines, diffStats } from '@/utils/diff'

describe('diffLines', () => {
  it('marks identical documents as unchanged', () => {
    const lines = diffLines('# Title\nLine A', '# Title\nLine A')
    expect(diffStats(lines)).toEqual({ added: 0, removed: 0, unchanged: 2 })
  })

  it('tracks additions, deletions, and line numbers', () => {
    const lines = diffLines('alpha\nbeta\ngamma', 'alpha\nbeta updated\ndelta\ngamma')
    expect(lines).toEqual([
      { type: 'same', text: 'alpha', oldLine: 1, newLine: 1 },
      { type: 'del', text: 'beta', oldLine: 2 },
      { type: 'add', text: 'beta updated', newLine: 2 },
      { type: 'add', text: 'delta', newLine: 3 },
      { type: 'same', text: 'gamma', oldLine: 3, newLine: 4 },
    ])
    expect(diffStats(lines)).toEqual({ added: 2, removed: 1, unchanged: 2 })
  })
})
