<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import EmptyState from '@/components/EmptyState.vue'
import FilePreviewModal from '@/components/FilePreviewModal.vue'
import KnowledgeProgressDock from '@/components/KnowledgeProgressDock.vue'
import LoadingState from '@/components/LoadingState.vue'
import MarkdownText from '@/components/MarkdownText.vue'
import Modal from '@/components/Modal.vue'
import PageHeader from '@/components/PageHeader.vue'
import { deleteFile, getFile, getFileContent, listFiles, uploadFile } from '@/api/endpoints'
import type { FileContent, FileDetail, FileItem } from '@/api/types'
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
import {
  docTypeLabel,
  fileTypeLabel,
  formatBytes,
  formatDateTime,
} from '@/utils/format'

const app = useAppStore()
const knowledge = useKnowledgeStore()

const files = ref<FileItem[]>([])
const loading = ref(true)
const loadError = ref<string | null>(null)
const search = ref('')
const searching = ref(false)
const typeFilter = ref('')
const sortBy = ref<'updated' | 'name' | 'size'>('updated')

const fileInput = ref<HTMLInputElement | null>(null)
const uploading = ref(false)
const uploadName = ref<string | null>(null)

const previewOpen = ref(false)
const previewItem = ref<FileItem | null>(null)
const previewDetail = ref<FileDetail | null>(null)
const previewContent = ref<FileContent | null>(null)
const previewLoading = ref(false)
const previewError = ref<string | null>(null)
const fullPreviewId = ref<string | null>(null)
let previewToken = 0

const deleteTarget = ref<FileItem | null>(null)
const deleteBusy = ref(false)
const conflictOpen = ref(false)
const conflictFile = ref<string | null>(null)
const conflictRefs = ref<ReferenceInfo[]>([])

let searchTimer: number | undefined

const visibleFiles = computed(() => {
  const items = [...files.value]
  if (sortBy.value === 'name') {
    items.sort((a, b) => a.filename.localeCompare(b.filename, 'zh-CN'))
  } else if (sortBy.value === 'size') {
    items.sort((a, b) => b.size - a.size)
  } else {
    items.sort((a, b) => (b.updated_at ?? b.created_at).localeCompare(a.updated_at ?? a.created_at))
  }
  return items
})

const hasFilters = computed(() => Boolean(search.value.trim() || typeFilter.value))

const filteredCountLabel = computed(() => {
  if (search.value.trim() || typeFilter.value) return `${visibleFiles.value.length} 个匹配文件`
  return `${visibleFiles.value.length} 个文件`
})

async function load(): Promise<void> {
  loading.value = files.value.length === 0
  searching.value = true
  loadError.value = null
  try {
    files.value = await listFiles({
      search: search.value.trim() || undefined,
      file_type: typeFilter.value || undefined,
      limit: 100,
    })
  } catch (error) {
    loadError.value = errorMessage(error)
    files.value = []
  } finally {
    loading.value = false
    searching.value = false
  }
}

function pickFile(): void {
  fileInput.value?.click()
}

async function onFileSelected(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return

  const extension = fileExtension(file.name)
  if (!isSupportedFile(file.name)) {
    app.notify(
      'error',
      `不支持的文件类型：.${extension || '未知'}`,
      '支持 PDF / Markdown / TXT / JSON / YAML / CSV / HTML / CSS',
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
      app.notifyError(
        error,
        '后端拒绝了该文件类型（支持 PDF / Markdown / TXT / JSON / YAML / CSV / HTML / CSS）',
      )
    } else {
      app.notifyError(error)
    }
  } finally {
    uploading.value = false
    uploadName.value = null
  }
}

async function openPreview(file: FileItem): Promise<void> {
  previewOpen.value = true
  previewItem.value = file
  previewDetail.value = null
  previewContent.value = null
  previewError.value = null
  previewLoading.value = true
  const token = ++previewToken
  const [detailResult, contentResult] = await Promise.allSettled([
    getFile(file.id),
    getFileContent(file.id),
  ])
  if (token !== previewToken) return
  if (detailResult.status === 'fulfilled') {
    previewDetail.value = detailResult.value
  }
  if (contentResult.status === 'fulfilled') {
    previewContent.value = contentResult.value
  } else {
    previewError.value = errorMessage(contentResult.reason)
  }
  previewLoading.value = false
}

async function retryPreview(): Promise<void> {
  if (previewItem.value) await openPreview(previewItem.value)
}

