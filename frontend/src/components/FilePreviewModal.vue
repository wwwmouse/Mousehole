<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import MarkdownText from '@/components/MarkdownText.vue'
import Modal from '@/components/Modal.vue'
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
const editingChunkId = ref<string | null>(null)
const editingText = ref('')
const qaQuestion = ref('')
const qaAnswer = ref('')
const qaBusy = ref(false)
let pollTimer: number | null = null
let indexPollTimer: number | null = null

function chunkKindLabel(kind: string): string {
  if (kind === 'qa') return 'QA 补丁'
  if (kind === 'manual') return '人工新增'
  return '自动切片'
}

function stageText(job: IndexJob): string {
  switch (job.stage) {
    case 'queued':
      return '排队中'
    case 'prepare_pages':
      return '准备页面'
    case 'normalize':
      return '读取文本'
    case 'chunk':
      return '结构化分块'
    case 'embed':
      return '生成向量'
    case 'done':
      return '已完成'
    default:
      return '处理中'
  }
}

const isOpen = computed(() => Boolean(props.fileId))
const isPdf = computed(() => detail.value?.file_type === 'pdf')
const rawUrl = computed(() =>
  props.fileId ? fileRawUrl(props.fileId, props.page) : '',
)
const isMarkdown = computed(() => {
  const type = detail.value?.file_type
  return type === 'md' || type === 'markdown'
})
const hasPageStats = computed(() => (indexJob.value?.total_pages ?? 0) > 0)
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

