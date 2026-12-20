// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import ChatMessageList from '@/components/chat/ChatMessageList.vue'
import type { ChatMessage } from '@/api/types'
import type {
  ChatStreamBlock,
  ChatToolApproval,
  ChatToolEvent,
} from '@/composables/useChatStream'

function makeMessage(overrides: Partial<ChatMessage> = {}): ChatMessage {
  return {
    id: 'msg-1',
    conversation_id: 'conv-1',
    role: 'assistant',
    content: '已查到 [S1] 资料，参考 [文档](https://example.com)。',
    sequence: 1,
    usage: { total_tokens: 42 },
    metadata: {
      tools: [],
      citations: [
        {
          file_id: 'f1',
          filename: 'guide.pdf',
          page_no: 2,
          source_id: 'S1',
          chunk_id: 'c1',
          heading_path: '概述',
        },
      ],
      citation_status: 'grounded',
    },
    created_at: '2026-12-20T00:00:00Z',
    ...overrides,
  }
}

describe('ChatMessageList', () => {
  it('renders empty state when there are no messages and not sending', () => {
    const wrapper = mount(ChatMessageList, {
      props: {
        messages: [],
        loading: false,
        loadError: null,
        sending: false,
        elapsed: 0,
        thinking: false,
        streamText: '',
        toolEvents: [],
        contextDividerIndex: -1,
      },
    })
    expect(wrapper.text()).toContain('开始对话')
  })

  it('renders load error panel and emits retry when clicked', async () => {
    const wrapper = mount(ChatMessageList, {
      props: {
        messages: [],
        loading: false,
        loadError: '网络超时',
        sending: false,
        elapsed: 0,
        thinking: false,
        streamText: '',
        toolEvents: [],
        contextDividerIndex: -1,
      },
    })
    expect(wrapper.text()).toContain('网络超时')
    await wrapper.find('button').trigger('click')
    expect(wrapper.emitted('retry')).toHaveLength(1)
  })

  it('renders assistant markdown links, context divider, and emits open-citation on chip click', async () => {
    const wrapper = mount(ChatMessageList, {
      props: {
        messages: [makeMessage()],
        loading: false,
        loadError: null,
        sending: false,
        elapsed: 0,
        thinking: false,
        streamText: '',
        toolEvents: [],
        contextDividerIndex: 0,
      },
    })
    expect(wrapper.find('.chat-context-divider').exists()).toBe(true)
    const link = wrapper.find('a.md-link')
    expect(link.attributes('href')).toBe('https://example.com')
    expect(link.attributes('target')).toBe('_blank')

    await wrapper.find('button.chip--citation').trigger('click')
    const emitted = wrapper.emitted('open-citation')
    expect(emitted).toHaveLength(1)
    expect(emitted![0][0]).toMatchObject({
      citation: { source_id: 'S1', filename: 'guide.pdf', page_no: 2 },
    })
  })

  it('renders interleaved streamBlocks in exact order and forwards resolve-approval', async () => {
    const toolEvents: ChatToolEvent[] = [
      {
        name: 'mcp__gh__create_issue',
        displayName: 'create_issue',
        serverName: 'GitHub',
        status: 'ok',
        summary: 'Issue #7 已创建',
        approval: 'approved',
      },
    ]
    const approvals: ChatToolApproval[] = [
      {
        approval_id: 'ap-9',
        name: 'mcp__gh__create_issue',
        display_name: 'create_issue',
        server_id: 'gh',
        raw_tool_name: 'create_issue',
        server_name: 'GitHub',
        arguments: { title: 'Test' },
        risk_level: 'write',
        expires_in: 60,
        status: 'pending',
        receivedAt: Date.now(),
      },
    ]
    const streamBlocks: ChatStreamBlock[] = [
      { kind: 'text', id: 't0', text: '过渡文本：准备发起请求' },
      { kind: 'approval', id: 'a0', approvalId: 'ap-9' },
      { kind: 'tool', id: 'tool0', toolIndex: 0 },
      { kind: 'text', id: 't1', text: '最终文本：已经完成' },
    ]
    const wrapper = mount(ChatMessageList, {
      props: {
        messages: [],
        loading: false,
        loadError: null,
        sending: true,
        elapsed: 3,
        thinking: false,
        streamText: '过渡文本：准备发起请求最终文本：已经完成',
        streamBlocks,
        toolEvents,
        approvals,
        contextDividerIndex: -1,
      },
    })
    const html = wrapper.find('.stream-blocks').html()
    expect(html.indexOf('过渡文本：准备发起请求')).toBeLessThan(html.indexOf('approval-card'))
    expect(html.indexOf('approval-card')).toBeLessThan(html.indexOf('Issue #7 已创建'))
    expect(html.indexOf('Issue #7 已创建')).toBeLessThan(html.indexOf('最终文本：已经完成'))

    const approveBtn = wrapper.find('.approval-card__actions button')
    await approveBtn.trigger('click')
    expect(wrapper.emitted('resolve-approval')).toEqual([['ap-9', true]])
  })

  it('falls back cleanly to legacy streaming layout when streamBlocks is omitted', () => {
    const wrapper = mount(ChatMessageList, {
      props: {
        messages: [],
        loading: false,
        loadError: null,
        sending: true,
        elapsed: 2,
        thinking: true,
        streamText: '流式正文',
        toolEvents: [{ name: 'read_task_files', status: 'running', summary: '' }],
        contextDividerIndex: -1,
      },
    })
    expect(wrapper.find('.work-log').exists()).toBe(true)
    expect(wrapper.find('.stream-blocks').exists()).toBe(false)
    expect(wrapper.text()).toContain('流式正文')
  })
})