function closePreview(): void {
  previewOpen.value = false
  previewToken += 1
}

async function confirmDelete(): Promise<void> {
  const target = deleteTarget.value
  if (!target) return
  deleteBusy.value = true
  try {
    await deleteFile(target.id)
    app.notify('success', `文件「${target.filename}」已删除`)
    deleteTarget.value = null
    if (previewOpen.value && previewItem.value?.id === target.id) closePreview()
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
  if (kind === 'project') return 'Project'
  if (kind === 'task') return 'Task'
  return kind
}

watch(search, () => {
  if (searchTimer !== undefined) window.clearTimeout(searchTimer)
  searchTimer = window.setTimeout(() => void load(), 320)
})
watch(typeFilter, () => {
  void load()
})
// 索引任务全部结束时刷新列表，让新生成的标签/关键词立即出现。
watch(
  () => knowledge.hasActive,
  (active, previous) => {
    if (previous && !active) void load()
  },
)

onMounted(() => {
  void load()
  knowledge.startPolling()
})

onBeforeUnmount(() => {
  if (searchTimer !== undefined) window.clearTimeout(searchTimer)
  knowledge.stop()
})
</script>

<template>
  <div class="library-page">
    <PageHeader
      title="Library"
      description="统一文件资料库。Project 与 Task 通过引用使用文件，上传到 Library 不会自动让所有任务读取该文件。"
    >
      <template #actions>
        <button type="button" class="btn btn--ghost btn--icon" title="刷新" @click="load">
          <AppIcon name="refresh" :size="16" />
        </button>
        <button type="button" class="btn btn--primary" :disabled="uploading" @click="pickFile">
          <span v-if="uploading" class="spinner spinner--sm" aria-hidden="true" />
          <AppIcon v-else name="upload" :size="16" />
          {{ uploading ? '上传中…' : '上传文件' }}
        </button>
        <input
          ref="fileInput"
          type="file"
          class="visually-hidden"
          :accept="SUPPORTED_FILE_ACCEPT"
          @change="onFileSelected"
        />
      </template>
    </PageHeader>

    <div class="toolbar">
      <div class="search-box">
        <AppIcon name="search" :size="15" />
        <input
          v-model="search"
          type="search"
          class="search-box__input"
          placeholder="搜索文件名…"
          aria-label="搜索文件"
        />
        <span v-if="searching" class="spinner spinner--sm" aria-hidden="true" />
      </div>
      <select v-model="typeFilter" class="select toolbar__select" aria-label="按类型筛选">
        <option value="">全部类型</option>
        <option value="pdf">PDF</option>
        <option value="md">Markdown</option>
        <option value="txt">TXT</option>
        <option value="json">JSON</option>
        <option value="yaml">YAML</option>
        <option value="csv">CSV</option>
        <option value="html">HTML</option>
        <option value="css">CSS</option>
      </select>
      <select v-model="sortBy" class="select toolbar__select" aria-label="排序方式">
        <option value="updated">最近更新</option>
        <option value="name">文件名</option>
        <option value="size">文件大小</option>
      </select>
      <span class="toolbar__count">{{ filteredCountLabel }}</span>
    </div>

    <p class="upload-note">
      支持 PDF / Markdown / TXT / JSON / YAML / CSV / HTML / CSS；其他格式会被明确拒绝，不会静默忽略。
      <span v-if="uploading && uploadName" class="upload-note__active">正在上传：{{ uploadName }}</span>
    </p>

    <LoadingState v-if="loading" label="正在加载文件…" />

    <div v-else-if="loadError" class="panel panel--error">
      <AppIcon name="alert" :size="16" />
      <div>
        <p class="panel--error__title">文件列表加载失败</p>
        <p class="panel--error__desc">{{ loadError }}</p>
      </div>
      <button type="button" class="btn btn--ghost btn--sm" @click="load">重试</button>
    </div>

    <EmptyState
      v-else-if="visibleFiles.length === 0 && !hasFilters"
      icon="library"
      title="Library 还没有文件"
      description="上传文档、结构化数据或设计文本，之后可在 Project 和 Task 中引用它们。"
    >
      <button type="button" class="btn btn--primary" :disabled="uploading" @click="pickFile">
        <AppIcon name="upload" :size="16" />
        上传第一个文件
      </button>
    </EmptyState>

    <EmptyState
      v-else-if="visibleFiles.length === 0"
      icon="search"
      title="没有匹配的文件"
      description="尝试其他关键词或类型筛选，或清空条件查看全部文件。"
    >
      <button type="button" class="btn btn--ghost" @click="search = ''; typeFilter = ''">
        清空筛选
      </button>
    </EmptyState>

    <div v-else class="table-wrap">
      <table class="table">
        <thead>
          <tr>
            <th>文件</th>
            <th>类型</th>
            <th>大小</th>
            <th>上传时间</th>
            <th class="table__actions">操作</th>
          </tr>
        </thead>
        <tbody v-stagger>
          <tr v-for="file in visibleFiles" :key="file.id">
            <td>
              <button type="button" class="cell-file" @click="openPreview(file)">
                <span class="cell-file__icon"><AppIcon name="file" :size="14" /></span>
                <span class="cell-file__name" :title="file.filename">{{ file.filename }}</span>
              </button>
              <div
                v-if="file.doc_type || (file.keywords && file.keywords.length > 0)"
                class="cell-tags"
              >
                <span v-if="file.doc_type" class="chip chip--muted">
                  {{ docTypeLabel(file.doc_type) }}
                </span>
                <span
                  v-for="keyword in file.keywords ?? []"
                  :key="keyword"
                  class="chip chip--muted"
                >
                  {{ keyword }}
                </span>
              </div>
            </td>
            <td><span class="chip">{{ fileTypeLabel(file.file_type) }}</span></td>
            <td class="cell-muted">{{ formatBytes(file.size) }}</td>
            <td class="cell-muted">{{ formatDateTime(file.created_at) }}</td>
            <td class="table__actions">
              <button type="button" class="btn btn--ghost btn--sm" @click="deleteTarget = file">删除</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <Modal
      :open="previewOpen"
      :title="previewItem?.filename ?? '文件预览'"
      width="880px"
      @close="closePreview"
    >
      <div v-if="previewItem" class="preview">
        <div class="preview-meta">
          <span class="chip">{{ fileTypeLabel(previewItem.file_type) }}</span>
          <span class="preview-meta__item">{{ formatBytes(previewItem.size) }}</span>
          <span class="preview-meta__item">上传于 {{ formatDateTime(previewItem.created_at) }}</span>
          <span class="preview-meta__item preview-meta__mono">{{ previewItem.mime_type }}</span>
          <button
            v-if="previewItem.file_type === 'pdf'"
            type="button"
            class="btn btn--ghost btn--sm"
            @click="fullPreviewId = previewItem.id"
          >
            页面准备 / RAG 索引
          </button>
        </div>

        <div v-if="previewDetail && previewDetail.references.length > 0" class="preview-refs">
          <span class="preview-refs__label">被引用：</span>
          <span v-for="ref in previewDetail.references" :key="`${ref.kind}-${ref.id}`" class="chip chip--muted">
            {{ referenceKindLabel(ref.kind) }} · {{ ref.name }}
          </span>
        </div>

        <div v-if="previewLoading" class="preview-loading">
          <LoadingState label="正在读取文件内容…" compact />
        </div>

        <div v-else-if="previewError" class="preview-error">
          <AppIcon name="alert" :size="16" />
          <div>
            <p class="preview-error__title">内容读取失败</p>
            <p class="preview-error__desc">{{ previewError }}</p>
          </div>
          <button type="button" class="btn btn--ghost btn--sm" @click="retryPreview">重试</button>
        </div>

        <template v-else-if="previewContent">
          <div v-if="previewContent.truncated" class="notice notice--warning">
            <AppIcon name="info" :size="15" />
            <span>文件内容超过展示上限，仅显示前 20,000 个字符。</span>
          </div>
          <div class="preview-content">
            <MarkdownText v-if="previewContent.text.trim()" :text="previewContent.text" />
            <p v-else class="preview-empty">该文件没有可提取的文本内容。</p>
          </div>
        </template>

        <EmptyState
          v-else
          icon="file"
          title="暂无可展示的内容"
          description="该文件暂时无法生成文本预览。"
          compact
        />
      </div>
    </Modal>

    <FilePreviewModal
      :file-id="fullPreviewId"
      @close="fullPreviewId = null"
    />

    <ConfirmDialog
      :open="deleteTarget !== null"
      title="删除文件"
      :message="`确定删除「${deleteTarget?.filename ?? ''}」吗？\n\n删除会影响所有引用该文件的 Project 与 Task；若文件仍被引用，删除会被后端拒绝。`"
      confirm-label="删除"
      danger
      :busy="deleteBusy"
      @close="deleteTarget = null"
      @confirm="confirmDelete"
    />

    <Modal
      :open="conflictOpen"
      title="无法删除文件"
      width="560px"
      @close="conflictOpen = false"
    >
      <p class="conflict-message">
        「{{ conflictFile }}」仍被以下 Project / Task 引用，请先解除关联后再删除。
      </p>
      <ul v-if="conflictRefs.length > 0" class="conflict-list">
        <li v-for="ref in conflictRefs" :key="`${ref.kind}-${ref.id}`">
          <span class="chip">{{ referenceKindLabel(ref.kind) }}</span>
          <span class="conflict-list__name">{{ ref.name }}</span>
        </li>
      </ul>
      <p v-else class="conflict-message">
        后端拒绝了删除操作（409 Conflict），但未返回引用清单。
      </p>
      <template #footer>
        <button type="button" class="btn btn--ghost" @click="conflictOpen = false">知道了</button>
      </template>
    </Modal>

    <KnowledgeProgressDock :files="files" />
  </div>
</template>
<style scoped>
/* LibraryView · Aurora Glass
   A precise instrument: mono micro-headers, hairline rules, glass ledger. */

.library-page {
  display: flex;
  flex-direction: column;
}

/* -------------------------------- toolbar -------------------------------- */

.toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 10px;
}

