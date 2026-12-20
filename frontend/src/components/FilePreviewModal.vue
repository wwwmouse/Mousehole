<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'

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
  getFileChunk,
  getFileContent,
  getFileIndex,
  getFileOcr,
  listFileChunks,
  retryFileIndex,
  startFileIndex,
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
import {
  csvToMarkdownTable,
  hasMarkdownTable,
  highlightAndScrollRichPreview,
  locatePlainTextRange,
  scrollChildIntoContainer,
} from '@/utils/documentLocator'
import { errorMessage } from '@/utils/errors'
import { fileTypeLabel, formatBytes, formatDateTime } from '@/utils/format'

const props = defineProps<{
  fileId: string | null
  page?: number
  chunkId?: string | null
  headingPath?: string | null
  sourceId?: string | null
  quote?: string | null
  initialTab?: 'content' | 'chunks'
}>()
const emit = defineEmits<{ close: [] }>()
const knowledge = useKnowledgeStore()

const detail = ref<FileDetail | null>(null)
const content = ref<FileContent | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)
const ocrJob = ref<OcrJob | null>(null)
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
const highlightedChunk = ref<FileChunk | null>(null)
const locationMatched = ref<boolean | null>(null)
const chunksPanelRef = ref<InstanceType<typeof FileChunksPanel> | null>(null)
const previewBodyRef = ref<HTMLElement | null>(null)
const plainHitRef = ref<HTMLElement | null>(null)
let pollTimer: number | null = null
let indexPollTimer: number | null = null

const isOpen = computed(() => Boolean(props.fileId))
const isPdf = computed(() => detail.value?.file_type === 'pdf')
const hasCitationContext = computed(() =>
  Boolean(
    highlightedChunk.value ||
      props.sourceId ||
      props.page ||
      props.quote ||
      props.chunkId,
  ),
)
const effectiveLocationPage = computed(
  () => highlightedChunk.value?.page_start ?? props.page ?? null,
)
const effectiveHeadingPath = computed(
  () => highlightedChunk.value?.heading_path ?? props.headingPath ?? null,
)
const rawUrl = computed(() =>
  props.fileId
    ? fileRawUrl(props.fileId, effectiveLocationPage.value ?? undefined)
    : '',
)
const isRichPreview = computed(() => {
  const type = detail.value?.file_type
  if (isPdf.value && pdfTab.value === 'text') return true
  return (
    type === 'md' ||
    type === 'markdown' ||
    type === 'docx' ||
    type === 'xlsx' ||
    type === 'csv'
  )
})
const richMarkdown = computed(() => {
  if (!content.value) return ''
  if (isPdf.value) {
    return content.value.text.replace(
      /^---\s*第\s*(\d+)\s*页\s*---$/gm,
      '#### 第 $1 页',
    )
  }
  if (detail.value?.file_type === 'csv') {
    return hasMarkdownTable(content.value.text)
      ? content.value.text
      : csvToMarkdownTable(content.value.text)
  }
  return content.value.text
})
const plainTextSegments = computed(() => {
  if (
    !content.value ||
    isRichPreview.value ||
    !hasCitationContext.value ||
    (isPdf.value && pdfTab.value === 'preview')
  ) {
    return null
  }
  const range = locatePlainTextRange(
    content.value.text,
    highlightedChunk.value?.text ?? null,
    effectiveLocationPage.value,
  )
  if (!range) return null
  return {
    before: content.value.text.slice(0, range.start),
    hit: content.value.text.slice(range.start, range.end),
    after: content.value.text.slice(range.end),
  }
})
const showPdfToggle = computed(
  () => isPdf.value && ocrJob.value?.status === 'completed',
)
const displayChunkTotal = computed(
  () => chunkTotal.value || indexJob.value?.total_chunks || 0,
)
const contentLimitLabel = computed(() => (props.chunkId ? '12 万字' : '2 万字'))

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
        if (job) {
          await refreshKnowledgeSideEffects()
          if (isPdf.value) {
            ocrJob.value = await getFileOcr(fileId)
            if (ocrJob.value?.status === 'completed') await loadText(fileId)
          }
        }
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