function isIndexTerminal(job: IndexJob | null): boolean {
  return Boolean(
    job && ['completed', 'failed', 'cancelled'].includes(job.status),
  )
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

function startEditChunk(chunk: FileChunk): void {
  editingChunkId.value = chunk.id
  editingText.value = chunk.text
}

async function saveChunk(chunk: FileChunk): Promise<void> {
  if (!props.fileId || chunkBusy.value) return
  chunkBusy.value = true
  chunkError.value = null
  try {
    const updated = await updateFileChunk(
      props.fileId,
      chunk.id,
      editingText.value,
    )
    const index = chunks.value.findIndex((item) => item.id === chunk.id)
    if (index >= 0) chunks.value[index] = updated
    editingChunkId.value = null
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

async function addQa(): Promise<void> {
  if (!props.fileId || qaBusy.value) return
  qaBusy.value = true
  chunkError.value = null
  try {
    await createQaChunk(props.fileId, qaQuestion.value, qaAnswer.value)
    qaQuestion.value = ''
    qaAnswer.value = ''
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
  editingChunkId.value = null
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

      <section class="kb-card">
        <header class="card-head">
          <div class="card-head__text">
            <h3 class="card-title">文件总览</h3>
          </div>
          <div class="card-actions">
            <template v-if="!indexJob">
              <button
                type="button"
                class="btn btn--primary btn--sm"
                :disabled="indexBusy"
                @click="startIndex"
              >
                {{ indexBusy ? '启动中…' : '建立索引' }}
              </button>
            </template>
            <template v-else-if="isIndexActive(indexJob)">
              <button
                type="button"
                class="btn btn--ghost btn--sm"
                :disabled="indexBusy"
                @click="cancelIndex"
              >
                取消
              </button>
            </template>
            <template v-else-if="indexJob.status === 'completed'">
              <button
                type="button"
                class="btn btn--ghost btn--sm"
                :disabled="indexBusy"
                @click="startIndex"
              >
                重建索引
              </button>
            </template>
            <template v-else>
              <button
                v-if="indexJob.retryable"
                type="button"
                class="btn btn--primary btn--sm"
                :disabled="indexBusy"
                @click="retryIndex"
              >
                重试
              </button>
              <button
                type="button"
                class="btn btn--ghost btn--sm"
                :disabled="indexBusy"
                @click="startIndex"
              >
                重建索引
              </button>
            </template>
          </div>
        </header>

        <p v-if="!indexJob" class="kb-empty">尚未建立知识库索引。</p>

        <div v-else-if="isIndexActive(indexJob)" class="kb-running">
          <div class="kb-running__row">
            <span class="kb-stage">{{ stageText(indexJob) }}</span>
            <span v-if="indexJob.total_pages > 0" class="kb-metric">
              第 {{ indexJob.current_page ?? Math.min(indexJob.processed_pages + 1, indexJob.total_pages) }}/{{ indexJob.total_pages }} 页
            </span>
            <span v-if="indexJob.total_chunks > 0" class="kb-metric">
              切片 {{ indexJob.processed_chunks }}/{{ indexJob.total_chunks }}
            </span>
          </div>
          <div v-if="indexJob.total_pages > 0" class="kb-running__row kb-running__row--muted">
            <span>文本页 {{ indexJob.native_pages }}</span>
            <span>OCR 页 {{ indexJob.ocr_pages }}</span>
            <span v-if="indexJob.failed_pages">失败 {{ indexJob.failed_pages }}</span>
            <span v-if="indexJob.current_route">
              当前：{{ indexJob.current_route === 'ocr' ? 'OCR' : '文本层' }}
            </span>
          </div>
        </div>

        <div v-else-if="indexJob.status === 'completed'" class="overview-stats">
          <div v-if="hasPageStats" class="overview-pages">
            <div class="overview-stat overview-stat--total">
              <strong>{{ indexJob.total_pages }}</strong>
              <span>总页数</span>
            </div>
            <span class="overview-op">=</span>
            <div class="overview-stat">
              <strong>{{ indexJob.native_pages }}</strong>
              <span>文本页</span>
            </div>
            <span class="overview-op">+</span>
            <div class="overview-stat">
              <strong>{{ indexJob.ocr_pages }}</strong>
              <span>OCR 页</span>
            </div>
          </div>
          <span v-if="hasPageStats" class="overview-divider" aria-hidden="true" />
          <div class="overview-stat overview-stat--chunks">
            <strong>{{ indexJob.total_chunks }}</strong>
            <span>切片</span>
          </div>
          <div v-if="indexJob.failed_pages" class="overview-stat overview-stat--warn">
            <strong>{{ indexJob.failed_pages }}</strong>
            <span>失败页</span>
          </div>
        </div>

        <div v-else class="kb-error">
          <p>
            索引{{ indexJob.status === 'cancelled' ? '已取消' : '失败' }}：{{ indexJob.error || '未知错误' }}
          </p>
          <p v-if="indexJob.retry_hint" class="kb-error__hint">{{ indexJob.retry_hint }}</p>
        </div>
        <p v-if="indexError" class="kb-error__hint">{{ indexError }}</p>
      </section>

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

      <section v-else class="chunk-panel">
        <header class="card-head">
          <div class="card-head__text">
            <h3 class="card-title">切片治理</h3>
          </div>
          <div class="card-actions">
            <button
              type="button"
              class="btn btn--ghost btn--sm"
              @click="loadChunks(chunkOffset)"
            >
              刷新
            </button>
          </div>
        </header>

        <details class="qa-box">
          <summary class="qa-box__summary">新增 QA 补丁</summary>
          <div class="qa-box__body">
            <input v-model="qaQuestion" class="field__control" placeholder="问题" />
            <textarea
              v-model="qaAnswer"
              class="field__control"
              rows="2"
              placeholder="答案"
            />
            <button
              type="button"
              class="btn btn--primary btn--sm"
              :disabled="qaBusy || !qaQuestion.trim() || !qaAnswer.trim()"
              @click="addQa"
            >
              {{ qaBusy ? '写入中…' : '添加补丁' }}
            </button>
          </div>
        </details>

        <div v-if="chunksLoading" class="chunk-empty">正在加载切片…</div>
        <div v-else-if="chunks.length === 0" class="chunk-empty">
          还没有切片。完成索引后，这里会显示每个切片的结构、页码与来源。
        </div>
        <ul v-else class="chunk-list">
          <li v-for="chunk in chunks" :key="chunk.id" class="chunk-item">
            <div class="chunk-item__head">
              <span class="chip">#{{ chunk.chunk_index }}</span>
              <span v-if="chunk.heading_path" class="chunk-item__heading">
                {{ chunk.heading_path }}
              </span>
              <span class="chunk-item__page">
                p.{{ chunk.page_start }}<template v-if="chunk.page_end !== chunk.page_start">-{{ chunk.page_end }}</template>
              </span>
              <span class="chip chip--muted">{{ chunkKindLabel(chunk.chunk_kind) }}</span>
              <span v-if="chunk.is_manual" class="chip chip--muted">人工</span>
              <span class="chunk-item__chars">{{ chunk.char_count }} 字</span>
            </div>
            <template v-if="editingChunkId === chunk.id">
              <textarea v-model="editingText" class="chunk-item__editor" rows="5" />
              <div class="chunk-item__actions">
                <button
                  type="button"
                  class="btn btn--primary btn--sm"
                  :disabled="chunkBusy"
                  @click="saveChunk(chunk)"
                >
                  保存并重嵌入
                </button>
                <button
                  type="button"
                  class="btn btn--ghost btn--sm"
                  @click="editingChunkId = null"
                >
                  取消
                </button>
              </div>
            </template>
            <template v-else>
              <pre class="chunk-item__text">{{ chunk.text }}</pre>
              <div class="chunk-item__actions">
                <button
                  type="button"
                  class="btn btn--ghost btn--sm"
                  @click="startEditChunk(chunk)"
                >
                  编辑
                </button>
                <button
                  type="button"
                  class="btn btn--ghost btn--sm"
                  @click="removeChunk(chunk)"
                >
                  删除
                </button>
              </div>
            </template>
          </li>
        </ul>

        <div v-if="chunkTotal > 0" class="chunk-pager">
          <button
            type="button"
            class="btn btn--ghost btn--sm"
            :disabled="chunkOffset === 0"
            @click="loadChunks(chunkOffset - chunkLimit)"
          >
            上一页
          </button>
          <span class="chunk-pager__info">
            {{ chunkOffset + 1 }}–{{ Math.min(chunkOffset + chunkLimit, chunkTotal) }} / {{ chunkTotal }}
          </span>
          <button
            type="button"
            class="btn btn--ghost btn--sm"
            :disabled="chunkOffset + chunkLimit >= chunkTotal"
            @click="loadChunks(chunkOffset + chunkLimit)"
          >
            下一页
          </button>
        </div>

        <span v-if="chunkError" class="kb-error__hint">{{ chunkError }}</span>
      </section>
    </template>
  </Modal>
</template>
<style scoped>
/* FilePreviewModal — Aurora Glass
   Modal content only (the shell belongs to Modal.vue). Dark glass meta bar,
   framed PDF/text area, mono page counters and OCR / RAG progress rows. */

.preview-loading {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 28px 2px;
  font-family: var(--font-mono);
  font-size: 10px;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: var(--text-faint);
}

/* ------------------------------- meta bar --------------------------------- */

.preview-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
  padding-bottom: 10px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
  font-family: var(--font-mono);
  font-size: 9.5px;
  letter-spacing: 0.07em;
  text-transform: uppercase;
  color: var(--text-faint);
}

.preview-meta .chip {
  height: 19px;
  padding: 0 8px;
  border-color: rgba(122, 162, 255, 0.26);
  border-radius: 999px;
  background: rgba(122, 162, 255, 0.09);
  color: var(--accent-hover);
  font-family: var(--font-mono);
  font-size: 9px;
  font-weight: 500;
  letter-spacing: 0.1em;
  text-transform: uppercase;
}

.preview-meta__warn {
  padding: 1px 8px;
  border: 1px solid rgba(251, 191, 36, 0.3);
  border-radius: 999px;
  background: var(--warning-soft);
  color: var(--warning);
  font-size: 9px;
  letter-spacing: 0.08em;
}

/* ------------------------------- OCR / RAG -------------------------------- */

.ocr-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 9px 12px;
  margin-bottom: 12px;
  padding: 10px 12px;
  border: 1px solid rgba(255, 255, 255, 0.07);
  border-left: 2px solid rgba(122, 162, 255, 0.5);
  border-radius: 10px;
  background: rgba(122, 162, 255, 0.05);
  font-size: 12.5px;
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
  border: 1px solid rgba(110, 231, 255, 0.28);
  border-radius: 999px;
  background: rgba(34, 211, 238, 0.08);
  color: var(--aqua);
  font-family: var(--font-mono);
  font-size: 10px;
  letter-spacing: 0.04em;
  font-variant-numeric: tabular-nums;
  box-shadow: 0 0 18px -9px rgba(34, 211, 238, 0.9);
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

.ocr-index {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding-top: 9px;
  border-top: 1px solid rgba(255, 255, 255, 0.055);
}

.ocr-index .ocr-bar__text {
  font-family: var(--font-mono);
  font-size: 9.5px;
  letter-spacing: 0.04em;
  color: var(--text-faint);
}

.ocr-index .ocr-bar__text--error {
  color: var(--danger);
}

.ocr-index .btn {
  height: 26px;
  padding: 0 10px;
  border-radius: 7px;
  font-family: var(--font-mono);
  font-size: 9.5px;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

/* -------------------------------- preview --------------------------------- */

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
  /* light paper tone behind the browser PDF canvas */
  background: var(--text);
}

.preview-text {
  margin: 0;
  padding: 14px 16px;
  border: 1px solid rgba(255, 255, 255, 0.055);
  border-radius: 10px;
  background: rgba(0, 0, 0, 0.22);
  font-family: var(--font-mono);
  font-size: 11.5px;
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
  font-size: 10px;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--text-faint);
}

/* --------------------------- knowledge / chunks --------------------------- */
.knowledge-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-top: 12px;
  padding: 10px 12px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--bg-subtle);
}

.knowledge-bar__text {
  font-size: 12px;
  line-height: 1.6;
  color: var(--text-secondary);
}

.knowledge-bar__text--error {
  color: #ff9b9b;
}

.knowledge-bar__hint {
  font-size: 11.5px;
  color: var(--text-muted);
}

.tag-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-top: 8px;
}

