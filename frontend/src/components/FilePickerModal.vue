<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import EmptyState from '@/components/EmptyState.vue'
import LoadingState from '@/components/LoadingState.vue'
import Modal from '@/components/Modal.vue'
import { listFiles } from '@/api/endpoints'
import type { FileItem } from '@/api/types'
import { errorMessage } from '@/utils/errors'
import { fileTypeLabel, formatBytes, formatDate } from '@/utils/format'

const props = withDefaults(
  defineProps<{
    open: boolean
    title?: string
    description?: string
    excludeIds?: string[]
    confirmLabel?: string
  }>(),
  {
    title: '从 Library 选择文件',
    description: '选择只建立引用关系，不会复制或移动原始文件。',
    excludeIds: () => [],
    confirmLabel: '添加',
  },
)

const emit = defineEmits<{ close: []; selected: [files: FileItem[]] }>()

const search = ref('')
const files = ref<FileItem[]>([])
const loading = ref(false)
const loadError = ref<string | null>(null)
const selectedIds = ref<string[]>([])

const excluded = computed(() => new Set(props.excludeIds))

const visibleFiles = computed(() => files.value.filter((file) => !excluded.value.has(file.id)))

const allSelected = computed(
  () => visibleFiles.value.length > 0 && selectedIds.value.length === visibleFiles.value.length,
)

const selectedCount = computed(() => selectedIds.value.length)

let debounceTimer: number | undefined

function toggle(fileId: string): void {
  selectedIds.value = selectedIds.value.includes(fileId)
    ? selectedIds.value.filter((id) => id !== fileId)
    : [...selectedIds.value, fileId]
}

function toggleAll(): void {
  selectedIds.value = allSelected.value ? [] : visibleFiles.value.map((file) => file.id)
}

async function load(): Promise<void> {
  loading.value = true
  loadError.value = null
  try {
    files.value = await listFiles({ search: search.value.trim() || undefined, limit: 100 })
    selectedIds.value = selectedIds.value.filter((id) => files.value.some((file) => file.id === id))
  } catch (error) {
    loadError.value = errorMessage(error)
    files.value = []
  } finally {
    loading.value = false
  }
}

watch(
  () => props.open,
  (open) => {
    if (open) {
      search.value = ''
      selectedIds.value = []
      void load()
    }
  },
)

watch(search, () => {
  if (!props.open) return
  if (debounceTimer !== undefined) window.clearTimeout(debounceTimer)
  debounceTimer = window.setTimeout(() => void load(), 280)
})

function onConfirm(): void {
  const selected = files.value.filter((file) => selectedIds.value.includes(file.id))
  if (selected.length === 0) return
  emit('selected', selected)
}

function onClose(): void {
  emit('close')
}
</script>

<template>
  <Modal :open="open" :title="title" width="720px" :dismissible="true" @close="onClose">
    <div class="picker">
      <p class="picker-desc">{{ description }}</p>
      <div class="picker-toolbar">
        <div class="search-box">
          <AppIcon name="search" :size="15" />
          <input
            v-model="search"
            type="search"
            class="search-box__input"
            placeholder="搜索文件名…"
            aria-label="搜索文件"
          />
        </div>
        <button
          v-if="visibleFiles.length > 0"
          type="button"
          class="btn btn--ghost btn--sm"
          @click="toggleAll"
        >
          {{ allSelected ? '取消全选' : '全选' }}
        </button>
      </div>

      <div class="picker-list">
        <LoadingState v-if="loading" label="正在加载文件…" compact />
        <div v-else-if="loadError" class="picker-error">
          <p>{{ loadError }}</p>
          <button type="button" class="btn btn--ghost btn--sm" @click="load">重试</button>
        </div>
        <EmptyState
          v-else-if="visibleFiles.length === 0"
          icon="file"
          :title="search ? '没有匹配的文件' : 'Library 中还没有文件'"
          :description="search ? '尝试其他关键词，或先在 Library 上传文件。' : '请先在 Library 上传文档、结构化数据或设计文本文件。'"
          compact
        />
        <ul v-else class="file-rows">
          <li v-for="file in visibleFiles" :key="file.id">
            <label
              class="file-row"
              :class="{ 'file-row--selected': selectedIds.includes(file.id) }"
              data-glow
            >
              <input
                type="checkbox"
                class="checkbox"
                :checked="selectedIds.includes(file.id)"
                @change="toggle(file.id)"
              />
              <span class="file-row__icon">
                <AppIcon name="file" :size="15" />
              </span>
              <span class="file-row__main">
                <span class="file-row__name" :title="file.filename">{{ file.filename }}</span>
                <span class="file-row__meta">
                  {{ fileTypeLabel(file.file_type) }} · {{ formatBytes(file.size) }} · {{ formatDate(file.created_at) }}
                </span>
              </span>
            </label>
          </li>
        </ul>
      </div>
    </div>

    <template #footer>
      <span class="picker-count">{{ selectedCount > 0 ? `已选择 ${selectedCount} 个文件` : '未选择文件' }}</span>
      <button type="button" class="btn btn--ghost" @click="onClose">取消</button>
      <button type="button" class="btn btn--primary" :disabled="selectedCount === 0" @click="onConfirm">
        {{ confirmLabel }}
      </button>
    </template>
  </Modal>
