// @vitest-environment happy-dom
import type { ObjectDirective } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { vReveal } from '@/directives/reveal'
import { vStagger } from '@/directives/stagger'

const revealDirective = vReveal as ObjectDirective<HTMLElement, number | undefined>
const staggerDirective = vStagger as ObjectDirective<HTMLElement, unknown>

const originalIO = globalThis.IntersectionObserver
const originalMatchMedia = window.matchMedia

class MockIntersectionObserver {
  observe = vi.fn()
  unobserve = vi.fn()
  disconnect = vi.fn()
}

beforeEach(() => {
  vi.useFakeTimers()
  window.matchMedia = vi.fn().mockReturnValue({ matches: false }) as unknown as typeof window.matchMedia
  globalThis.IntersectionObserver = MockIntersectionObserver as unknown as typeof IntersectionObserver
})

afterEach(() => {
  vi.useRealTimers()
  globalThis.IntersectionObserver = originalIO
  window.matchMedia = originalMatchMedia
})

describe('v-reveal and v-stagger failsafe reset across SPA navigations', () => {
  it('v-reveal triggers failsafe again on subsequent mounts after previous timeout fired', () => {
    const el1 = document.createElement('section')
    revealDirective.mounted?.(el1, { value: 1 } as never, null as never, null as never)
    expect(el1.classList.contains('reveal')).toBe(true)
    expect(el1.classList.contains('is-in')).toBe(false)

    vi.advanceTimersByTime(1200)
    expect(el1.classList.contains('is-in')).toBe(true)

    // Simulate navigating to a second route that mounts a new element.
    const el2 = document.createElement('section')
    revealDirective.mounted?.(el2, { value: 2 } as never, null as never, null as never)
    expect(el2.classList.contains('is-in')).toBe(false)

    vi.advanceTimersByTime(1200)
    expect(el2.classList.contains('is-in')).toBe(true)
  })

  it('v-stagger triggers failsafe again on subsequent mounts after previous timeout fired', () => {
    const ul1 = document.createElement('ul')
    ul1.appendChild(document.createElement('li'))
    staggerDirective.mounted?.(ul1, {} as never, null as never, null as never)
    expect(ul1.classList.contains('stagger-in')).toBe(false)

    vi.advanceTimersByTime(1400)
    expect(ul1.classList.contains('stagger-in')).toBe(true)

    const ul2 = document.createElement('ul')
    ul2.appendChild(document.createElement('li'))
    staggerDirective.mounted?.(ul2, {} as never, null as never, null as never)
    expect(ul2.classList.contains('stagger-in')).toBe(false)

    vi.advanceTimersByTime(1400)
    expect(ul2.classList.contains('stagger-in')).toBe(true)
  })
})
