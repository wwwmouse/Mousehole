// @vitest-environment happy-dom
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { IndexJob } from '@/api/types'

const mockApi = vi.hoisted(() => ({
  listActiveKnowledgeJobs: vi.fn(),
  retryFileIndex: vi.fn(),
  cancelFileIndex: vi.fn(),
}))

vi.mock('@/api/endpoints', () => mockApi)

import { useKnowledgeStore } from '@/stores/knowledge'

function makeJob(id = 'job-1'): IndexJob {
  return {
    id,
    file_id: 'file-1',
    status: 'running',
    stage: 'embed',
    embedding_model: 'bge-m3',
    total_chunks: 10,
    processed_chunks: 3,
    total_pages: 2,
    processed_pages: 1,
    native_pages: 1,
    ocr_pages: 0,
    failed_pages: 0,
    current_page: 1,
    current_route: 'text',
    attempts: 1,
    max_attempts: 3,
    cancel_requested: false,
    error: null,
    error_code: null,
    retryable: true,
    retry_hint: null,
    created_at: '2026-12-20T00:00:00Z',
    started_at: '2026-12-20T00:00:01Z',
    completed_at: null,
  }
}

beforeEach(() => {
  vi.clearAllMocks()
  vi.useFakeTimers()
  setActivePinia(createPinia())
  Object.defineProperty(document, 'visibilityState', {
    configurable: true,
    get: () => 'visible',
  })
})

afterEach(() => {
  const store = useKnowledgeStore()
  store.stop()
  vi.useRealTimers()
})

describe('stores/knowledge polling lifecycle', () => {
  it('deduplicates concurrent in-flight refresh() calls', async () => {
    let resolveReq!: (jobs: IndexJob[]) => void
    mockApi.listActiveKnowledgeJobs.mockImplementation(
      () =>
        new Promise<IndexJob[]>((resolve) => {
          resolveReq = resolve
        }),
    )

    const store = useKnowledgeStore()
    const p1 = store.refresh()
    const p2 = store.refresh()
    expect(mockApi.listActiveKnowledgeJobs).toHaveBeenCalledTimes(1)

    resolveReq([makeJob()])
    await Promise.all([p1, p2])
    expect(store.activeCount).toBe(1)
  })

  it('backs off exponentially on consecutive failures and stops after 5 while retaining error', async () => {
    mockApi.listActiveKnowledgeJobs.mockRejectedValue(new Error('backend unreachable'))

    const store = useKnowledgeStore()
    store.startPolling()

    // Initial immediate call (failure #1 -> schedules +2000ms)
    await vi.advanceTimersByTimeAsync(0)
    expect(mockApi.listActiveKnowledgeJobs).toHaveBeenCalledTimes(1)
    expect(store.error).toContain('backend unreachable')

    // Failure #2 at +2000ms -> schedules +4000ms
    await vi.advanceTimersByTimeAsync(2000)
    expect(mockApi.listActiveKnowledgeJobs).toHaveBeenCalledTimes(2)

    // Still not called at +3999ms after failure #2
    await vi.advanceTimersByTimeAsync(3999)
    expect(mockApi.listActiveKnowledgeJobs).toHaveBeenCalledTimes(2)

    // Failure #3 at +4000ms -> schedules +8000ms
    await vi.advanceTimersByTimeAsync(1)
    expect(mockApi.listActiveKnowledgeJobs).toHaveBeenCalledTimes(3)

    // Failure #4 at +8000ms -> schedules +16000ms
    await vi.advanceTimersByTimeAsync(8000)
    expect(mockApi.listActiveKnowledgeJobs).toHaveBeenCalledTimes(4)

    // Failure #5 at +16000ms -> stops polling while keeping error visible
    await vi.advanceTimersByTimeAsync(16_000)
    expect(mockApi.listActiveKnowledgeJobs).toHaveBeenCalledTimes(5)

    // No further polling after stopping
    await vi.advanceTimersByTimeAsync(60_000)
    expect(mockApi.listActiveKnowledgeJobs).toHaveBeenCalledTimes(5)
    expect(store.error).toContain('backend unreachable')
  })

  it('pauses when tab becomes hidden and resumes immediately when visible again', async () => {
    mockApi.listActiveKnowledgeJobs.mockResolvedValue([makeJob()])

    let visibility: DocumentVisibilityState = 'visible'
    Object.defineProperty(document, 'visibilityState', {
      configurable: true,
      get: () => visibility,
    })

    const store = useKnowledgeStore()
    store.startPolling()
    await vi.advanceTimersByTimeAsync(0)
    expect(mockApi.listActiveKnowledgeJobs).toHaveBeenCalledTimes(1)

    // Hide tab -> polling timer cleared
    visibility = 'hidden'
    document.dispatchEvent(new Event('visibilitychange'))
    await vi.advanceTimersByTimeAsync(10_000)
    expect(mockApi.listActiveKnowledgeJobs).toHaveBeenCalledTimes(1)

    // Show tab -> resumes immediately
    visibility = 'visible'
    document.dispatchEvent(new Event('visibilitychange'))
    await vi.advanceTimersByTimeAsync(0)
    expect(mockApi.listActiveKnowledgeJobs).toHaveBeenCalledTimes(2)

    // stopPolling() stops further ticks
    store.stopPolling()
    await vi.advanceTimersByTimeAsync(10_000)
    expect(mockApi.listActiveKnowledgeJobs).toHaveBeenCalledTimes(2)
  })
})
