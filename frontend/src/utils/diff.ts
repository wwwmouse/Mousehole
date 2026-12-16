/**
 * Lightweight line-level LCS diff utility for comparing Artifact versions
 * without pulling in external dependencies.
 */

export type DiffLineType = 'same' | 'add' | 'del'

export interface DiffLine {
  type: DiffLineType
  text: string
  oldLine?: number
  newLine?: number
}

export interface DiffStats {
  added: number
  removed: number
  unchanged: number
}

export function diffLines(before: string, after: string): DiffLine[] {
  const a = before.replace(/\r\n?/g, '\n').split('\n')
  const b = after.replace(/\r\n?/g, '\n').split('\n')
  const m = a.length
  const n = b.length

  // Guard pathological inputs (> 1600 lines total -> simple common prefix/suffix fallback)
  if (m * n > 600_000) {
    let prefix = 0
    while (prefix < m && prefix < n && a[prefix] === b[prefix]) prefix += 1
    let suffix = 0
    while (
      suffix < m - prefix &&
      suffix < n - prefix &&
      a[m - 1 - suffix] === b[n - 1 - suffix]
    ) {
      suffix += 1
    }
    const out: DiffLine[] = []
    for (let i = 0; i < prefix; i += 1) {
      out.push({ type: 'same', text: a[i], oldLine: i + 1, newLine: i + 1 })
    }
    for (let i = prefix; i < m - suffix; i += 1) {
      out.push({ type: 'del', text: a[i], oldLine: i + 1 })
    }
    for (let j = prefix; j < n - suffix; j += 1) {
      out.push({ type: 'add', text: b[j], newLine: j + 1 })
    }
    for (let k = 0; k < suffix; k += 1) {
      out.push({
        type: 'same',
        text: a[m - suffix + k],
        oldLine: m - suffix + k + 1,
        newLine: n - suffix + k + 1,
      })
    }
    return out
  }

  const dp: Uint32Array[] = Array.from({ length: m + 1 }, () => new Uint32Array(n + 1))
  for (let i = m - 1; i >= 0; i -= 1) {
    for (let j = n - 1; j >= 0; j -= 1) {
      dp[i][j] =
        a[i] === b[j]
          ? dp[i + 1][j + 1] + 1
          : Math.max(dp[i + 1][j], dp[i][j + 1])
    }
  }

  const result: DiffLine[] = []
  let i = 0
  let j = 0
  while (i < m && j < n) {
    if (a[i] === b[j]) {
      result.push({ type: 'same', text: a[i], oldLine: i + 1, newLine: j + 1 })
      i += 1
      j += 1
    } else if (dp[i + 1][j] >= dp[i][j + 1]) {
      result.push({ type: 'del', text: a[i], oldLine: i + 1 })
      i += 1
    } else {
      result.push({ type: 'add', text: b[j], newLine: j + 1 })
      j += 1
    }
  }
  while (i < m) {
    result.push({ type: 'del', text: a[i], oldLine: i + 1 })
    i += 1
  }
  while (j < n) {
    result.push({ type: 'add', text: b[j], newLine: j + 1 })
    j += 1
  }
  return result
}

export function diffStats(lines: DiffLine[]): DiffStats {
  let added = 0
  let removed = 0
  let unchanged = 0
  for (const line of lines) {
    if (line.type === 'add') added += 1
    else if (line.type === 'del') removed += 1
    else unchanged += 1
  }
  return { added, removed, unchanged }
}
