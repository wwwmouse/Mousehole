<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import MarkdownText from '@/components/MarkdownText.vue'
import Modal from '@/components/Modal.vue'
import {
  fileRawUrl,
  getFile,
  getFileContent,
  getFileIndex,
  getFileOcr,
  startFileIndex,
  startFileOcr,
} from '@/api/endpoints'
import type { FileContent, FileDetail, IndexJob, OcrJob } from '@/api/types'
import { errorMessage } from '@/utils/errors'
import { fileTypeLabel, formatBytes, formatDateTime } from '@/utils/format'

const props = defineProps<{ fileId: string | null; page?: number }>()
const emit = defineEmits<{ close: [] }>()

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

function startIndexPolling(fileId: string): void {
  stopIndexPolling()
  indexPollTimer = window.setInterval(async () => {
    try {
      const job = await getFileIndex(fileId)
      indexJob.value = job
      if (!job || job.status === 'completed' || job.status === 'failed') {
        stopIndexPolling()
      }
    } catch {
      stopIndexPolling()
    }
  }, 1000)
}

async function startIndex(): Promise<void> {
  if (!props.fileId || indexBusy.value) return
  indexBusy.value = true
  indexError.value = null
  try {
    indexJob.value = await startFileIndex(props.fileId)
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
  pdfTab.value = 'preview'
  try {
    const fileDetail = await getFile(fileId)
    detail.value = fileDetail
    if (fileDetail.file_type === 'pdf') {
      ocrJob.value = await getFileOcr(fileId)
      if (ocrJob.value?.status === 'completed') {
        await loadText(fileId)
        await loadIndex(fileId)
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
        <span v-if="content?.truncated" class="preview-meta__warn">内容已截断</span>
      </div>

      <div v-if="isPdf" class="ocr-bar">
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
          <span class="ocr-bar__text">
            已解析 {{ ocrJob.processed_pages }} 页：文本页 {{ ocrJob.native_pages }} ·
            OCR 页 {{ ocrJob.ocr_pages }} · 平均图片覆盖率 {{ ocrJob.image_coverage }}%
          </span>
          <span
            v-if="ocrJob.failed_pages"
            class="ocr-bar__text ocr-bar__text--warning"
            :title="ocrJob.error || undefined"
          >
            {{ ocrJob.failed_pages }} 页识别失败，其余页已保留
          </span>
          <div class="ocr-bar__tabs">
            <button
              type="button"
              class="btn btn--ghost btn--sm"
              :class="{ 'btn--active': pdfTab === 'preview' }"
              @click="pdfTab = 'preview'"
            >
              原始页面
            </button>
            <button
              type="button"
              class="btn btn--ghost btn--sm"
              :class="{ 'btn--active': pdfTab === 'text' }"
              @click="pdfTab = 'text'"
            >
              文字
            </button>
          </div>
          <div class="ocr-index">
            <span
              v-if="indexJob?.status === 'pending' || indexJob?.status === 'running'"
              class="ocr-bar__text"
            >
              正在建立 RAG 索引 {{ indexJob.processed_chunks }} / {{ indexJob.total_chunks }} 块
            </span>
            <span v-else-if="indexJob?.status === 'completed'" class="ocr-bar__text">
              已建立 RAG 索引：{{ indexJob.total_chunks }} 块
            </span>
            <span
              v-else-if="indexJob?.status === 'failed'"
              class="ocr-bar__text ocr-bar__text--error"
              :title="indexJob.error || undefined"
            >
              索引失败
            </span>
            <button
              v-if="!indexJob || indexJob.status === 'failed'"
              type="button"
              class="btn btn--ghost btn--sm"
              :disabled="indexBusy"
              @click="startIndex"
            >
              {{ indexBusy ? '启动中…' : '建立 RAG 索引' }}
            </button>
            <span v-if="indexError" class="ocr-bar__text ocr-bar__text--error">
              {{ indexError }}
            </span>
          </div>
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
  font-size: 11.5px;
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

.ocr-bar__tabs {
  display: flex;
  gap: 4px;
}

.ocr-bar__tabs .btn {
  height: 26px;
  padding: 0 10px;
  border-radius: 7px;
  font-family: var(--font-mono);
  font-size: 9.5px;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.ocr-bar__tabs .btn--active {
  border-color: var(--accent-border);
  background: rgba(122, 162, 255, 0.16);
  color: var(--text);
  box-shadow:
    0 0 0 1px rgba(122, 162, 255, 0.12),
    0 0 20px -10px rgba(122, 162, 255, 0.9);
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
</style>
