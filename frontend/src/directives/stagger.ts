import type { Directive } from 'vue'

/**
 * v-stagger — reveals direct children one after another when the container
 * enters the viewport. Each child gets a small index so the CSS can offset its
 * delay; the keyframe itself carries the subtle spring overshoot.
 *
 * Usage: <ul v-stagger> <li v-for=...> ... </li> </ul>
 */
let observer: IntersectionObserver | null = null
const pending = new Set<HTMLElement>()
let failsafe = 0

function reduced(): boolean {
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

function indexChildren(el: HTMLElement): void {
  const children = Array.from(el.children) as HTMLElement[]
  children.forEach((child, index) => {
    if (child.classList.contains('stagger-ignore')) return
    child.classList.add('stagger-item')
    child.style.setProperty('--i', String(Math.min(index, 14)))
  })
}

function ensureFailsafe(): void {
  if (failsafe) return
  failsafe = window.setTimeout(() => {
    failsafe = 0
    for (const el of pending) el.classList.add('stagger-in')
    pending.clear()
  }, 1400)
}

function getObserver(): IntersectionObserver {
  if (observer) return observer
  observer = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue
        entry.target.classList.add('stagger-in')
        pending.delete(entry.target as HTMLElement)
        observer?.unobserve(entry.target)
      }
    },
    { threshold: 0.05, rootMargin: '0px 0px -4% 0px' },
  )
  return observer
}

export const vStagger: Directive<HTMLElement, unknown> = {
  mounted(el) {
    if (reduced()) return
    el.classList.add('stagger')
    indexChildren(el)
    pending.add(el)
    getObserver().observe(el)
    ensureFailsafe()
  },
  updated(el) {
    if (reduced()) return
    indexChildren(el)
  },
  unmounted(el) {
    pending.delete(el)
    observer?.unobserve(el)
  },
}
