import type { Directive } from 'vue'

/**
 * v-reveal — one-shot entrance animation driven by IntersectionObserver.
 * Usage: <section v-reveal> or <section v-reveal="2"> (stagger index).
 */
let observer: IntersectionObserver | null = null
const pending = new Set<HTMLElement>()
let failsafe = 0

/**
 * Safety net: if an element never intersects (screenshot capture, hidden
 * container, huge viewport), reveal it anyway so content is never invisible.
 */
function ensureFailsafe(): void {
  if (failsafe) return
  failsafe = window.setTimeout(() => {
    failsafe = 0
    for (const el of pending) el.classList.add('is-in')
    pending.clear()
  }, 1200)
}

function getObserver(): IntersectionObserver {
  if (observer) return observer
  observer = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue
        entry.target.classList.add('is-in')
        pending.delete(entry.target as HTMLElement)
        observer?.unobserve(entry.target)
      }
    },
    { threshold: 0.01, rootMargin: '0px 0px 120px 0px' },
  )
  return observer
}

export const vReveal: Directive<HTMLElement, number | undefined> = {
  mounted(el, binding) {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    el.classList.add('reveal')
    if (typeof binding.value === 'number') el.style.setProperty('--i', String(binding.value))
    pending.add(el)
    getObserver().observe(el)
    ensureFailsafe()
  },
  unmounted(el) {
    pending.delete(el)
    observer?.unobserve(el)
  },
}
