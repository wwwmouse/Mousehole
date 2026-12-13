<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import MarkdownText from '@/components/MarkdownText.vue'
import Modal from '@/components/Modal.vue'
import FileChunksPanel from '@/components/file-preview/FileChunksPanel.vue'
import FileIndexCard from '@/components/file-preview/FileIndexCard.vue'
import {
  cancelFileIndex,
  createQaChunk,
  deleteFileChunk,
  fileRawUrl,
  getFile,
  getFileContent,
  getFileIndex,
  getFileOcr,
  listFileChunks,
  retryFileIndex,
  startFileIndex,
  startFileOcr,
  updateFileChunk,
} from '@/api/endpoints'
import type {
  FileChunk,
  FileContent,
  FileDetail,
  IndexJob,
  OcrJob,
} from '@/api/types'
import { useKnowledgeStore } from '@/stores/knowledge'
import { errorMessage } from '@/utils/errors'
import { fileTypeLabel, formatBytes, formatDateTime } from '@/utils/format'

const props = defineProps<{
  fileId: string | null
  page?: number
  initialTab?: 'content' | 'chunks'
}>()
const emit = defineEmits<{ close: [] }>()
const knowledge = useKnowledgeStore()

const detail = ref<FileDetail | null>(null)
const content = ref<FileContent | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)
const ocrJob = ref<OcrJob | null>(null)
const ocrBusy = ref(false)
const ocrError = ref<string | null>(null)
const indexJob = ref<IndexJob | null>(null)
const indexBusy = ref(false)
const indexError = ref<string | null>(null)
const pdfTab = ref<'preview' | 'text'>('preview')
const viewTab = ref<'content' | 'chunks'>('content')
const chunks = ref<FileChunk[]>([])
const chunkTotal = ref(0)
const chunkOffset = ref(0)
const chunkLimit = 50
const chunksLoading = ref(false)
const chunkError = ref<string | null>(null)
const chunkBusy = ref(false)
const qaBusy = ref(false)
const chunksPanelRef = ref<InstanceType<typeof FileChunksPanel> | null>(null)
let pollTimer: number | null = null
let indexPollTimer: number | null = null

const isOpen = computed(() => Boolean(props.fileId))
const isPdf = computed(() => detail.value?.file_type === 'pdf')
const rawUrl = computed(() =>
  props.fileId ? fileRawUrl(props.fileId, props.page) : '',
)
const isMarkdown = computed(() => {
  const type = detail.value?.file_type
  return type === 'md' || type === 'markdown'
})
const showOcrBar = computed(
  () =>
    isPdf.value &&
    (!ocrJob.value ||
      ocrJob.value.status !== 'completed' ||
      (ocrJob.value.failed_pages ?? 0) > 0),
)
const showPdfToggle = computed(
  () => isPdf.value && ocrJob.value?.status === 'completed',
)
const displayChunkTotal = computed(
  () => chunkTotal.value || indexJob.value?.total_chunks || 0,
)
const ocrDone = computed(() => ocrJob.value?.status === 'completed')

function stopPolling(): void {
  if (pollTimer !== null) {
    window.clearInterval(pollTimer)
    pollTimer = null
  }
}

function stopIndexPolling(): void {
  if (indexPollTimer !== null) {
    window.clearInterval(indexPollTimer)
    indexPollTimer = null
  }
}

async function loadIndex(fileId: string): Promise<void> {
  try {
    indexJob.value = await getFileIndex(fileId)
    if (
      indexJob.value?.status === 'pending' ||
      indexJob.value?.status === 'running'
    ) {
      startIndexPolling(fileId)
    }
  } catch (err) {
    indexError.value = errorMessage(err)
  }
}

function isIndexActive(job: IndexJob | null): boolean {
  return job?.status === 'pending' || job?.status === 'running'
}

async function refreshKnowledgeSideEffects(): Promise<void> {
  if (viewTab.value === 'chunks') {
    await loadChunks(chunkOffset.value)
  }
}

