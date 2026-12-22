<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AppIcon from '@/components/AppIcon.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import FilePreviewModal from '@/components/FilePreviewModal.vue'
import LoadingState from '@/components/LoadingState.vue'
import Modal from '@/components/Modal.vue'
import UrlImportModal from '@/components/UrlImportModal.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiEmpty from '@/components/ui/UiEmpty.vue'
import UiTable, { type UiTableColumn } from '@/components/ui/UiTable.vue'
import { deleteFile, listFiles, searchLibrary, updateTaskFile, uploadFile, createTask } from '@/api/endpoints'
import type { FileItem, LibrarySearchItem, LibrarySearchResult } from '@/api/types'
import { useAppStore } from '@/stores/app'
import { useKnowledgeStore } from '@/stores/knowledge'
import {
  errorMessage,
  extractReferences,
  isConflict,
  isUnsupportedFileType,
  type ReferenceInfo,
} from '@/utils/errors'
import {
  SUPPORTED_FILE_ACCEPT,
  fileExtension,
  isSupportedFile,
} from '@/utils/fileTypes'
import { fileTypeLabel, formatBytes, formatRelative } from '@/utils/format'
import { sortRows, type SortDirection } from '@/utils/ui'

const route = useRoute()
const router = useRouter()
const app = useAppStore()
const knowledge = useKnowledgeStore()

const files = ref<FileItem[]>([])
const loading = ref(true)
const loadError = ref<string | null>(null)
const search = ref(typeof route.query.q === 'string' ? route.query.q : '')
const searchMode = ref<'filename' | 'content'>(
  route.query.mode === 'content' ? 'content' : 'filename',
)
const contentResults = ref<LibrarySearchResult | null>(null)
const contentSearching = ref(false)
const contentError = ref<string | null>(null)
const creatingTaskFromHits = ref(false)
const previewInitialPage = ref<number | null>(null)
const previewInitialChunkId = ref<string | null>(null)
const typeFilter = ref('')
const viewMode = ref<'table' | 'grid'>('table')
const dragOver = ref(false)
const sortKey = ref<string>('updated_at')
const sortDir = ref<SortDirection>('desc')

const fileInput = ref<HTMLInputElement | null>(null)
const uploading = ref(false)
const uploadName = ref<string | null>(null)

const previewFileId = ref<string | null>(null)
const previewTab = ref<'content' | 'chunks'>('content')
const urlImportOpen = ref(false)

const deleteTarget = ref<FileItem | null>(null)
const deleteBusy = ref(false)
const conflictOpen = ref(false)
const conflictFile = ref<string | null>(null)
const conflictRefs = ref<ReferenceInfo[]>([])

let searchTimer: number | undefined

const columns: UiTableColumn[] = [
  { key: 'filename', label: '文件名', sortable: true },
  { key: 'file_type', label: '格式', width: '92px', sortable: true },
  { key: 'size', label: '大小', width: '96px', align: 'right', sortable: true, mono: true },
  { key: 'updated_at', label: '更新时间', width: '120px', align: 'right', sortable: true, mono: true },
  { key: 'actions', label: '', width: '132px', align: 'right' },
]

const visibleFiles = computed(() =>
  sortRows(files.value, sortKey.value, sortDir.value, (row, key) => {
    if (key === 'updated_at') return row.updated_at ?? row.created_at
    return (row as unknown as Record<string, unknown>)[key]
  }),
)

function onSort(payload: { key: string; dir: SortDirection }): void {
  sortKey.value = payload.key
  sortDir.value = payload.dir
}

async function load(): Promise<void> {
  loading.value = files.value.length === 0
  loadError.value = null
  try {
    files.value = await listFiles({
      search: search.value.trim() || undefined,
      file_type: typeFilter.value || undefined,
      limit: 200,
    })
  } catch (error) {
    loadError.value = errorMessage(error)
    files.value = []
  } finally {
    loading.value = false
  }
}