.search-box {
  display: flex;
  align-items: center;
  gap: 9px;
  width: min(360px, 100%);
  padding: 0 12px;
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
    0 0 22px -8px rgba(34, 211, 238, 0.5);
}

.search-box__input {
  flex: 1;
  min-width: 0;
  height: 38px;
  border: none;
  background: transparent;
  color: var(--text);
  font-size: 13px;
  outline: none;
}

.search-box__input::placeholder {
  color: var(--text-faint);
}

.toolbar__select {
  width: auto;
  min-width: 118px;
  height: 40px;
  font-size: 12.5px;
}

.toolbar__count {
  margin-left: auto;
  font-family: var(--font-mono);
  font-size: 10px;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--text-faint);
  font-variant-numeric: tabular-nums;
}

/* upload notice strip */

.upload-note {
  display: flex;
  align-items: baseline;
  gap: 10px;
  flex-wrap: wrap;
  margin: 0 0 12px;
  padding: 9px 13px;
  border: 1px solid rgba(255, 255, 255, 0.06);
  border-left: 2px solid rgba(122, 162, 255, 0.42);
  border-radius: var(--radius-xs);
  background: rgba(255, 255, 255, 0.022);
  color: var(--text-muted);
  font-size: 11.5px;
  line-height: 1.65;
}