.tag-editor {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 8px;
  padding: 10px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--bg-subtle);
}

.tag-editor__select,
.tag-editor__input {
  padding: 6px 8px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--bg-raised);
  color: var(--text);
  font-size: 12px;
}

.tag-editor__input {
  flex: 1;
  min-width: 160px;
}

.tag-editor__actions {
  display: flex;
  gap: 6px;
  width: 100%;
}

.view-tabs {
  display: flex;
  gap: 6px;
  margin-top: 12px;
}

.chunk-panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: 10px;
}

.chunk-qa {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 10px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--bg-subtle);
}

.chunk-qa__title {
  margin: 0;
  font-size: 12px;
  color: var(--text-secondary);
}

.chunk-qa__input,
.chunk-qa__textarea {
  padding: 6px 8px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--bg-raised);
  color: var(--text);
  font-size: 12px;
  resize: vertical;
}

.chunk-empty {
  padding: 16px;
  font-size: 12.5px;
  color: var(--text-muted);
  text-align: center;
}

.chunk-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.chunk-item {
  padding: 10px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--bg-raised);
}

.chunk-item__head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  font-size: 11.5px;
  color: var(--text-muted);
}

.chunk-item__heading {
  color: var(--text-secondary);
}

.chunk-item__chars {
  margin-left: auto;
}