function startIndexPolling(fileId: string): void {
  stopIndexPolling()
  indexPollTimer = window.setInterval(async () => {
    try {
      const job = await getFileIndex(fileId)
      indexJob.value = job
      if (!isIndexActive(job)) {
        stopIndexPolling()
        if (job) await refreshKnowledgeSideEffects()
      }
    } catch {
      stopIndexPolling()
    }
  }, 1000)
}

async function loadChunks(offset = 0): Promise<void> {
  if (!props.fileId) return
  chunksLoading.value = true
  chunkError.value = null
  try {
    const result = await listFileChunks(props.fileId, offset, chunkLimit)
    chunks.value = result.items
    chunkTotal.value = result.total
    chunkOffset.value = result.offset
  } catch (err) {
    chunkError.value = errorMessage(err)
  } finally {
    chunksLoading.value = false
  }
}

async function saveChunk(chunk: FileChunk, text: string): Promise<void> {
  if (!props.fileId || chunkBusy.value) return
  chunkBusy.value = true
  chunkError.value = null
  try {
    const updated = await updateFileChunk(props.fileId, chunk.id, text)
    const index = chunks.value.findIndex((item) => item.id === chunk.id)
    if (index >= 0) chunks.value[index] = updated
    chunksPanelRef.value?.closeEditor()
  } catch (err) {
    chunkError.value = errorMessage(err)
  } finally {
    chunkBusy.value = false
  }
}

async function removeChunk(chunk: FileChunk): Promise<void> {
  if (!props.fileId || chunkBusy.value) return
  chunkBusy.value = true
  chunkError.value = null
  try {
    await deleteFileChunk(props.fileId, chunk.id)
    await loadChunks(chunkOffset.value)
  } catch (err) {
    chunkError.value = errorMessage(err)
  } finally {
    chunkBusy.value = false
  }
}

async function addQa(question: string, answer: string): Promise<void> {
  if (!props.fileId || qaBusy.value) return
  qaBusy.value = true
  chunkError.value = null
  try {
    await createQaChunk(props.fileId, question, answer)
    chunksPanelRef.value?.resetQa()
    await loadChunks(0)
  } catch (err) {
    chunkError.value = errorMessage(err)
  } finally {
    qaBusy.value = false
  }
}

async function retryIndex(): Promise<void> {
  if (!props.fileId || indexBusy.value) return
  indexBusy.value = true
  indexError.value = null
  try {
    indexJob.value = await retryFileIndex(props.fileId)
    knowledge.startPolling()
    startIndexPolling(props.fileId)
  } catch (err) {
    indexError.value = errorMessage(err)
  } finally {
    indexBusy.value = false
  }
}

async function cancelIndex(): Promise<void> {
  if (!props.fileId || indexBusy.value) return
  indexBusy.value = true
  indexError.value = null
  try {
    indexJob.value = await cancelFileIndex(props.fileId)
  } catch (err) {
    indexError.value = errorMessage(err)
  } finally {
    indexBusy.value = false
  }
}

async function startIndex(): Promise<void> {
  if (!props.fileId || indexBusy.value) return
  indexBusy.value = true
  indexError.value = null
  try {
    indexJob.value = await startFileIndex(props.fileId)
    knowledge.startPolling()
    startIndexPolling(props.fileId)
  } catch (err) {
    indexError.value = errorMessage(err)
  } finally {
    indexBusy.value = false
  }
}

async function loadText(fileId: string): Promise<void> {
  try {
    content.value = await getFileContent(fileId)
  } catch (err) {
    // PDF 页文本尚未就绪时不覆盖原始页面预览。
    content.value = null
    if (!ocrDone.value) ocrError.value = errorMessage(err)
  }
}

function startPolling(fileId: string): void {
  stopPolling()
  pollTimer = window.setInterval(async () => {
    try {
      const job = await getFileOcr(fileId)
      ocrJob.value = job
      if (!job || job.status === 'completed') {
        stopPolling()
        if (job) {
          await loadText(fileId)
          await loadIndex(fileId)
        }
      } else if (job.status === 'failed') {
        stopPolling()
      }
    } catch {
      stopPolling()
    }
  }, 1000)
}

