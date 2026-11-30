import { onBeforeUnmount, onMounted } from 'vue'

/**
 * Pointer light: keeps two CSS custom properties in sync with the cursor.
 *
 *  --mx / --my  viewport coordinates, consumed by the ambient sky layer
 *  --lx / --ly  coordinates local to the hovered [data-glow] element, consumed
 *               by the glass sheen so cards light up under the pointer
 *
 * One passive listener + one rAF per frame. Layout reads only happen when the
 * hovered element changes or the page scrolls, never per pointermove.
 */
export function usePointerLight(): void {
  let frame = 0
  let pointerX = 0
  let pointerY = 0
  let current: HTMLElement | null = null
  let currentRect: DOMRect | null = null

  const reduced = () =>
    typeof window !== 'undefined' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches

  function write(): void {
    frame = 0
    const root = document.documentElement
    root.style.setProperty('--mx', `${pointerX}px`)
    root.style.setProperty('--my', `${pointerY}px`)

    if (!current || !currentRect) return
    const x = ((pointerX - currentRect.left) / Math.max(1, currentRect.width)) * 100
    const y = ((pointerY - currentRect.top) / Math.max(1, currentRect.height)) * 100
    current.style.setProperty('--lx', `${x.toFixed(2)}%`)
    current.style.setProperty('--ly', `${y.toFixed(2)}%`)
  }

  function schedule(): void {
    if (!frame) frame = requestAnimationFrame(write)
  }

  function clearGlow(): void {
    if (!current) return
    current.style.removeProperty('--lx')
    current.style.removeProperty('--ly')
    current = null
    currentRect = null
  }

  function onMove(event: PointerEvent): void {
    pointerX = event.clientX
    pointerY = event.clientY

    const target = event.target as Element | null
    const host = target?.closest?.('[data-glow]') as HTMLElement | null
    if (host !== current) {
      clearGlow()
      current = host
      currentRect = host ? host.getBoundingClientRect() : null
    }
    schedule()
  }

  function onLeave(): void {
    clearGlow()
  }

  function onScroll(): void {
    if (current) currentRect = current.getBoundingClientRect()
  }

  onMounted(() => {
    if (reduced()) return
    window.addEventListener('pointermove', onMove, { passive: true })
    document.addEventListener('pointerleave', onLeave)
    window.addEventListener('scroll', onScroll, { passive: true, capture: true })
    window.addEventListener('resize', onScroll, { passive: true })
  })

  onBeforeUnmount(() => {
    window.removeEventListener('pointermove', onMove)
    document.removeEventListener('pointerleave', onLeave)
    window.removeEventListener('scroll', onScroll, { capture: true })
    window.removeEventListener('resize', onScroll)
    if (frame) cancelAnimationFrame(frame)
  })
}