</template>
<style scoped>
/* FilePickerModal · Aurora Glass
   File list inside the modal: dense, mono metadata, selection glow. */

.picker {
  display: flex;
  flex-direction: column;
  gap: 11px;
}

.picker-desc {
  margin: 0;
  font-size: 11.5px;
  line-height: 1.65;
  color: var(--text-faint);
}

.picker-toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
}

.search-box {
  display: flex;
  align-items: center;
  gap: 9px;
  flex: 1;
  min-width: 0;
  padding: 0 11px;
  border: 1px solid var(--glass-border);
  border-radius: var(--radius-sm);
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-faint);
  transition:
    border-color var(--dur-2) var(--ease-soft),
    background var(--dur-2) var(--ease-soft),
    box-shadow var(--dur-2) var(--ease-soft);
}

.search-box:hover {
  border-color: var(--border-strong);
}

.search-box:focus-within {
  border-color: var(--accent-border);
  background: rgba(122, 162, 255, 0.06);
  box-shadow:
    0 0 0 3px rgba(79, 124, 255, 0.16),
    0 0 20px -8px rgba(34, 211, 238, 0.5);
}

.search-box__input {
  flex: 1;
  min-width: 0;
  height: 34px;
  border: none;
  background: transparent;
  color: var(--text);
  font-size: 12.5px;
  outline: none;
}

.search-box__input::placeholder {
  color: var(--text-faint);
}

/* ------------------------------- list ------------------------------------ */

.picker-list {
  max-height: 46vh;
  min-height: 148px;
  overflow-y: auto;
  border: 1px solid rgba(255, 255, 255, 0.07);
  border-radius: var(--radius);
  background:
    linear-gradient(180deg, rgba(255, 255, 255, 0.02), rgba(255, 255, 255, 0) 120px),
    rgba(6, 8, 14, 0.55);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.05);
}

.picker-error {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 16px;
  color: var(--danger);
  font-size: 12.5px;
}

.picker-error p {
  margin: 0;
}

.file-rows {
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 1px;
  margin: 0;
  padding: 5px;
}

.file-row {
  position: relative;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  border: 1px solid transparent;
  border-radius: 10px;
  cursor: pointer;
  transition:
    background var(--dur-2) var(--ease-soft),
    border-color var(--dur-2) var(--ease-soft);
}

.file-row:hover {
  background: rgba(255, 255, 255, 0.035);
  border-color: rgba(255, 255, 255, 0.07);
}

.file-row.file-row--selected {
  border-color: rgba(122, 162, 255, 0.32);
  background: linear-gradient(100deg, rgba(79, 124, 255, 0.22), rgba(34, 211, 238, 0.07));
  box-shadow:
    inset 2px 0 0 var(--accent),
    0 6px 20px -14px rgba(79, 124, 255, 0.9);
}

.checkbox {
  appearance: none;
  -webkit-appearance: none;
  width: 14px;
  height: 14px;
  margin: 0;
  flex-shrink: 0;
  border: 1px solid rgba(255, 255, 255, 0.18);
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.04);
  cursor: pointer;
  transition:
    border-color var(--dur-1) var(--ease-soft),
    background var(--dur-1) var(--ease-soft),
    box-shadow var(--dur-2) var(--ease-soft);
}

.file-row:hover .checkbox {
  border-color: rgba(122, 162, 255, 0.5);
}

.checkbox:checked {
  border-color: transparent;
  background: var(--gradient-accent);
  box-shadow:
    0 0 12px -3px rgba(79, 124, 255, 0.9),
    inset 0 1px 0 rgba(255, 255, 255, 0.35);
}

/* tick, drawn with ::before so the [data-glow] sheen keeps ::after */
.file-row:has(.checkbox:checked)::before {
  content: '';
  position: absolute;
  top: 50%;
  left: 15px;
  z-index: 2;
  width: 4px;
  height: 7.5px;
  margin-top: -4.5px;
  border: solid var(--accent-ink);
  border-width: 0 1.5px 1.5px 0;
  transform: rotate(45deg);
  pointer-events: none;
}

.file-row__icon {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  flex-shrink: 0;
  border: 1px solid rgba(122, 162, 255, 0.18);
  border-radius: 8px;
  background: linear-gradient(150deg, rgba(79, 124, 255, 0.18), rgba(34, 211, 238, 0.05));
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.1);
  color: var(--accent-hover);
}

.file-row__main {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}

.file-row__name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12.5px;
  color: var(--text);
}

.file-row__meta {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: var(--font-mono);
  font-size: 9.5px;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--text-faint);
}

.picker-count {
  margin-right: auto;
  font-family: var(--font-mono);
  font-size: 10px;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--text-faint);
  font-variant-numeric: tabular-nums;
}
</style>