async function startOcr(): Promise<void> {
  if (!props.fileId || ocrBusy.value) return
  ocrBusy.value = true
  ocrError.value = null
  try {
    ocrJob.value = await startFileOcr(props.fileId)
    pdfTab.value = 'preview'
    startPolling(props.fileId)
  } catch (err) {
    ocrError.value = errorMessage(err)
  } finally {
    ocrBusy.value = false
  }
}

async function load(fileId: string): Promise<void> {
  stopPolling()
  stopIndexPolling()
  loading.value = true
  error.value = null
  detail.value = null
  content.value = null
  ocrJob.value = null
  ocrError.value = null
  indexJob.value = null
  indexError.value = null
  chunks.value = []
  chunkTotal.value = 0
  chunkOffset.value = 0
  chunkError.value = null
  chunksPanelRef.value?.closeEditor()
  viewTab.value = props.initialTab ?? 'content'
  pdfTab.value = 'preview'
  try {
    const fileDetail = await getFile(fileId)
    detail.value = fileDetail
    await loadIndex(fileId)
    if (viewTab.value === 'chunks') await loadChunks(0)
    if (fileDetail.file_type === 'pdf') {
      ocrJob.value = await getFileOcr(fileId)
      if (ocrJob.value?.status === 'completed') {
        await loadText(fileId)
      } else if (
        ocrJob.value?.status === 'pending' ||
        ocrJob.value?.status === 'running'
      ) {
        startPolling(fileId)
      }
    } else {
      content.value = await getFileContent(fileId)
    }
  } catch (err) {
    error.value = errorMessage(err)
  } finally {
    loading.value = false
  }
}

watch(
  () => props.fileId,
  (value) => {
    if (value) {
      void load(value)
    } else {
      stopPolling()
      stopIndexPolling()
    }
  },
  { immediate: true },
)

watch(
  () => props.initialTab,
  (value) => {
    if (value) viewTab.value = value
    if (value === 'chunks' && props.fileId) void loadChunks(0)
  },
)

watch(viewTab, (value) => {
  if (value === 'chunks' && props.fileId && chunks.value.length === 0) {
    void loadChunks(0)
  }
})

onBeforeUnmount(() => {
  stopPolling()
  stopIndexPolling()
})
</script>