async function startIndex(reparse = false): Promise<void> {
  if (!props.fileId || indexBusy.value) return
  indexBusy.value = true
  indexError.value = null
  try {
    indexJob.value = await startFileIndex(
      props.fileId,
      reparse ? { reparse: true } : undefined,
    )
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
    const maxChars = props.chunkId ? 120_000 : 20_000
    content.value = await getFileContent(fileId, maxChars)
    if (viewTab.value === 'content') {
      await syncContentLocation()
    }
  } catch {
    // PDF 页文本尚未就绪时不覆盖原始页面预览。
    content.value = null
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

async function load(fileId: string): Promise<void> {
  stopPolling()
  stopIndexPolling()
  loading.value = true
  error.value = null
  detail.value = null
  content.value = null
  ocrJob.value = null
  indexJob.value = null
  indexError.value = null
  chunks.value = []
  chunkTotal.value = 0
  chunkOffset.value = 0
  chunkError.value = null
  highlightedChunk.value = null
  locationMatched.value = null
  chunksPanelRef.value?.closeEditor()
  viewTab.value = props.initialTab ?? 'content'
  pdfTab.value = 'preview'
  try {
    const fileDetail = await getFile(fileId)
    detail.value = fileDetail
    await loadIndex(fileId)
    if (props.chunkId) {
      try {
        highlightedChunk.value = await getFileChunk(fileId, props.chunkId)
      } catch {
        highlightedChunk.value = null
      }
    }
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
      const maxChars = props.chunkId ? 120_000 : 20_000
      content.value = await getFileContent(fileId, maxChars)
    }
  } catch (err) {
    error.value = errorMessage(err)
  } finally {
    loading.value = false
    await nextTick()
    if (viewTab.value === 'chunks') {
      await syncChunksLocation()
    } else {
      await syncContentLocation()
    }
  }
}

async function syncContentLocation(): Promise<void> {
  if (viewTab.value !== 'content' || !detail.value) {
    locationMatched.value = null
    return
  }
  if (!hasCitationContext.value) {
    locationMatched.value = null
    return
  }
  if (isPdf.value && pdfTab.value === 'preview') {
    locationMatched.value = true
    return
  }
  if (!content.value) {
    locationMatched.value = null
    return
  }
  await nextTick()
  if (isRichPreview.value) {
    const res = highlightAndScrollRichPreview(previewBodyRef.value, {
      chunkText: highlightedChunk.value?.text ?? null,
      headingPath: effectiveHeadingPath.value,
      blockType: highlightedChunk.value?.block_type ?? null,
      pageNo: effectiveLocationPage.value,
    })
    locationMatched.value = res.matched
    return
  }
  if (plainTextSegments.value && plainHitRef.value) {
    scrollChildIntoContainer(previewBodyRef.value, plainHitRef.value)
    locationMatched.value = true
    return
  }
  locationMatched.value = false
}

async function syncChunksLocation(): Promise<void> {
  if (!props.fileId || viewTab.value !== 'chunks') return
  const target = highlightedChunk.value
  if (target) {
    const pos = target.position ?? 0
    const targetOffset = Math.max(0, Math.floor(pos / chunkLimit) * chunkLimit)
    if (!chunks.value.some((item) => item.id === target.id)) {
      await loadChunks(targetOffset)
    }
    await nextTick()
    await chunksPanelRef.value?.scrollToChunk(target.id)
    return
  }
  if (chunks.value.length === 0) {
    await loadChunks(0)
  }
}

watch(
  () => [props.fileId, props.chunkId, props.page] as const,
  ([value]) => {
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
    if (value === 'chunks' && props.fileId && !loading.value) {
      void syncChunksLocation()
    }
  },
)

watch(viewTab, (value) => {
  if (loading.value) return
  if (value === 'chunks') {
    void syncChunksLocation()
  } else {
    void syncContentLocation()
  }
})

watch(pdfTab, () => {
  if (loading.value || viewTab.value !== 'content') return
  void syncContentLocation()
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
        :can-reparse="isPdf"
        @start="startIndex(false)"
        @reparse="startIndex(true)"
        @cancel="cancelIndex"
        @retry="retryIndex"
      />

      <div
        v-if="hasCitationContext"
        class="citation-quote"
        role="region"
        aria-label="当前核验的回答原句"
      >
        <div class="citation-quote__meta">
          <span class="citation-quote__badge num">
            {{ sourceId ? `[${sourceId}]` : '引用溯源' }}
          </span>
          <span class="citation-quote__label">引自回答</span>
          <span v-if="effectiveLocationPage" class="citation-quote__loc num">
            第 {{ effectiveLocationPage }} 页
          </span>
          <span v-if="effectiveHeadingPath" class="citation-quote__path">
            {{ effectiveHeadingPath }}
          </span>
          <span v-if="highlightedChunk" class="citation-quote__chunk num">
            #{{ highlightedChunk.chunk_index }}
          </span>
        </div>
        <blockquote v-if="quote" class="citation-quote__body">
          {{ quote }}
        </blockquote>
        <p v-else class="citation-quote__fallback">
          正在对照原文档第 {{ effectiveLocationPage ?? 1 }} 页核验上下文
        </p>
      </div>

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
          <span
            v-if="highlightedChunk"
            class="view-switcher__dot"
            title="已定位到对应切片"
          />
          <span class="view-switcher__count">{{ displayChunkTotal }}</span>
        </button>
      </nav>

      <template v-if="viewTab === 'content'">
        <div v-if="content?.truncated || showPdfToggle" class="preview-topbar">
          <p
            v-if="content?.truncated && hasCitationContext && locationMatched === false"
            class="preview-note"
          >
            内容预览仅加载前 {{ contentLimitLabel }}，当前引用位置超出范围，请切换「切片治理」直接查看对应切片。
          </p>
          <p v-else-if="content?.truncated" class="preview-note">
            内容预览仅显示前 {{ contentLimitLabel }}，知识库索引使用全文。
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
        <div ref="previewBodyRef" class="preview-body">
          <iframe
            v-if="isPdf && pdfTab === 'preview'"
            :src="rawUrl"
            class="preview-pdf"
            title="PDF 原始页面预览"
          />
          <MarkdownText v-else-if="isRichPreview && content" :text="richMarkdown" />
          <pre v-else-if="plainTextSegments" class="preview-text">{{ plainTextSegments.before }}<mark ref="plainHitRef" class="preview-hit-mark">{{ plainTextSegments.hit }}</mark>{{ plainTextSegments.after }}</pre>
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
        :highlight-chunk-id="highlightedChunk?.id ?? chunkId ?? null"
        :file-type="detail.file_type"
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
/* Precision Reading Register for File & Chunk Inspection */

.preview-loading {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 28px 2px;
  font-size: var(--text-sm);
  color: var(--text-muted);
}

.preview-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 14px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--rule);
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.preview-meta .chip {
  height: 22px;
  padding: 0 9px;
  border-color: var(--tone-teal-border);
  background: var(--tone-teal-soft);
  color: var(--tone-teal);
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 600;
}

.preview-topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 10px;
  margin-bottom: 8px;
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
  padding: 5px 10px 6px;
  border: 0;
  border-bottom: 2px solid transparent;
  background: transparent;
  color: var(--text-muted);
  font-family: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
  transition: color var(--dur-1) var(--ease-soft), border-color var(--dur-1) var(--ease-soft);
}

.preview-toggle__item--active {
  border-bottom-color: var(--accent);
  color: var(--text);
  font-weight: 600;
}

.preview-body {
  max-height: 48vh;
  overflow-y: auto;
  padding: 16px;
  border: 1px solid var(--rule);
  border-radius: var(--radius);
  background: var(--bg-sunken);
}

.preview-pdf {
  display: block;
  width: 100%;
  height: 48vh;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: #ffffff;
}

.preview-text {
  margin: 0;
  padding: 16px 18px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--bg-paper);
  font-family: var(--font-mono);
  font-size: 12.5px;
  line-height: 1.75;
  color: var(--text-secondary);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.preview-body :deep(.md-content) {
  padding: 16px 20px;
  border-radius: var(--radius-sm);
  background: var(--bg-paper);
}

.preview-body :deep(.md-table) {
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}

.preview-body :deep(.preview-hit) {
  position: relative;
  border-radius: var(--radius-xs);
  background: var(--accent-soft);
  box-shadow: inset 3px 0 0 var(--accent);
}

.preview-body :deep(p.preview-hit),
.preview-body :deep(li.preview-hit),
.preview-body :deep(blockquote.preview-hit),
.preview-body :deep(h1.preview-hit),
.preview-body :deep(h2.preview-hit),
.preview-body :deep(h3.preview-hit),
.preview-body :deep(h4.preview-hit),
.preview-body :deep(h5.preview-hit),
.preview-body :deep(h6.preview-hit) {
  padding: 6px 10px 6px 12px;
}

.preview-body :deep(tr.preview-hit) {
  box-shadow: none;
}

.preview-body :deep(tr.preview-hit td) {
  background: var(--accent-soft);
  color: var(--text);
}

.preview-body :deep(tr.preview-hit td:first-child) {
  box-shadow: inset 3px 0 0 var(--accent);
}

.preview-hit-mark {
  padding: 1px 3px;
  border-radius: var(--radius-xs);
  background: var(--accent-soft-strong);
  color: var(--text);
  box-shadow: 0 0 0 1px var(--accent-border);
}

.preview-empty {
  margin: 0;
  padding: 24px 4px;
  font-size: var(--text-sm);
  color: var(--text-muted);
}

.view-switcher {
  display: flex;
  gap: 4px;
  margin-top: 12px;
  margin-bottom: 12px;
  padding: 4px;
  border: 1px solid var(--rule);
  border-radius: var(--radius);
  background: var(--bg-sunken);
}

.view-switcher__item {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 1;
  gap: 5px;
  padding: 8px 10px;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--text-muted);
  font-size: var(--text-sm);
  font-weight: 500;
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft),
    box-shadow var(--dur-1) var(--ease-soft);
}