.upload-note__active {
  margin-left: auto;
  font-family: var(--font-mono);
  font-size: 9.5px;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--aqua);
  white-space: nowrap;
}

/* --------------------------------- table --------------------------------- */

.table-wrap {
  border: 1px solid rgba(255, 255, 255, 0.075);
  border-radius: var(--radius-lg);
  background: var(--glass-solid);
  box-shadow: var(--glass-depth);
  overflow: hidden;
}

.table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12.5px;
}

.table th {
  padding: 10px 14px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
  background: rgba(255, 255, 255, 0.018);
  text-align: left;
  font-family: var(--font-mono);
  font-weight: 500;
  font-size: 9.5px;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: var(--text-faint);
  white-space: nowrap;
}

.table th:first-child,
.table td:first-child {
  padding-left: 18px;
}

.table th:last-child,
.table td:last-child {
  padding-right: 18px;
}

.table td {
  padding: 10px 14px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.055);
  color: var(--text-secondary);
  vertical-align: middle;
  transition: background var(--dur-2) var(--ease-soft);
}

.table tbody tr:last-child td {
  border-bottom: none;
}

.table tbody tr:hover td {
  background: rgba(255, 255, 255, 0.035);
}

.table tbody tr:hover td:first-child {
  box-shadow: inset 2px 0 0 rgba(122, 162, 255, 0.55);
}

.table__actions {
  text-align: right;
  white-space: nowrap;
}

/* file cell */

.cell-file {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  max-width: 100%;
  padding: 0;
  border: none;
  background: transparent;
  font: inherit;
  color: inherit;
  text-align: left;
  cursor: pointer;
}

.cell-file__icon {
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  flex-shrink: 0;
  border: 1px solid rgba(122, 162, 255, 0.16);
  border-radius: 8px;
  background: linear-gradient(150deg, rgba(79, 124, 255, 0.16), rgba(34, 211, 238, 0.04));
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.09);
  color: var(--accent-hover);
}