.chunk-item__text {
  margin: 8px 0 0;
  max-height: 160px;
  overflow: auto;
  font-size: 12px;
  line-height: 1.6;
  color: var(--text);
  white-space: pre-wrap;
  word-break: break-word;
}

.chunk-item__editor {
  width: 100%;
  margin-top: 8px;
  padding: 8px;
  border: 1px solid var(--accent-border);
  border-radius: 8px;
  background: var(--bg);
  color: var(--text);
  font-size: 12px;
  line-height: 1.6;
  resize: vertical;
}

.chunk-item__actions {
  display: flex;
  gap: 6px;
  margin-top: 8px;
}

.chunk-pager {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
}

.chunk-pager__info {
  font-size: 11.5px;
  color: var(--text-muted);
}


/* ---------------------- knowledge cards / sections ---------------------- */
.kb-card,
.tag-card {
  margin-top: 12px;
  padding: 14px;
  border: 1px solid var(--border);
  border-radius: 12px;
  background: var(--bg-subtle);
}

.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.card-head__text {
  min-width: 0;
}

.card-title {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  letter-spacing: 0.01em;
  color: var(--text);
}

.card-desc {
  margin: 4px 0 0;
  font-size: 12.5px;
  line-height: 1.6;
  color: var(--text-muted);
}

.card-actions {
  display: flex;
  flex-shrink: 0;
  align-items: center;
  gap: 8px;
}

.kb-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 14px;
}

.kb-stat {
  min-width: 74px;
  padding: 10px 14px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--bg-raised);
}

.kb-stat strong {
  display: block;
  font-size: 20px;
  font-variant-numeric: tabular-nums;
  color: var(--text);
}

.kb-stat span {
  font-size: 12px;
  color: var(--text-muted);
}