async function uploadSingleFile(file: File): Promise<void> {
  const extension = fileExtension(file.name)
  if (!isSupportedFile(file.name)) {
    app.notify(
      'error',
      `不支持的文件类型：.${extension || '未知'}`,
      '支持 PDF / Word / Excel / Markdown / TXT / JSON / YAML / CSV / HTML / CSS',
    )
    return
  }

  uploading.value = true
  uploadName.value = file.name
  try {
    const uploaded = await uploadFile(file)
    app.notify('success', `文件「${uploaded.filename}」已上传`)
    if (search.value.trim()) search.value = ''
    await load()
  } catch (error) {
    if (isUnsupportedFileType(error)) {
      app.notifyError(error, '后端拒绝了该文件类型')
    } else {
      app.notifyError(error)
    }
  } finally {
    uploading.value = false
    uploadName.value = null
  }
}

async function onFileSelected(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  await uploadSingleFile(file)
}

async function onDropFiles(event: DragEvent): Promise<void> {
  dragOver.value = false
  const dropped = Array.from(event.dataTransfer?.files ?? [])
  for (const file of dropped) {
    await uploadSingleFile(file)
  }
}

function fileTone(type: string): 'danger' | 'accent' | 'success' | 'violet' | 'teal' | 'neutral' {
  if (type === 'pdf') return 'danger'
  if (type === 'docx' || type === 'doc') return 'accent'
  if (type === 'xlsx' || type === 'xls' || type === 'csv') return 'success'
  if (type === 'md' || type === 'markdown') return 'violet'
  if (type === 'json' || type === 'yaml' || type === 'html') return 'teal'
  return 'neutral'
}

function openPreview(file: FileItem, tab: 'content' | 'chunks' = 'content'): void {
  previewInitialPage.value = null
  previewInitialChunkId.value = null
  previewTab.value = tab
  previewFileId.value = file.id
}

function openSearchHit(hit: LibrarySearchItem): void {
  previewInitialPage.value = hit.page_start
  previewInitialChunkId.value = hit.chunk_id
  previewTab.value = 'content'
  previewFileId.value = hit.file_id
}

async function runContentSearch(): Promise<void> {
  const q = search.value.trim()
  if (!q) {
    contentResults.value = null
    contentError.value = null
    return
  }
  contentSearching.value = true
  contentError.value = null
  try {
    contentResults.value = await searchLibrary({ query: q, limit: 16 })
  } catch (error) {
    contentError.value = errorMessage(error)
    contentResults.value = null
  } finally {
    contentSearching.value = false
  }
}

async function createTaskWithHits(): Promise<void> {
  const hits = contentResults.value?.items ?? []
  if (!hits.length || creatingTaskFromHits.value) return
  creatingTaskFromHits.value = true
  try {
    const q = search.value.trim()
    const task = await createTask({ title: `资料检索：${q.slice(0, 40)}` })
    const uniqueFileIds = Array.from(new Set(hits.map((item) => item.file_id))).slice(0, 10)
    await Promise.all(
      uniqueFileIds.map((fileId) =>
        updateTaskFile(task.id, { file_id: fileId, action: 'include' }),
      ),
    )
    app.notify('success', `已创建任务并挂载 ${uniqueFileIds.length} 份命中资料`)
    void router.push(`/tasks/${task.id}`)
  } catch (error) {
    app.notifyError(error)
  } finally {
    creatingTaskFromHits.value = false
  }
}

async function onUrlImported(file: FileItem): Promise<void> {
  app.notify('success', `已导入网页资料：「${file.filename}」`)
  if (search.value.trim()) search.value = ''
  if (typeFilter.value && typeFilter.value !== 'md') typeFilter.value = ''
  await load()
  openPreview(file, 'content')
}

async function confirmDelete(): Promise<void> {
  const target = deleteTarget.value
  if (!target) return
  deleteBusy.value = true
  try {
    await deleteFile(target.id)
    app.notify('success', `文件「${target.filename}」已删除`)
    deleteTarget.value = null
    if (previewFileId.value === target.id) previewFileId.value = null
    await load()
  } catch (error) {
    deleteTarget.value = null
    if (isConflict(error)) {
      conflictFile.value = target.filename
      conflictRefs.value = extractReferences(error)
      conflictOpen.value = true
    } else {
      app.notifyError(error)
    }
  } finally {
    deleteBusy.value = false
  }
}

