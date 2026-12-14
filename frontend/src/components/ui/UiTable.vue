<script setup lang="ts" generic="T extends Record<string, any>">
import { nextSortState, type SortDirection } from '@/utils/ui'

export interface UiTableColumn {
  key: string
  label: string
  width?: string
  align?: 'left' | 'right' | 'center'
  sortable?: boolean
  mono?: boolean
}

const props = withDefaults(
  defineProps<{
    columns: UiTableColumn[]
    rows: T[]
    rowKey?: string | ((row: T) => string)
    sortKey?: string | null
    sortDir?: SortDirection
    selectedKey?: string | null
    clickable?: boolean
    dense?: boolean
    emptyText?: string
  }>(),
  {
    rowKey: 'id',
    sortKey: null,
    sortDir: 'asc',
    selectedKey: null,
    clickable: false,
    dense: false,
    emptyText: '暂无数据',
  },
)

const emit = defineEmits<{
  sort: [payload: { key: string; dir: SortDirection }]
  'row-click': [row: T]
}>()

function resolveKey(row: T, index: number): string {
  if (typeof props.rowKey === 'function') return props.rowKey(row)
  const val = row[props.rowKey]
  return val !== undefined && val !== null ? String(val) : String(index)
}

function toggleSort(col: UiTableColumn): void {
  if (!col.sortable) return
  emit('sort', nextSortState(props.sortKey, props.sortDir, col.key))
}
</script>

<template>
  <div class="ui-table-wrap">
    <table class="ui-table" :class="{ 'ui-table--dense': dense }">
      <colgroup>
        <col
          v-for="col in columns"
          :key="col.key"
          :style="col.width ? { width: col.width } : undefined"
        />
      </colgroup>
      <thead>
        <tr>
          <th
            v-for="col in columns"
            :key="col.key"
            scope="col"
            :class="[
              `ui-table__align-${col.align ?? 'left'}`,
              { 'ui-table__th--sortable': col.sortable },
            ]"
            :aria-sort="
              col.sortable && sortKey === col.key
                ? sortDir === 'asc'
                  ? 'ascending'
                  : 'descending'
                : undefined
            "
          >
            <button
              v-if="col.sortable"
              type="button"
              class="ui-table__sort"
              :class="{ 'ui-table__sort--active': sortKey === col.key }"
              @click="toggleSort(col)"
            >
              <span>{{ col.label }}</span>
              <span class="ui-table__sort-mark" aria-hidden="true">
                {{ sortKey === col.key ? (sortDir === 'asc' ? '↑' : '↓') : '↕' }}
              </span>
            </button>
            <span v-else>{{ col.label }}</span>
          </th>
        </tr>
      </thead>
      <tbody v-if="rows.length > 0">
        <tr
          v-for="(row, index) in rows"
          :key="resolveKey(row, index)"
          :class="{
            'ui-table__row--clickable': clickable,
            'ui-table__row--selected':
              selectedKey !== null && resolveKey(row, index) === selectedKey,
          }"
          @click="clickable ? emit('row-click', row) : undefined"
        >
          <td
            v-for="col in columns"
            :key="col.key"
            :class="[
              `ui-table__align-${col.align ?? 'left'}`,
              { num: col.mono },
            ]"
          >
            <slot :name="`cell-${col.key}`" :row="row" :value="row[col.key]">
              {{ row[col.key] ?? '—' }}
            </slot>
          </td>
        </tr>
      </tbody>
      <tbody v-else>
        <tr class="ui-table__empty-row">
          <td :colspan="columns.length">
            <slot name="empty">{{ emptyText }}</slot>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.ui-table-wrap {
  width: 100%;
  overflow-x: auto;
  border: 1px solid var(--rule);
  border-radius: var(--radius-lg);
  background: var(--bg-paper);
  box-shadow: var(--shadow-xs), var(--surface-edge);
}

.ui-table {
  width: 100%;
  border-collapse: collapse;
  table-layout: auto;
  font-size: var(--text-sm);
}

.ui-table thead th {
  padding: 11px 16px;
  border-bottom: 1px solid var(--rule);
  background: var(--bg-subtle);
  color: var(--text-muted);
  font-size: var(--text-xs);
  font-weight: 500;
  white-space: nowrap;
  user-select: none;
}

.ui-table tbody td {
  padding: 12px 16px;
  border-bottom: 1px solid var(--rule);
  color: var(--text-secondary);
  vertical-align: middle;
  transition: background-color var(--dur-1) var(--ease-soft);
}

.ui-table--dense thead th {
  padding: 9px 12px;
}

.ui-table--dense tbody td {
  padding: 9px 12px;
}

.ui-table tbody tr:last-child td {
  border-bottom: 0;
}

.ui-table tbody tr:not(.ui-table__empty-row):hover td {
  background: var(--bg-hover);
}

.ui-table__row--clickable {
  cursor: pointer;
}

.ui-table tbody tr.ui-table__row--selected td {
  background: var(--accent-soft);
  color: var(--text);
}

.ui-table tbody tr.ui-table__row--selected td:first-child {
  box-shadow: inset 3px 0 0 var(--accent);
}

.ui-table tbody tr.ui-table__row--selected:hover td {
  background: var(--accent-soft);
}

.ui-table__align-left {
  text-align: left;
}

.ui-table__align-right {
  text-align: right;
}

.ui-table__align-center {
  text-align: center;
}

.ui-table__sort {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 0;
  border: 0;
  background: transparent;
  color: inherit;
  font: inherit;
  cursor: pointer;
  transition: color var(--dur-1) var(--ease-soft);
}

.ui-table__sort:hover,
.ui-table__sort--active {
  color: var(--text);
}

.ui-table__sort-mark {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.ui-table__sort--active .ui-table__sort-mark {
  color: var(--accent);
}

.ui-table__empty-row td {
  padding: var(--space-12) var(--space-4);
  text-align: center;
  color: var(--text-muted);
}
</style>
