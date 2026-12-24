import { computed, nextTick, onBeforeUnmount, ref, watch, type Ref } from 'vue'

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

export interface UseFilePreviewProps {
  fileId: string | null
  page?: number
  chunkId?: string | null
  headingPath?: string | null
  sourceId?: string | null
  quote?: string | null
  initialTab?: 'content' | 'chunks'
}

export interface FilePreviewChunksHandle {
  closeEditor: () => void
  resetQa: () => void
  scrollToChunk: (id: string) => Promise<void> | void
}

export interface FilePreviewContentHandle {
  previewBodyRef: HTMLElement | null
  plainHitRef: HTMLElement | null
}

export function useFilePreview(
  props: UseFilePreviewProps,
  chunksPanelRef: Ref<FilePreviewChunksHandle | null>,
  contentPaneRef: Ref<FilePreviewContentHandle | null>,
) {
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

  async function loadIndex(fileId: string): Promise<void> {
    try {
      indexJob.value = await getFileIndex(fileId)
      if (isIndexActive(indexJob.value)) {
        startIndexPolling(fileId)
      }
    } catch (err) {
      indexError.value = errorMessage(err)
    }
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
      const res = highlightAndScrollRichPreview(contentPaneRef.value?.previewBodyRef ?? null, {
        chunkText: highlightedChunk.value?.text ?? null,
        headingPath: effectiveHeadingPath.value,
        blockType: highlightedChunk.value?.block_type ?? null,
        pageNo: effectiveLocationPage.value,
      })
      locationMatched.value = res.matched
      return
    }
    if (plainTextSegments.value && contentPaneRef.value?.plainHitRef) {
      scrollChildIntoContainer(
        contentPaneRef.value.previewBodyRef ?? null,
        contentPaneRef.value.plainHitRef,
      )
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

  return {
    detail,
    content,
    loading,
    error,
    ocrJob,
    indexJob,
    indexBusy,
    indexError,
    pdfTab,
    viewTab,
    chunks,
    chunkTotal,
    chunkOffset,
    chunkLimit,
    chunksLoading,
    chunkError,
    chunkBusy,
    qaBusy,
    highlightedChunk,
    locationMatched,
    isOpen,
    isPdf,
    hasCitationContext,
    effectiveLocationPage,
    effectiveHeadingPath,
    rawUrl,
    isRichPreview,
    richMarkdown,
    plainTextSegments,
    showPdfToggle,
    displayChunkTotal,
    contentLimitLabel,
    loadChunks,
    saveChunk,
    removeChunk,
    addQa,
    retryIndex,
    cancelIndex,
    startIndex,
  }
}