<template>
  <Modal
    :open="isOpen"
    :title="detail?.filename ?? '文件预览'"
    width="880px"
    :z-index="200"
    @close="emit('close')"
  >
    <div v-if="loading" class="preview-loading">
      <span class="spinner spinner--sm" aria-hidden="true" />
      正在读取文件内容…
    </div>

    <div v-else-if="error" class="panel panel--error">
      <AppIcon name="alert" :size="16" />
      <div>
        <p class="panel--error__title">文件读取失败</p>
        <p class="panel--error__desc">{{ error }}</p>
      </div>
    </div>

    <template v-else-if="detail">
      <div class="preview-meta">
        <span class="chip">{{ fileTypeLabel(detail.file_type) }}</span>
        <span>{{ formatBytes(detail.size) }}</span>
        <span>更新于 {{ formatDateTime(detail.updated_at) }}</span>
      </div>

      <FileIndexCard
        :index-job="indexJob"
        :index-busy="indexBusy"
        :index-error="indexError"
        @start="startIndex"
        @cancel="cancelIndex"
        @retry="retryIndex"
      />

      <nav class="view-switcher">
        <button
          type="button"
          class="view-switcher__item"
          :class="{ 'view-switcher__item--active': viewTab === 'content' }"
          @click="viewTab = 'content'"
        >
          文件内容
        </button>
        <button
          type="button"
          class="view-switcher__item"
          :class="{ 'view-switcher__item--active': viewTab === 'chunks' }"
          @click="viewTab = 'chunks'"
        >
          切片治理
          <span class="view-switcher__count">{{ displayChunkTotal }}</span>
        </button>
      </nav>

      <template v-if="viewTab === 'content'">
        <div v-if="showOcrBar" class="ocr-bar">
          <template v-if="!ocrJob">
            <span class="ocr-bar__text">
              扫描版 PDF 可先做页面识别；文本型 PDF 会直接读取文字层。
            </span>
            <button
              type="button"
              class="btn btn--primary btn--sm"
              :disabled="ocrBusy"
              @click="startOcr"
            >
              {{ ocrBusy ? '启动中…' : '开始 OCR / 解析页面' }}
            </button>
          </template>
          <template v-else-if="ocrJob.status === 'pending' || ocrJob.status === 'running'">
            <span class="ocr-bar__text">
              正在读取第 {{ ocrJob.current_page ?? Math.min(ocrJob.processed_pages + 1, ocrJob.total_pages) }} 页…
            </span>
            <span class="ocr-bar__progress">
              {{ ocrJob.processed_pages }} / {{ ocrJob.total_pages }}
            </span>
          </template>
          <template v-else-if="ocrJob.status === 'completed'">
            <span
              v-if="ocrJob.failed_pages"
              class="ocr-bar__text ocr-bar__text--warning"
              :title="ocrJob.error || undefined"
            >
              {{ ocrJob.failed_pages }} 页识别失败，其余页已保留
            </span>
          </template>
          <template v-else-if="ocrJob.status === 'failed'">
            <span class="ocr-bar__text ocr-bar__text--error">
              页面识别失败：{{ ocrJob.error || '未知错误' }}
            </span>
            <button
              type="button"
              class="btn btn--ghost btn--sm"
              :disabled="ocrBusy"
              @click="startOcr"
            >
              重试
            </button>
          </template>
          <span v-if="ocrError" class="ocr-bar__text ocr-bar__text--error">
            {{ ocrError }}
          </span>
        </div>

        <div v-if="content?.truncated || showPdfToggle" class="preview-topbar">
          <p v-if="content?.truncated" class="preview-note">
            内容预览仅显示前 2 万字，知识库索引使用全文。
          </p>
          <span v-else />
          <div v-if="showPdfToggle" class="preview-toggle" role="group" aria-label="PDF 查看方式">
            <button
              type="button"
              class="preview-toggle__item"
              :class="{ 'preview-toggle__item--active': pdfTab === 'preview' }"
              @click="pdfTab = 'preview'"
            >
              原始页面
            </button>
            <button
              type="button"
              class="preview-toggle__item"
              :class="{ 'preview-toggle__item--active': pdfTab === 'text' }"
              @click="pdfTab = 'text'"
            >
              文字
            </button>
          </div>
        </div>
        <div class="preview-body">
          <iframe
            v-if="isPdf && pdfTab === 'preview'"
            :src="rawUrl"
            class="preview-pdf"
            title="PDF 原始页面预览"
          />
          <MarkdownText v-else-if="isMarkdown && content" :text="content.text" />
          <pre v-else-if="content" class="preview-text">{{ content.text }}</pre>
          <p v-else class="preview-empty">没有可显示的内容。</p>
        </div>
      </template>

      <FileChunksPanel
        v-else
        ref="chunksPanelRef"
        :chunks="chunks"
        :chunk-total="chunkTotal"
        :chunk-offset="chunkOffset"
        :chunk-limit="chunkLimit"
        :chunks-loading="chunksLoading"
        :chunk-busy="chunkBusy"
        :qa-busy="qaBusy"
        :chunk-error="chunkError"
        @refresh="loadChunks(chunkOffset)"
        @page="loadChunks($event)"
        @save-chunk="saveChunk"
        @remove-chunk="removeChunk"
        @add-qa="addQa"
      />
    </template>
  </Modal>
</template>

<style scoped>
/* FilePreviewModal — Aurora Glass
   Modal content only (the shell belongs to Modal.vue). */

.preview-loading {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 28px 2px;
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.12em;
  color: var(--text-faint);
}

