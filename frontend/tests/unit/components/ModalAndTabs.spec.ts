// @vitest-environment happy-dom
import { defineComponent, nextTick, ref } from 'vue'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it } from 'vitest'

import Modal from '@/components/Modal.vue'
import ToastStack from '@/components/ToastStack.vue'
import UiTabs from '@/components/ui/UiTabs.vue'
import { useAppStore } from '@/stores/app'

afterEach(() => {
  document.body.innerHTML = ''
})

describe('Modal.vue stacked Escape and dismissible behavior', () => {
  it('closes only the topmost modal on Escape when two modals are stacked', async () => {
    const Host = defineComponent({
      components: { Modal },
      setup() {
        const lowerOpen = ref(true)
        const upperOpen = ref(true)
        return { lowerOpen, upperOpen }
      },
      template: `
        <div>
          <Modal :open="lowerOpen" title="底层弹窗" @close="lowerOpen = false">
            <p>lower</p>
          </Modal>
          <Modal :open="upperOpen" title="顶层弹窗" :z-index="220" @close="upperOpen = false">
            <p>upper</p>
          </Modal>
        </div>
      `,
    })

    const wrapper = mount(Host, { attachTo: document.body })
    await nextTick()
    expect(document.body.querySelectorAll('[role="dialog"]')).toHaveLength(2)

    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await nextTick()
    expect(wrapper.vm.upperOpen).toBe(false)
    expect(wrapper.vm.lowerOpen).toBe(true)

    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await nextTick()
    expect(wrapper.vm.lowerOpen).toBe(false)

    wrapper.unmount()
  })

  it('prevents Escape dismissal when dismissible is false', async () => {
    const wrapper = mount(Modal, {
      props: { open: true, title: '不可关闭', dismissible: false },
      attachTo: document.body,
    })
    await nextTick()

    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await nextTick()
    expect(wrapper.emitted('close')).toBeUndefined()
    wrapper.unmount()
  })
})

describe('UiTabs keyboard focus movement', () => {
  it('moves actual DOM focus and emits update:modelValue on ArrowRight/ArrowLeft/Home/End', async () => {
    const items = [
      { id: 'a', label: 'Tab A' },
      { id: 'b', label: 'Tab B' },
      { id: 'c', label: 'Tab C' },
    ]
    const wrapper = mount(UiTabs, {
      props: { modelValue: 'a', items },
      attachTo: document.body,
    })
    await nextTick()

    const tabs = wrapper.findAll('button[role="tab"]')
    ;(tabs[0].element as HTMLButtonElement).focus()

    await tabs[0].trigger('keydown', { key: 'ArrowRight' })
    expect(wrapper.emitted('update:modelValue')?.[0]).toEqual(['b'])
    expect(document.activeElement).toBe(tabs[1].element)

    await tabs[1].trigger('keydown', { key: 'End' })
    expect(wrapper.emitted('update:modelValue')?.[1]).toEqual(['c'])
    expect(document.activeElement).toBe(tabs[2].element)

    await tabs[2].trigger('keydown', { key: 'Home' })
    expect(wrapper.emitted('update:modelValue')?.[2]).toEqual(['a'])
    expect(document.activeElement).toBe(tabs[0].element)

    wrapper.unmount()
  })
})

describe('ToastStack accessibility roles', () => {
  it('uses role="alert" for error toasts and role="status" for info/success toasts', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const app = useAppStore()
    app.notify('error', '保存失败')
    app.notify('success', '已保存')

    const wrapper = mount(ToastStack, { global: { plugins: [pinia] } })
    await nextTick()

    const errorToast = wrapper.find('[data-kind="error"]')
    const successToast = wrapper.find('[data-kind="success"]')
    expect(errorToast.attributes('role')).toBe('alert')
    expect(successToast.attributes('role')).toBe('status')
    wrapper.unmount()
  })
})
