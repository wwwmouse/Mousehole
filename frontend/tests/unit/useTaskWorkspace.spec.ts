// @vitest-environment happy-dom
import { defineComponent, reactive } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { Task, TaskFileContext } from '@/api/types'

const routeState = reactive<{ params: Record<string, string>; query: Record<string, string> }>({
  params: { id: 'task-a' },
  query: {},
})

const mockRouter = {
  replace: vi.fn(),
  push: vi.fn(),
}

vi.mock('vue-router', () => ({
  useRoute: () => routeState,
  useRouter: () => mockRouter,
}))

const mockApi = vi.hoisted(() => ({
  deleteTask: vi.fn(),
  getProject: vi.fn(),
  getTask: vi.fn(),
  getTaskFiles: vi.fn(),
  listModels: vi.fn(),
  listProjects: vi.fn(),
  listTasks: vi.fn(),
  removeTaskFileOverride: vi.fn(),
  updateTask: vi.fn(),
  updateTaskFile: vi.fn(),
}))

vi.mock('@/api/endpoints', () => mockApi)

import { useTaskWorkspace } from '@/composables/useTaskWorkspace'

function makeTask(id: string, overrides: Partial<Task> = {}): Task {
  return {
    id,
    workspace_id: 'ws-1',
    project_id: null,
    title: `Task ${id}`,
    description: null,
    status: 'active',
    model_provider: 'deepseek',
    model_name: 'deepseek-chat',
    temperature: null,
    max_tokens: null,
    usage: null,
    last_message_at: null,
    created_at: '2026-12-20T00:00:00Z',
    updated_at: '2026-12-20T00:00:00Z',
    ...overrides,
  }
}

function makeFileCtx(includeCount: number): TaskFileContext {
  return {
    available: [],
    excluded: [],
    project_file_count: 0,
    task_include_count: includeCount,
    task_exclude_count: 0,
  }
}

function mountWorkspace() {
  const pinia = createPinia()
  setActivePinia(pinia)
  let exposed!: ReturnType<typeof useTaskWorkspace>
  const Host = defineComponent({
    setup() {
      exposed = useTaskWorkspace()
      return () => null
    },
  })
  const wrapper = mount(Host, { global: { plugins: [pinia] } })
  return { wrapper, ws: exposed }
}

beforeEach(() => {
  vi.clearAllMocks()
  routeState.params.id = 'task-a'
  routeState.query = {}
  mockApi.listModels.mockResolvedValue([])
  mockApi.listProjects.mockResolvedValue([])
  mockApi.listTasks.mockResolvedValue([])
  mockApi.getTaskFiles.mockResolvedValue(makeFileCtx(0))
})

describe('useTaskWorkspace', () => {
  it('deduplicates listProjects on mount (calls once via loadNavigation)', async () => {
    mockApi.getTask.mockResolvedValue(makeTask('task-a'))
    const { wrapper } = mountWorkspace()
    await flushPromises()
    expect(mockApi.listProjects).toHaveBeenCalledTimes(1)
    wrapper.unmount()
  })

  it('ignores stale getTask responses when switching tasks quickly', async () => {
    let resolveTaskA!: (task: Task) => void
    const taskAPromise = new Promise<Task>((resolve) => {
      resolveTaskA = resolve
    })
    mockApi.getTask
      .mockReturnValueOnce(taskAPromise)
      .mockResolvedValueOnce(makeTask('task-b', { title: 'Task B (Latest)' }))

    const { wrapper, ws } = mountWorkspace()

    // Switch immediately to task-b before task-a finishes loading.
    routeState.params.id = 'task-b'
    await flushPromises()
    expect(ws.task.value?.id).toBe('task-b')
    expect(ws.task.value?.title).toBe('Task B (Latest)')

    // Now stale task-a resolves late — must NOT overwrite task-b!
    resolveTaskA(makeTask('task-a', { title: 'Task A (Stale)' }))
    await flushPromises()
    expect(ws.task.value?.id).toBe('task-b')
    expect(ws.task.value?.title).toBe('Task B (Latest)')
    wrapper.unmount()
  })

  it('resets model_provider and model_name to null when selecting default ("")', async () => {
    const initial = makeTask('task-a', {
      model_provider: 'deepseek',
      model_name: 'deepseek-chat',
    })
    const reset = makeTask('task-a', {
      model_provider: null,
      model_name: null,
    })
    mockApi.getTask.mockResolvedValue(initial)
    mockApi.updateTask.mockResolvedValue(reset)

    const { wrapper, ws } = mountWorkspace()
    await flushPromises()
    expect(ws.selectedModel.value).toBe('deepseek::deepseek-chat')

    ws.selectedModel.value = ''
    await ws.changeModel()

    expect(mockApi.updateTask).toHaveBeenCalledWith('task-a', {
      model_provider: null,
      model_name: null,
    })
    expect(ws.task.value?.model_provider).toBeNull()
    expect(ws.task.value?.model_name).toBeNull()
    wrapper.unmount()
  })
})