function referenceKindLabel(kind: string): string {
  if (kind === 'project') return '项目'
  if (kind === 'task') return '任务'
  return kind
}

watch(search, () => {
  if (searchTimer !== undefined) window.clearTimeout(searchTimer)
  searchTimer = window.setTimeout(() => {
    if (searchMode.value === 'content') {
      void runContentSearch()
    } else {
      void load()
    }
  }, 280)
})

watch(searchMode, (mode) => {
  if (mode === 'content') {
    void runContentSearch()
  } else {
    void load()
  }
})

watch(
  () => [route.query.mode, route.query.q],
  ([mode, q]) => {
    if (typeof q === 'string') search.value = q
    if (mode === 'content') searchMode.value = 'content'
  },
)

watch(typeFilter, () => void load())

watch(
  () => knowledge.hasActive,
  (active, previous) => {
    if (previous && !active) void load()
  },
)

onMounted(() => {
  void load()
  if (searchMode.value === 'content' && search.value.trim()) {
    void runContentSearch()
  }
  knowledge.startPolling()
})

onBeforeUnmount(() => {
  if (searchTimer !== undefined) window.clearTimeout(searchTimer)
})
</script>

<template>
  <section
    class="index-page"
    :class="{ 'index-page--drag': dragOver }"
    @dragover.prevent="dragOver = true"
    @dragleave.self="dragOver = false"
    @drop.prevent="onDropFiles"
  >
    <Transition name="pop">
      <div v-if="dragOver" class="drop-overlay" aria-hidden="true">
        <div class="drop-overlay__card">
          <AppIcon name="upload" :size="24" />
          <strong>松手即可上传到全局资料库</strong>
          <span>支持 PDF · Word · Excel · Markdown · TXT · JSON · CSV</span>
        </div>
      </div>
    </Transition>

    <header class="index-head">
      <div>
        <h1 class="index-head__title font-display">资料库</h1>
        <p class="index-head__desc">全工作空间共享的原始资料，重复文件自动去重，支持拖放上传、自动解析与切片治理。</p>
      </div>
      <div class="index-head__actions">
        <UiButton variant="ghost" size="sm" icon-only title="刷新" @click="load">
          <AppIcon name="refresh" :size="15" />
        </UiButton>
        <UiButton variant="secondary" size="sm" @click="urlImportOpen = true">
          <AppIcon name="globe" :size="14" />
          导入网页
        </UiButton>
        <UiButton variant="primary" size="sm" :loading="uploading" @click="fileInput?.click()">
          <AppIcon v-if="!uploading" name="upload" :size="14" />
          {{ uploading ? `上传中 ${uploadName ?? ''}` : '上传资料' }}
        </UiButton>
        <input
          ref="fileInput"
          type="file"
          class="hidden-input"
          :accept="SUPPORTED_FILE_ACCEPT"
          @change="onFileSelected"
        />
      </div>
    </header>

    <div class="index-bar">
      <div class="index-seg" role="group" aria-label="搜索模式">
        <button
          type="button"
          class="index-seg__btn"
          :class="{ 'index-seg__btn--active': searchMode === 'filename' }"
          @click="searchMode = 'filename'"
        >
          文件名
        </button>
        <button
          type="button"
          class="index-seg__btn"
          :class="{ 'index-seg__btn--active': searchMode === 'content' }"
          @click="searchMode = 'content'"
        >
          搜全文内容
        </button>
      </div>

      <div class="index-search">
        <AppIcon name="search" :size="14" class="index-search__icon" />
        <input
          v-model="search"
          type="search"
          class="index-search__input"
          :placeholder="searchMode === 'content' ? '跨全部已索引资料搜索原文…' : '搜索文件名…'"
          aria-label="搜索资料库"
          @keydown.enter="searchMode === 'content' ? runContentSearch() : load()"
        />
      </div>

      <select v-model="typeFilter" class="select select--compact" aria-label="按格式筛选">
        <option value="">全部格式</option>
        <option value="pdf">PDF</option>
        <option value="docx">Word</option>
        <option value="xlsx">Excel</option>
        <option value="md">Markdown</option>
        <option value="txt">TXT</option>
        <option value="json">JSON</option>
        <option value="csv">CSV</option>
      </select>

      <span class="index-bar__count num">{{ visibleFiles.length }} 个文件</span>

      <div class="index-seg" role="group" aria-label="切换视图">
        <button
          type="button"
          class="index-seg__btn"
          :class="{ 'index-seg__btn--active': viewMode === 'table' }"
          title="列表视图"
          @click="viewMode = 'table'"
        >
          <AppIcon name="list" :size="13" />
        </button>
        <button
          type="button"
          class="index-seg__btn"
          :class="{ 'index-seg__btn--active': viewMode === 'grid' }"
          title="画廊卡片视图"
          @click="viewMode = 'grid'"
        >
          <AppIcon name="grid" :size="13" />
        </button>
      </div>
    </div>

    <template v-if="searchMode === 'content'">
      <LoadingState v-if="contentSearching" label="正在跨资料库检索…" />
      <div v-else-if="contentError" class="panel panel--error">
        <AppIcon name="alert" :size="16" />
        <div>
          <p class="panel--error__title">全局检索失败</p>
          <p class="panel--error__desc">{{ contentError }}</p>
        </div>
        <UiButton variant="ghost" size="sm" @click="runContentSearch">重试</UiButton>
      </div>
      <div v-else-if="contentResults" style="display:flex;flex-direction:column;gap:12px;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;">
          <div style="display:flex;align-items:center;gap:8px;font-size:13px;color:var(--text-muted);">
            <span>命中 <strong class="num">{{ contentResults.total }}</strong> 个片段</span>
            <UiBadge :tone="contentResults.mode === 'hybrid' ? 'success' : 'accent'">
              {{ contentResults.mode === 'hybrid' ? '混合召回' : '词法降级' }}
            </UiBadge>
            <span v-if="contentResults.degraded_reason">{{ contentResults.degraded_reason }}</span>
          </div>
          <UiButton
            v-if="contentResults.items.length"
            variant="primary"
            size="sm"
            :loading="creatingTaskFromHits"
            @click="createTaskWithHits"
          >
            带命中文件新建任务
          </UiButton>
        </div>
        <UiEmpty
          v-if="contentResults.items.length === 0"
          icon="search"
          title="没有命中相关片段"
          description="请尝试换一个关键词，或确认资料已完成知识库索引。"
        />
        <div v-else class="vault-grid" style="grid-template-columns:1fr;">
          <article
            v-for="hit in contentResults.items"
            :key="hit.chunk_id"
            class="vault-card"
            @click="openSearchHit(hit)"
          >
            <div class="vault-card__top">
              <strong class="cell-file__name">{{ hit.filename }}</strong>
              <UiBadge tone="neutral" mono>
                p.{{ hit.page_start }}{{ hit.page_end > hit.page_start ? `-${hit.page_end}` : '' }}
              </UiBadge>
            </div>
            <p v-if="hit.heading_path" style="margin:0;font-size:12px;color:var(--text-muted);">
              {{ hit.heading_path }}
            </p>
            <p style="margin:4px 0 0;font-size:13px;line-height:1.6;white-space:pre-wrap;">
              {{ hit.snippet }}
            </p>
          </article>
        </div>
      </div>
      <UiEmpty
        v-else
        icon="search"
        title="免建任务，直接搜全部资料内容"
        description="输入关键词后按 Enter，即可跨文档定位原文页码与切片，并支持一键带命中文件开新任务。"
      />
    </template>

    <LoadingState v-else-if="loading" label="正在加载资料库…" />

    <div v-else-if="loadError" class="panel panel--error">
      <AppIcon name="alert" :size="16" />
      <div>
        <p class="panel--error__title">资料库加载失败</p>
        <p class="panel--error__desc">{{ loadError }}</p>
      </div>
      <UiButton variant="ghost" size="sm" @click="load">重试</UiButton>
    </div>

    <UiEmpty
      v-else-if="files.length === 0 && !search && !typeFilter"
      icon="library"
      title="资料库还是空的"
      description="上传 PDF、Word、Excel 或 Markdown 文档，即可在任意项目与任务中引用并建立知识库索引。"
    >
      <template #actions>
        <UiButton variant="secondary" size="sm" @click="urlImportOpen = true">
          <AppIcon name="globe" :size="14" />
          导入网页
        </UiButton>
        <UiButton variant="primary" size="sm" @click="fileInput?.click()">
          <AppIcon name="upload" :size="14" />
          上传第一份资料
        </UiButton>
      </template>
    </UiEmpty>

    <div v-else-if="viewMode === 'grid'" v-stagger class="vault-grid">
      <article
        v-for="row in visibleFiles"
        :key="row.id"
        class="vault-card"
        @click="openPreview(row, 'content')"
      >
        <div class="vault-card__top">
          <span class="vault-card__icon" :data-tone="fileTone(row.file_type)">
            <AppIcon name="file" :size="16" />
          </span>
          <UiBadge :tone="fileTone(row.file_type)" mono>{{ fileTypeLabel(row.file_type) }}</UiBadge>
        </div>
        <h3 class="cell-file__name vault-card__name" :title="row.filename">{{ row.filename }}</h3>
        <div class="vault-card__meta num">
          <span>{{ formatBytes(row.size) }}</span>
          <span>{{ formatRelative(row.updated_at ?? row.created_at) }}</span>
        </div>
        <div class="vault-card__actions" @click.stop>
          <UiButton variant="secondary" size="sm" @click="openPreview(row, 'chunks')">切片治理</UiButton>
          <UiButton variant="ghost" size="sm" @click="deleteTarget = row">删除</UiButton>
        </div>
      </article>
    </div>

    <UiTable
      v-else
      :columns="columns"
      :rows="visibleFiles"
      :sort-key="sortKey"
      :sort-dir="sortDir"
      clickable
      empty-text="没有匹配的文件"
      @sort="onSort"
      @row-click="openPreview($event, 'content')"
    >
      <template #cell-filename="{ row }">
        <div class="cell-file">
          <span class="cell-file__badge" :data-tone="fileTone(row.file_type)">
            <AppIcon name="file" :size="13" />
          </span>
          <span class="cell-file__name" :title="row.filename">{{ row.filename }}</span>
        </div>
      </template>

      <template #cell-file_type="{ row }">
        <UiBadge :tone="fileTone(row.file_type)" mono>{{ fileTypeLabel(row.file_type) }}</UiBadge>
      </template>

      <template #cell-size="{ row }">
        <span class="cell-muted">{{ formatBytes(row.size) }}</span>
      </template>

      <template #cell-updated_at="{ row }">
        <span class="cell-muted">{{ formatRelative(row.updated_at ?? row.created_at) }}</span>
      </template>

      <template #cell-actions="{ row }">
        <div class="row-actions" @click.stop>
          <UiButton variant="ghost" size="sm" @click="openPreview(row, 'chunks')">切片</UiButton>
          <UiButton variant="ghost" size="sm" @click="deleteTarget = row">删除</UiButton>
        </div>
      </template>
    </UiTable>

    <FilePreviewModal
      :file-id="previewFileId"
      :initial-tab="previewTab"
      :page="previewInitialPage ?? undefined"
      :chunk-id="previewInitialChunkId"
      @close="previewFileId = null"
    />

    <UrlImportModal :open="urlImportOpen" @close="urlImportOpen = false" @imported="onUrlImported" />

    <ConfirmDialog
      :open="Boolean(deleteTarget)"
      title="删除资料"
      :message="`确定删除「${deleteTarget?.filename ?? ''}」吗？删除后无法恢复。`"
      confirm-label="删除"
      danger
      :busy="deleteBusy"
      @close="deleteTarget = null"
      @confirm="confirmDelete"
    />

    <Modal :open="conflictOpen" title="无法删除：文件仍被引用" width="460px" @close="conflictOpen = false">
      <p class="conflict-desc">
        「{{ conflictFile }}」正在被以下对象引用，请先解除关联后再删除：
      </p>
      <ul class="conflict-list">
        <li v-for="(refItem, index) in conflictRefs" :key="index" class="conflict-item">
          <UiBadge>{{ referenceKindLabel(refItem.kind) }}</UiBadge>
          <span>{{ refItem.name }}</span>
        </li>
      </ul>
    </Modal>
  </section>
