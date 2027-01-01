// 模块职责：知识库任务的前端状态：轮询活跃任务、重试/取消、驱动浮窗进度。
// 约定：
// - 只在 Library 页面挂载期间轮询；没有活跃任务时自动停止，避免空转；
// - 组件不直接发请求，统一走 store，便于跨页共享与后续复用。
import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import {
  cancelFileIndex,
  listActiveKnowledgeJobs,
  retryFileIndex,
} from '@/api/endpoints'
import type { IndexJob } from '@/api/types'
import { errorMessage } from '@/utils/errors'

const BASE_POLL_MS = 2000
const MAX_BACKOFF_MS = 30_000
const MAX_CONSECUTIVE_ERRORS = 5

export const useKnowledgeStore = defineStore('knowledge', () => {
  const jobs = ref<IndexJob[]>([])
  const error = ref<string | null>(null)
  let timer: ReturnType<typeof setTimeout> | null = null
  let polling = false
  let inFlight: Promise<void> | null = null
  let consecutiveErrors = 0
  let visibilityAttached = false

  const activeCount = computed(() => jobs.value.length)
  const hasActive = computed(() => jobs.value.length > 0)

  function clearTimer(): void {
    if (timer !== null) {
      clearTimeout(timer)
      timer = null
    }
  }

  function isDocumentHidden(): boolean {
    return typeof document !== 'undefined' && document.visibilityState === 'hidden'
  }

  function handleVisibilityChange(): void {
    if (!polling) return
    if (isDocumentHidden()) {
      clearTimer()
    } else {
      clearTimer()
      void refresh()
    }
  }

  function attachVisibilityListener(): void {
    if (visibilityAttached || typeof document === 'undefined') return
    document.addEventListener('visibilitychange', handleVisibilityChange)
    visibilityAttached = true
  }

  function detachVisibilityListener(): void {
    if (!visibilityAttached || typeof document === 'undefined') return
    document.removeEventListener('visibilitychange', handleVisibilityChange)
    visibilityAttached = false
  }

  function scheduleNext(delayMs: number): void {
    clearTimer()
    if (!polling || isDocumentHidden()) return
    timer = setTimeout(() => {
      timer = null
      if (!polling || isDocumentHidden()) return
      void refresh()
    }, delayMs)
  }

  function refresh(): Promise<void> {
    if (inFlight) return inFlight
    clearTimer()
    inFlight = (async () => {
      try {
        jobs.value = await listActiveKnowledgeJobs()
        error.value = null
        consecutiveErrors = 0
        if (jobs.value.length === 0) {
          stopPolling()
        } else if (polling) {
          scheduleNext(BASE_POLL_MS)
        }
      } catch (err) {
        error.value = errorMessage(err)
        consecutiveErrors += 1
        if (consecutiveErrors >= MAX_CONSECUTIVE_ERRORS) {
          stopPolling()
        } else if (polling) {
          const backoffMs = Math.min(
            BASE_POLL_MS * 2 ** (consecutiveErrors - 1),
            MAX_BACKOFF_MS,
          )
          scheduleNext(backoffMs)
        }
      } finally {
        inFlight = null
      }
    })()
    return inFlight
  }

  function stopPolling(): void {
    polling = false
    clearTimer()
    detachVisibilityListener()
  }

  function startPolling(): void {
    if (polling) return
    polling = true
    consecutiveErrors = 0
    attachVisibilityListener()
    if (!isDocumentHidden()) {
      void refresh()
    }
  }

  function stop(): void {
    stopPolling()
    consecutiveErrors = 0
    jobs.value = []
    error.value = null
  }

  async function retry(job: IndexJob): Promise<void> {
    try {
      await retryFileIndex(job.file_id)
      await refresh()
    } catch (err) {
      error.value = errorMessage(err)
    }
  }

  async function cancel(job: IndexJob): Promise<void> {
    try {
      await cancelFileIndex(job.file_id)
      await refresh()
    } catch (err) {
      error.value = errorMessage(err)
    }
  }

  return {
    jobs,
    error,
    activeCount,
    hasActive,
    refresh,
    startPolling,
    stopPolling,
    stop,
    retry,
    cancel,
  }
})

export function knowledgeStageLabel(stage: string): string {
  switch (stage) {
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

export function indexStatusLabel(job: IndexJob): string {
  switch (job.status) {
    case 'pending':
      return '排队中'
    case 'running':
      return knowledgeStageLabel(job.stage)
    case 'completed':
      return '已完成'
    case 'failed':
      return '失败'
    case 'cancelled':
      return '已取消'
    default:
      return job.status
  }
}
