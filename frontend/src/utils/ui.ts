export type SortDirection = 'asc' | 'desc'

export interface SortState {
  key: string
  dir: SortDirection
}

/**
 * Clamp a split-pane dimension within [min, max], falling back gracefully
 * if min > max.
 */
export function clampSplitWidth(value: number, min: number, max: number): number {
  const low = Math.min(min, max)
  const high = Math.max(min, max)
  if (!Number.isFinite(value)) return low
  return Math.min(high, Math.max(low, Math.round(value)))
}

/**
 * Compute next column sort state: clicking a new column starts ascending
 * (or caller-specified initial direction); clicking the active column toggles.
 */
export function nextSortState(
  currentKey: string | null,
  currentDir: SortDirection,
  clickedKey: string,
  defaultDir: SortDirection = 'asc',
): SortState {
  if (currentKey === clickedKey) {
    return { key: clickedKey, dir: currentDir === 'asc' ? 'desc' : 'asc' }
  }
  return { key: clickedKey, dir: defaultDir }
}

/**
 * Stable, null-safe row sort helper for Index-archetype tables.
 */
export function sortRows<T>(
  rows: readonly T[],
  key: string | null,
  dir: SortDirection,
  accessor?: (row: T, key: string) => unknown,
): T[] {
  if (!key) return [...rows]
  const read =
    accessor ?? ((row: T, k: string) => (row as Record<string, unknown>)[k])
  const factor = dir === 'asc' ? 1 : -1

  return rows
    .map((row, index) => ({ row, index, value: read(row, key) }))
    .sort((a, b) => {
      const av = a.value
      const bv = b.value
      const aEmpty = av === null || av === undefined || av === ''
      const bEmpty = bv === null || bv === undefined || bv === ''
      if (aEmpty && bEmpty) return a.index - b.index
      if (aEmpty) return 1
      if (bEmpty) return -1

      let cmp = 0
      if (typeof av === 'number' && typeof bv === 'number') {
        cmp = av - bv
      } else {
        cmp = String(av).localeCompare(String(bv), 'zh-CN', { numeric: true })
      }
      return cmp !== 0 ? cmp * factor : a.index - b.index
    })
    .map((entry) => entry.row)
}