</template>

<style scoped>
.index-page {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: var(--space-5);
}

.drop-overlay {
  position: fixed;
  inset: 20px;
  z-index: var(--z-modal);
  display: grid;
  place-items: center;
  border: 2px dashed var(--accent);
  border-radius: var(--radius-xl);
  background: var(--bg-glass-strong);
  backdrop-filter: blur(10px);
  pointer-events: none;
}

.drop-overlay__card {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  color: var(--accent);
  text-align: center;
}

.drop-overlay__card strong {
  font-size: var(--text-lg);
  color: var(--text);
}

.drop-overlay__card span {
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.index-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--space-4);
  padding-bottom: var(--space-5);
  border-bottom: 1px solid var(--rule);
}

.index-head__title {
  margin: 0;
  font-size: 34px;
  line-height: 1.1;
}

.index-head__desc {
  margin: 6px 0 0;
  font-size: var(--text-sm);
  color: var(--text-muted);
}

.index-head__actions {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.hidden-input {
  display: none;
}

.index-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-3);
}

.index-search {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1 1 260px;
  max-width: 360px;
  height: 36px;
  padding: 0 12px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-sm);
  background: var(--bg-paper);
  box-shadow: var(--shadow-xs);
  transition: border-color var(--dur-1) var(--ease-soft), box-shadow var(--dur-2) var(--ease-out);
}