.view-switcher__item--active {
  background: var(--bg-paper);
  color: var(--text);
  font-weight: 600;
  box-shadow: var(--shadow-xs);
}

.view-switcher__dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--accent);
  flex-shrink: 0;
}

.view-switcher__count {
  font-family: var(--font-mono);
  font-size: 11.5px;
  color: var(--text-muted);
}

.preview-note {
  margin: 10px 0 0;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.citation-quote {
  margin: 12px 0 0;
  padding: 10px 14px;
  border: 1px solid var(--accent-border);
  border-left: 3px solid var(--accent);
  border-radius: var(--radius);
  background: var(--accent-soft);
}

.citation-quote__meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  font-size: var(--text-xs);
}

.citation-quote__badge {
  padding: 1px 7px;
  border-radius: var(--radius-xs);
  background: var(--accent);
  color: var(--accent-ink);
  font-weight: 600;
}

.citation-quote__label {
  font-weight: 600;
  color: var(--accent);
}

.citation-quote__loc {
  color: var(--text);
  font-weight: 500;
}

.citation-quote__path {
  color: var(--text-secondary);
}

.citation-quote__chunk {
  margin-left: auto;
  color: var(--text-muted);
}

.citation-quote__body {
  margin: 7px 0 0;
  max-height: 92px;
  overflow-y: auto;
  font-family: var(--font-sans);
  font-size: 13.5px;
  line-height: 1.65;
  color: var(--text);
}

.citation-quote__fallback {
  margin: 6px 0 0;
  font-size: var(--text-xs);
  color: var(--text-secondary);
}
</style>