.kb-stat--warn strong {
  color: #ffb86b;
}

.kb-empty {
  margin: 12px 0 0;
  font-size: 13px;
  color: var(--text-muted);
}

.kb-running {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 12px;
}

.kb-running__row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 14px;
  font-size: 13px;
  color: var(--text-secondary);
}

.kb-running__row--muted {
  font-size: 12.5px;
  color: var(--text-muted);
}

.kb-stage {
  font-weight: 600;
  color: var(--accent);
}

.kb-metric {
  font-size: 12.5px;
  color: var(--text-muted);
}

.kb-error {
  margin-top: 12px;
  font-size: 13px;
  line-height: 1.6;
  color: #ff9b9b;
}

.kb-error p {
  margin: 0 0 4px;
}

.kb-error__hint {
  margin: 8px 0 0;
  font-size: 12.5px;
  line-height: 1.6;
  color: var(--text-muted);
}

.tag-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 12px;
}

.tag-empty {
  margin: 12px 0 0;
  font-size: 12.5px;
  color: var(--text-muted);
}

.tag-editor {
  display: grid;
  grid-template-columns: minmax(130px, 0.7fr) minmax(0, 1.6fr);
  gap: 10px;
  margin-top: 12px;
  padding: 0;
  border: 0;
  background: transparent;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.field--grow {
  min-width: 0;
}

.field--full {
  grid-column: 1 / -1;
}

.field__label {
  font-size: 12px;
  color: var(--text-muted);
}

.field__control {
  width: 100%;
  padding: 7px 9px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--bg-raised);
  color: var(--text);
  font-size: 13px;
  line-height: 1.5;
}

.field__control:focus {
  outline: none;
  border-color: var(--accent-border);
}

.tag-editor__actions {
  display: flex;
  grid-column: 1 / -1;
  align-items: center;
  gap: 8px;
}

.tag-editor__retag {
  margin-left: auto;
}

.retag-confirm {
  grid-column: 1 / -1;
  padding: 10px;
  border: 1px solid rgba(251, 191, 36, 0.3);
  border-radius: 8px;
  background: var(--bg-subtle);
}

.retag-confirm p {
  margin: 0 0 8px;
  font-size: 12.5px;
  line-height: 1.6;
  color: var(--text-secondary);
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
  font-size: 12.5px;
  color: var(--text-muted);
}

.qa-box {
  margin-top: 12px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--bg-subtle);
}

.qa-box__summary {
  padding: 10px 12px;
  font-size: 13px;
  color: var(--text-secondary);
  cursor: pointer;
  list-style: none;
}

.qa-box__summary::-webkit-details-marker {
  display: none;
}

.qa-box__body {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 0 12px 12px;
}

.chunk-panel {
  margin-top: 12px;
}

.chunk-item__head {
  font-size: 12px;
}

.chunk-item__text {
  font-size: 13px;
  line-height: 1.65;
}

.chunk-item__page,
.chunk-item__chars {
  font-size: 12px;
}

.chunk-empty {
  font-size: 13px;
}


.preview-meta {
  font-size: 12.5px;
}

.kb-card .chip,
.tag-card .chip,
.chunk-item .chip {
  font-size: 12px;
}

.chunk-item__head {
  font-size: 12.5px;
}

.ocr-bar {
  font-size: 12.5px;
}


/* ---------------------- file overview stats ---------------------- */
.overview-stats {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-top: 14px;
}

.overview-pages {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 6px;
  border: 1px solid var(--border);
  border-radius: 12px;
  background: var(--bg-raised);
}

.overview-stat {
  min-width: 66px;
  padding: 8px 12px;
  border-radius: 8px;
  text-align: center;
}

.overview-stat strong {
  display: block;
  font-size: 20px;
  font-variant-numeric: tabular-nums;
  color: var(--text);
}

.overview-stat span {
  font-size: 12px;
  color: var(--text-muted);
}

.overview-stat--total {
  background: var(--bg-subtle);
}

.overview-stat--total strong {
  font-size: 24px;
}

.overview-stat--chunks {
  border: 1px solid var(--border);
  background: var(--bg-raised);
}

.overview-stat--warn strong {
  color: #ffb86b;
}

.overview-op {
  font-size: 14px;
  color: var(--text-faint);
}

.overview-divider {
  width: 1px;
  height: 44px;
  background: var(--border);
}

</style>