.index-search:focus-within {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px var(--accent-soft);
}

.index-search__icon {
  color: var(--text-muted);
  flex-shrink: 0;
}

.index-search__input {
  flex: 1;
  min-width: 0;
  border: 0;
  background: transparent;
  color: var(--text);
  font-size: var(--text-sm);
  outline: none;
}

.index-search__input::placeholder {
  color: var(--text-faint);
}

.index-bar__count {
  margin-left: auto;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.index-seg {
  display: inline-flex;
  padding: 2px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--bg-sunken);
}

.index-seg__btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 5px 10px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--text-muted);
  cursor: pointer;
}

.index-seg__btn--active {
  background: var(--bg-paper);
  color: var(--text);
  box-shadow: var(--shadow-xs);
}

.vault-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(268px, 1fr));
  gap: 14px;
}

.vault-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 18px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-lg);
  background: var(--bg-paper);
  box-shadow: var(--shadow-xs), var(--surface-edge);
  cursor: pointer;
  transition:
    border-color var(--dur-2) var(--ease-out),
    box-shadow var(--dur-2) var(--ease-out),
    transform var(--dur-2) var(--ease-spring);
}

.vault-card:hover {
  border-color: var(--tone-teal-border);
  box-shadow: var(--shadow-md);
  transform: translateY(-2px);
}