.cell-file__name {
  max-width: 420px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
  color: var(--text);
  transition: color var(--dur-1) var(--ease-soft);
}

.cell-file:hover .cell-file__name {
  color: var(--aqua);
}

.cell-muted {
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.03em;
  color: var(--text-faint);
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

/* type badge / chips inside the ledger */

.chip {
  display: inline-flex;
  align-items: center;
  height: 19px;
  padding: 0 8px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.055);
  color: var(--text-secondary);
  font-family: var(--font-mono);
  font-size: 9px;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  line-height: 1;
  white-space: nowrap;
}

/* destructive action: quiet until the row is engaged */

.table__actions .btn {
  height: 26px;
  padding: 0 10px;
  border-color: transparent;
  background: transparent;
  color: var(--text-muted);
  font-family: var(--font-mono);
  font-size: 9.5px;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  box-shadow: none;
}

.table tbody tr:hover .table__actions .btn {
  border-color: rgba(255, 255, 255, 0.1);
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-secondary);
}

.table__actions .btn:hover,
.table tbody tr:hover .table__actions .btn:hover {
  border-color: rgba(251, 113, 133, 0.34);
  background: var(--danger-soft);
  color: var(--danger);
}

/* ---------------------------- preview modal ------------------------------ */

.preview {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.preview-meta {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.preview-meta__item {
  font-family: var(--font-mono);
  font-size: 10px;
  letter-spacing: 0.04em;
  color: var(--text-faint);
}

.preview-meta__mono {
  padding: 2px 7px;
  border: 1px solid rgba(255, 255, 255, 0.07);
  border-radius: var(--radius-xs);
  background: rgba(255, 255, 255, 0.025);
  font-family: var(--font-mono);
  font-size: 9.5px;
  color: var(--text-muted);
}

.preview-refs {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  font-size: 11.5px;
  color: var(--text-faint);
}

.preview-refs__label {
  font-family: var(--font-mono);
  font-size: 9px;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: var(--text-faint);
}

.preview-loading {
  padding: 20px 0;
}

.preview-error {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px 14px;
  border: 1px solid rgba(251, 113, 133, 0.34);
  border-radius: var(--radius);
  background: var(--danger-soft);
  color: var(--danger);
  font-size: 12.5px;
}

.preview-error p {
  margin: 0;
}

.preview-error__title {
  font-weight: 620;
}

.preview-error__desc {
  margin-top: 3px !important;
  color: var(--text-secondary);
  overflow-wrap: anywhere;
}

.preview-error .btn {
  margin-left: auto;
  flex-shrink: 0;
}

.preview-content {
  max-height: 56vh;
  overflow-y: auto;
  padding: 2px 4px 2px 2px;
}

.preview-empty {
  margin: 0;
  padding: 24px 0;
  text-align: center;
  color: var(--text-faint);
  font-size: 12px;
}

/* warning notice inside the preview */

.notice {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  padding: 9px 12px;
  border: 1px solid rgba(251, 191, 36, 0.3);
  border-radius: var(--radius-sm);
  background: var(--warning-soft);
  color: var(--text-secondary);
  font-size: 11.5px;
  line-height: 1.65;
}

.notice--warning {
  border-color: rgba(251, 191, 36, 0.3);
}

.notice :deep(svg) {
  flex-shrink: 0;
  margin-top: 1px;
  color: var(--warning);
}

/* --------------------------- conflict dialog ----------------------------- */

.conflict-message {
  margin: 0;
  color: var(--text-secondary);
  font-size: 13px;
  line-height: 1.7;
}

.conflict-list {
  list-style: none;
  margin: 12px 0 0;
  padding: 5px;
  border: 1px solid rgba(255, 255, 255, 0.07);
  border-radius: var(--radius);
  background: rgba(255, 255, 255, 0.022);
  max-height: 240px;
  overflow-y: auto;
}

.conflict-list li {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 9px;
  border-radius: var(--radius-xs);
  font-size: 12.5px;
  transition: background var(--dur-1) var(--ease-soft);
}

.conflict-list li:hover {
  background: rgba(255, 255, 255, 0.035);
}

.conflict-list__name {
  color: var(--text-secondary);
}

.visually-hidden {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
  border: 0;
}

@media (max-width: 780px) {
  .toolbar__count {
    margin-left: 0;
  }
}

.cell-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 4px;
}

.cell-tags .chip {
  font-size: 10.5px;
}
</style>