.preview-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
  padding-bottom: 10px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
  font-family: var(--font-mono);
  font-size: 13px;
  letter-spacing: 0.07em;
  color: var(--text-faint);
}

.preview-meta .chip {
  height: 19px;
  padding: 0 8px;
  border-color: rgba(217, 164, 65, 0.26);
  border-radius: 999px;
  background: rgba(217, 164, 65, 0.09);
  color: var(--accent-hover);
  font-family: var(--font-mono);
  font-size: 10.5px;
  font-weight: 500;
  letter-spacing: 0.1em;
}

.ocr-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 9px 12px;
  margin-top: 12px;
  margin-bottom: 12px;
  padding: 10px 12px;
  border: 1px solid rgba(255, 255, 255, 0.07);
  border-left: 2px solid rgba(217, 164, 65, 0.5);
  border-radius: 10px;
  background: rgba(217, 164, 65, 0.05);
  font-size: 13px;
  line-height: 1.6;
  color: var(--text-muted);
}

.ocr-bar__text {
  line-height: 1.55;
}

.ocr-bar__text--error {
  color: var(--danger);
}

.ocr-bar__text--warning {
  color: var(--warning);
}

.ocr-bar__progress {
  padding: 2px 9px;
  border: 1px solid rgba(230, 182, 89, 0.28);
  border-radius: 999px;
  background: rgba(217, 164, 65, 0.08);
  color: var(--aqua);
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.04em;
  font-variant-numeric: tabular-nums;
  box-shadow: 0 0 18px -9px rgba(217, 164, 65, 0.9);
}

.preview-topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 10px;
}

.preview-topbar .preview-note {
  margin: 0;
}

.preview-toggle {
  display: inline-flex;
  gap: 2px;
  margin-left: auto;
}

.preview-toggle__item {
  padding: 4px 10px 5px;
  border: 0;
  border-bottom: 2px solid transparent;
  background: transparent;
  color: var(--text-muted);
  font-family: inherit;
  font-size: 13px;
  cursor: pointer;
  transition: color var(--dur-1) var(--ease-soft), border-color var(--dur-1) var(--ease-soft);
}

.preview-toggle__item--active {
  border-bottom-color: var(--accent);
  color: var(--text);
  font-weight: 600;
}

.preview-body {
  max-height: 64vh;
  overflow-y: auto;
  padding: 12px;
  border: 1px solid rgba(255, 255, 255, 0.07);
  border-radius: 12px;
  background: rgba(0, 0, 0, 0.28);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.04);
}

.preview-pdf {
  display: block;
  width: 100%;
  height: 56vh;
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 8px;
  background: var(--text);
}

.preview-text {
  margin: 0;
  padding: 14px 16px;
  border: 1px solid rgba(255, 255, 255, 0.055);
  border-radius: 10px;
  background: rgba(0, 0, 0, 0.22);
  font-family: var(--font-mono);
  font-size: 12px;
  line-height: 1.75;
  color: var(--text-secondary);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.preview-body :deep(.md-content) {
  padding: 2px 4px 4px;
  font-size: 13px;
  line-height: 1.75;
}

.preview-empty {
  margin: 0;
  padding: 20px 4px;
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.1em;
  color: var(--text-faint);
}

.view-switcher {
  display: flex;
  gap: 4px;
  margin-top: 16px;
  padding: 4px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--bg-subtle);
}

.view-switcher__item {
  flex: 1;
  padding: 8px 10px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--text-muted);
  font-size: 13px;
  cursor: pointer;
  transition: background var(--dur-1) var(--ease-soft);
}

.view-switcher__item--active {
  background: var(--bg-raised);
  color: var(--text);
  font-weight: 600;
  box-shadow: inset 0 0 0 1px var(--border-strong);
}

.view-switcher__count {
  margin-left: 4px;
  font-size: 12px;
  color: var(--text-faint);
}

.preview-note {
  margin: 10px 0 0;
  font-size: 13px;
  color: var(--text-muted);
}
</style>