.vault-card__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.vault-card__icon,
.cell-file__badge {
  display: grid;
  place-items: center;
  border-radius: 8px;
  background: var(--bg-subtle);
  color: var(--text-muted);
  flex-shrink: 0;
}

.vault-card__icon {
  width: 34px;
  height: 34px;
}

.cell-file__badge {
  width: 26px;
  height: 26px;
  border-radius: 7px;
}

[data-tone='danger'] {
  background: var(--danger-soft);
  color: var(--danger);
}

[data-tone='accent'] {
  background: var(--accent-soft);
  color: var(--accent);
}

[data-tone='success'] {
  background: var(--success-soft);
  color: var(--success);
}

[data-tone='violet'] {
  background: var(--tone-violet-soft);
  color: var(--tone-violet);
}

[data-tone='teal'] {
  background: var(--tone-teal-soft);
  color: var(--tone-teal);
}

.vault-card__name {
  margin: 0;
  font-size: var(--text-base);
}

.vault-card__meta {
  display: flex;
  justify-content: space-between;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.vault-card__actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 10px;
  border-top: 1px solid var(--rule);
}

.cell-file {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.cell-file__name {
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cell-muted {
  color: var(--text-muted);
}

.row-actions {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.conflict-desc {
  margin: 0 0 12px;
  font-size: var(--text-sm);
  color: var(--text-secondary);
}

.conflict-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.conflict-item {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--text-sm);
  color: var(--text);
}
</style>
