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

export const useKnowledgeStore = defineStore('knowledge', () => {
  const jobs = ref<IndexJob[]>([])
  const error = ref<string | null>(null)
  let timer: number | null = null

  const activeCount = computed(() => jobs.value.length)
  const hasActive = computed(() => jobs.value.length > 0)

  async function refresh(): Promise<void> {
    try {
      jobs.value = await listActiveKnowledgeJobs()
      error.value = null
      if (jobs.value.length === 0) stopPolling()
    } catch (err) {
      error.value = errorMessage(err)
    }
  }

  function stopPolling(): void {
    if (timer !== null) {
      window.clearInterval(timer)
      timer = null
    }
  }

  function startPolling(): void {
    if (timer !== null) return
    void refresh()
    timer = window.setInterval(() => {
      void refresh()
    }, 2000)
  }

  function stop(): void {
    stopPolling()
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
    case 'tag':
      return '识别标签'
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
