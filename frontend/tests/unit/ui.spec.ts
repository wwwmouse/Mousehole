import { describe, expect, it } from 'vitest'

import { clampSplitWidth, nextSortState, sortRows } from '@/utils/ui'

describe('clampSplitWidth', () => {
  it('clamps values within [min, max] and rounds to integer pixels', () => {
    expect(clampSplitWidth(300.4, 240, 520)).toBe(300)
    expect(clampSplitWidth(120, 240, 520)).toBe(240)
    expect(clampSplitWidth(800, 240, 520)).toBe(520)
  })

  it('handles inverted bounds and non-finite input safely', () => {
    expect(clampSplitWidth(300, 520, 240)).toBe(300)
    expect(clampSplitWidth(Number.NaN, 240, 520)).toBe(240)
  })
})

describe('nextSortState', () => {
  it('starts new columns ascending and toggles active columns', () => {
    expect(nextSortState(null, 'asc', 'name')).toEqual({ key: 'name', dir: 'asc' })
    expect(nextSortState('name', 'asc', 'name')).toEqual({ key: 'name', dir: 'desc' })
    expect(nextSortState('name', 'desc', 'name')).toEqual({ key: 'name', dir: 'asc' })
    expect(nextSortState('name', 'desc', 'size')).toEqual({ key: 'size', dir: 'asc' })
  })
})

describe('sortRows', () => {
  it('sorts numbers and strings stably while pushing empty values to the end', () => {
    const rows = [
      { id: '1', name: 'beta', size: 20 },
      { id: '2', name: 'alpha', size: null as number | null },
      { id: '3', name: 'gamma', size: 5 },
    ]
    expect(sortRows(rows, 'size', 'asc').map((r) => r.id)).toEqual(['3', '1', '2'])
    expect(sortRows(rows, 'size', 'desc').map((r) => r.id)).toEqual(['1', '3', '2'])
    expect(sortRows(rows, 'name', 'asc').map((r) => r.id)).toEqual(['2', '1', '3'])
  })
})
