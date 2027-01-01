// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { Artifact, ArtifactSeries, ArtifactSeriesDetail } from '@/api/types'

const mockApi = vi.hoisted(() => ({
  listArtifactSeries: vi.fn(),
  getArtifactSeries: vi.fn(),
  createArtifactVersion: vi.fn(),
  setCurrentArtifact: vi.fn(),
  renameArtifactSeries: vi.fn(),
  deleteArtifact: vi.fn(),
  exportArtifactToLibrary: vi.fn(),
  rewriteArtifactSelection: vi.fn(),
  artifactDownloadUrl: vi.fn((id: string) => `/api/v1/artifacts/${id}/download`),
}))

vi.mock('@/api/endpoints', () => mockApi)

import TaskArtifacts from '@/components/TaskArtifacts.vue'

function makeArtifact(overrides: Partial<Artifact> = {}): Artifact {
  return {
    id: 'art-1',
    series_id: 'series-1',
    title: '架构评审',
    content_type: 'text/markdown',
    content: '# 架构评审\n\n第一版正文\n第二行',
    storage_key: null,
    version: 1,
    source_type: 'chat',
    source_message_id: 'msg-origin-1',
    created_at: '2026-12-20T00:00:00Z',
    ...overrides,
  }
}

function makeSeries(overrides: Partial<ArtifactSeries> = {}): ArtifactSeries {
  return {
    id: 'series-1',
    task_id: 'task-1',
    title: '架构评审',
    description: null,
    current_artifact_id: 'art-2',
    created_at: '2026-12-20T00:00:00Z',
    updated_at: '2026-12-20T00:01:00Z',
    ...overrides,
  }
}

function makeDetail(currentId = 'art-2'): ArtifactSeriesDetail {
  return {
    ...makeSeries({ current_artifact_id: currentId }),
    artifacts: [
      makeArtifact({
        id: 'art-1',
        version: 1,
        content: '# 架构评审\n\n第一版正文\n第二行',
      }),
      makeArtifact({
        id: 'art-2',
        version: 2,
        content: '# 架构评审\n\n第二版正文\n第二行',
        source_message_id: 'msg-origin-2',
      }),
    ],
  }
}

function mountArtifacts() {
  const pinia = createPinia()
  setActivePinia(pinia)
  return mount(TaskArtifacts, {
    props: { taskId: 'task-1' },
    global: {
      plugins: [pinia],
      stubs: {
        UiTooltip: { props: ['content'], template: '<slot />' },
      },
    },
  })
}

beforeEach(() => {
  vi.clearAllMocks()
  mockApi.listArtifactSeries.mockResolvedValue([makeSeries()])
  mockApi.getArtifactSeries.mockResolvedValue(makeDetail())
})

describe('TaskArtifacts', () => {
  it('renders empty state when the task has no artifact series', async () => {
    mockApi.listArtifactSeries.mockResolvedValueOnce([])
    const wrapper = mountArtifacts()
    await flushPromises()
    expect(wrapper.text()).toContain('还没有成果')
  })

  it('loads versions, strips duplicate leading H1, and emits open-source-message', async () => {
    const wrapper = mountArtifacts()
    await flushPromises()
    expect(wrapper.findAll('.artifacts-version')).toHaveLength(2)
    expect(wrapper.find('.artifacts-preview__body h1').exists()).toBe(false)
    expect(wrapper.find('.artifacts-preview__body').text()).toContain('第二版正文')

    await wrapper.find('.artifacts-source-link').trigger('click')
    expect(wrapper.emitted('open-source-message')).toEqual([['msg-origin-2']])
  })

  it('shows history banner when selecting an older version and calls setCurrentArtifact', async () => {
    mockApi.setCurrentArtifact.mockResolvedValueOnce(makeDetail('art-1'))
    const wrapper = mountArtifacts()
    await flushPromises()

    await wrapper.findAll('.artifacts-version')[0].trigger('click')
    await flushPromises()
    expect(wrapper.find('.history-banner').exists()).toBe(true)
    expect(wrapper.find('.history-banner').text()).toContain('正在查看历史版本 v1')

    await wrapper.find('.history-banner button').trigger('click')
    await flushPromises()
    expect(mockApi.setCurrentArtifact).toHaveBeenCalledWith('series-1', 'art-1')
  })

  it('switches to edit mode and saves a new version via createArtifactVersion', async () => {
    const v3 = makeArtifact({
      id: 'art-3',
      version: 3,
      content: '# 架构评审\n\n第三版正文',
    })
    mockApi.createArtifactVersion.mockResolvedValueOnce(v3)
    mockApi.getArtifactSeries
      .mockResolvedValueOnce(makeDetail())
      .mockResolvedValueOnce({
        ...makeSeries({ current_artifact_id: 'art-3' }),
        artifacts: [...makeDetail().artifacts, v3],
      })

    const wrapper = mountArtifacts()
    await flushPromises()

    const tabs = wrapper.findAll('.canvas-seg__btn')
    await tabs[1].trigger('click')
    const textarea = wrapper.find('.canvas-editor__textarea')
    await textarea.setValue('# 架构评审\n\n第三版正文')
    const saveBtn = wrapper.find('.canvas-editor__btns .btn--primary')
    expect(saveBtn.text()).toContain('保存为 v3')
    await saveBtn.trigger('click')
    await flushPromises()

    expect(mockApi.createArtifactVersion).toHaveBeenCalledWith('series-1', {
      title: '架构评审',
      content: '# 架构评审\n\n第三版正文',
      source_type: 'manual',
    })
  })

  it('switches to diff mode and renders added/removed line stats between versions', async () => {
    const wrapper = mountArtifacts()
    await flushPromises()

    const tabs = wrapper.findAll('.canvas-seg__btn')
    await tabs[2].trigger('click')
    expect(wrapper.find('.canvas-diff').exists()).toBe(true)
    expect(wrapper.find('.diff-stat--add').text()).toBe('+1')
    expect(wrapper.find('.diff-stat--del').text()).toBe('-1')
    expect(wrapper.find('.diff-lines').text()).toContain('第二版正文')
  })

  it('exports current artifact directly to Library from the header icon button', async () => {
    mockApi.exportArtifactToLibrary.mockResolvedValueOnce({
      id: 'file-1',
      filename: '架构评审.md',
    })
    const wrapper = mountArtifacts()
    await flushPromises()

    const saveBtn = wrapper.find('button[aria-label="存入资料库"]')
    expect(saveBtn.exists()).toBe(true)
    await saveBtn.trigger('click')
    await flushPromises()

    expect(mockApi.exportArtifactToLibrary).toHaveBeenCalledWith('art-2')
  })

  it('preserves unsaved editDraft when refreshKey updates while in edit mode', async () => {
    const wrapper = mountArtifacts()
    await flushPromises()

    const tabs = wrapper.findAll('.canvas-seg__btn')
    await tabs[1].trigger('click')
    const textarea = wrapper.find('.canvas-editor__textarea')
    await textarea.setValue('# 架构评审\n\n未保存的本地草稿')

    await wrapper.setProps({ refreshKey: 1 })
    await flushPromises()

    expect(wrapper.find('.canvas-editor__textarea').exists()).toBe(true)
    expect((wrapper.find('.canvas-editor__textarea').element as HTMLTextAreaElement).value).toBe(
      '# 架构评审\n\n未保存的本地草稿',
    )
  })
})
