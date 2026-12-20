// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'

import ToolApprovalCard from '@/components/chat/ToolApprovalCard.vue'
import type { ChatToolApproval } from '@/composables/useChatStream'

function makeApproval(overrides: Partial<ChatToolApproval> = {}): ChatToolApproval {
  return {
    approval_id: 'ap-1',
    name: 'mcp__gh__create_issue',
    display_name: 'create_issue',
    server_id: 'gh',
    server_name: 'GitHub',
    raw_tool_name: 'create_issue',
    arguments: { title: 'Bug report', labels: ['bug'] },
    risk_level: 'write',
    expires_in: 60,
    status: 'pending',
    reason: null,
    receivedAt: Date.now(),
    ...overrides,
  }
}

afterEach(() => {
  vi.useRealTimers()
})

describe('ToolApprovalCard', () => {
  it('renders pending metadata, risk badge, and parameter rows', () => {
    const wrapper = mount(ToolApprovalCard, {
      props: { approval: makeApproval() },
    })
    expect(wrapper.text()).toContain('请求执行外部工具')
    expect(wrapper.text()).toContain('写操作')
    expect(wrapper.text()).toContain('GitHub')
    expect(wrapper.text()).toContain('create_issue')
    expect(wrapper.text()).toContain('Bug report')
    expect(wrapper.find('.approval-raw pre').text()).toContain('"title": "Bug report"')
  })

  it('emits decide(approvalId, true) and decide(approvalId, false)', async () => {
    const wrapper = mount(ToolApprovalCard, {
      props: { approval: makeApproval({ approval_id: 'ap-emit' }) },
    })
    const buttons = wrapper.findAll('.approval-card__actions button')
    expect(buttons).toHaveLength(2)
    await buttons[0].trigger('click')
    await buttons[1].trigger('click')
    expect(wrapper.emitted('decide')).toEqual([
      ['ap-emit', true],
      ['ap-emit', false],
    ])
  })

  it('shows empty-arguments hint when arguments object is empty', () => {
    const wrapper = mount(ToolApprovalCard, {
      props: { approval: makeApproval({ arguments: {} }) },
    })
    expect(wrapper.text()).toContain('无参数调用')
  })

  it('maps destructive and unknown risk levels to appropriate badges', () => {
    const destructive = mount(ToolApprovalCard, {
      props: { approval: makeApproval({ risk_level: 'destructive' }) },
    })
    expect(destructive.text()).toContain('破坏性操作')

    const unknown = mount(ToolApprovalCard, {
      props: { approval: makeApproval({ risk_level: 'unknown' }) },
    })
    expect(unknown.text()).toContain('未标注风险')
  })

  it('updates remaining countdown and disables action buttons when busy', async () => {
    vi.useFakeTimers()
    const base = new Date('2026-12-20T00:00:00Z').getTime()
    vi.setSystemTime(base)
    const wrapper = mount(ToolApprovalCard, {
      props: {
        approval: makeApproval({ receivedAt: base, expires_in: 10 }),
        busy: true,
      },
    })
    expect(wrapper.find('.approval-card__timer').text()).toContain('剩余 10s')
    for (const btn of wrapper.findAll('.approval-card__actions button')) {
      expect(btn.attributes('disabled')).toBeDefined()
    }
    vi.advanceTimersByTime(3000)
    await wrapper.vm.$nextTick()
    expect(wrapper.find('.approval-card__timer').text()).toContain('剩余 7s')
  })

  it('hides actions and shows resolved status for approved/rejected/timeout states', () => {
    const approved = mount(ToolApprovalCard, {
      props: { approval: makeApproval({ status: 'approved' }) },
    })
    expect(approved.text()).toContain('已批准，正在执行')
    expect(approved.find('.approval-card__actions').exists()).toBe(false)

    const rejected = mount(ToolApprovalCard, {
      props: { approval: makeApproval({ status: 'rejected', reason: '无需创建' }) },
    })
    expect(rejected.text()).toContain('已拒绝：无需创建')

    const timeout = mount(ToolApprovalCard, {
      props: { approval: makeApproval({ status: 'timeout' }) },
    })
    expect(timeout.text()).toContain('审批已超时，未执行')
  })
})
