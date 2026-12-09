<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'

/**
 * Pointer-driven 3D tilt card with a radial specular reflection.
 *
 * - follows the pointer (mouse hover or finger drag) inside the surface
 * - on release / leave the angles spring back to rest with a damped spring
 * - angles are written straight to CSS variables, so no per-frame Vue renders
 * - `prefers-reduced-motion` disables the effect entirely
 */
const props = withDefaults(
  defineProps<{
    max?: number
    scale?: number
    stiffness?: number
    damping?: number
    variant?: 'default' | 'hero'
  }>(),
  { max: 7.5, scale: 1.012, stiffness: 190, damping: 24, variant: 'default' },
)

const wrap = ref<HTMLElement | null>(null)
const surface = ref<HTMLElement | null>(null)

let frame = 0
let lastTime = 0
let targetX = 0
let targetY = 0
let angleX = 0
let angleY = 0
let velocityX = 0
let velocityY = 0
let active = false
let rect: DOMRect | null = null

const prefersReduced = () =>
  typeof window !== 'undefined' &&
  window.matchMedia('(prefers-reduced-motion: reduce)').matches

function write(): void {
  const el = surface.value
  if (!el) return
  el.style.setProperty('--tilt-x', `${angleX.toFixed(3)}deg`)
  el.style.setProperty('--tilt-y', `${angleY.toFixed(3)}deg`)
  el.style.setProperty('--tilt-scale', active ? String(props.scale) : '1')
}

function tick(now: number): void {
  const dt = Math.min(0.034, Math.max(0.001, (now - lastTime) / 1000))
  lastTime = now

  const accelX = -props.stiffness * (angleX - targetX) - props.damping * velocityX
  const accelY = -props.stiffness * (angleY - targetY) - props.damping * velocityY
  velocityX += accelX * dt
  velocityY += accelY * dt
  angleX += velocityX * dt
  angleY += velocityY * dt

  write()

  const settled =
    Math.abs(angleX - targetX) < 0.01 &&
    Math.abs(angleY - targetY) < 0.01 &&
    Math.abs(velocityX) < 0.05 &&
    Math.abs(velocityY) < 0.05

  if (settled) {
    angleX = targetX
    angleY = targetY
    velocityX = 0
    velocityY = 0
    write()
    frame = 0
    surface.value?.classList.remove('is-moving')
    return
  }
  frame = requestAnimationFrame(tick)
}

function ensureLoop(): void {
  if (frame) return
  lastTime = performance.now()
  surface.value?.classList.add('is-moving')
  frame = requestAnimationFrame(tick)
}

function pointFromEvent(event: PointerEvent): void {
  const el = surface.value
  if (!el) return
  if (!rect) rect = el.getBoundingClientRect()
  const x = (event.clientX - rect.left) / Math.max(1, rect.width)
  const y = (event.clientY - rect.top) / Math.max(1, rect.height)

  targetY = (x - 0.5) * 2 * props.max
  targetX = -(y - 0.5) * 2 * props.max

  el.style.setProperty('--shine-x', `${(x * 100).toFixed(2)}%`)
  el.style.setProperty('--shine-y', `${(y * 100).toFixed(2)}%`)
  el.style.setProperty('--shine-opacity', '1')
  ensureLoop()
}

function rest(): void {
  targetX = 0
  targetY = 0
  active = false
  rect = null
  surface.value?.style.setProperty('--shine-opacity', '0')
  ensureLoop()
}

function onEnter(event: PointerEvent): void {
  if (prefersReduced()) return
  active = true
  rect = surface.value?.getBoundingClientRect() ?? null
  pointFromEvent(event)
}

function onMove(event: PointerEvent): void {
  if (prefersReduced()) return
  pointFromEvent(event)
}

function onDown(): void {
  if (prefersReduced()) return
  // 按下瞬间冻结倾斜：否则卡片在按下/抬起之间继续移动，
  // 内部按钮的 pointerup 会落到别处，click 事件不触发（New Task 失灵）。
  if (frame) {
    cancelAnimationFrame(frame)
    frame = 0
  }
  surface.value?.classList.remove('is-moving')
  active = false
  rect = null
}

function onUp(): void {
  if (prefersReduced()) return
  rest()
}

let resizeObserver: ResizeObserver | null = null

function invalidateRect(): void {
  rect = null
}

onMounted(() => {
  const el = surface.value
  if (!el || prefersReduced()) return
  el.addEventListener('pointerenter', onEnter)
  el.addEventListener('pointermove', onMove)
  el.addEventListener('pointerdown', onDown)
  el.addEventListener('pointerup', onUp)
  el.addEventListener('pointercancel', onUp)
  el.addEventListener('pointerleave', onUp)
  window.addEventListener('scroll', invalidateRect, { passive: true, capture: true })
  window.addEventListener('resize', invalidateRect, { passive: true })
  resizeObserver = new ResizeObserver(invalidateRect)
  resizeObserver.observe(el)
})

onBeforeUnmount(() => {
  const el = surface.value
  if (el) {
    el.removeEventListener('pointerenter', onEnter)
    el.removeEventListener('pointermove', onMove)
    el.removeEventListener('pointerdown', onDown)
    el.removeEventListener('pointerup', onUp)
    el.removeEventListener('pointercancel', onUp)
    el.removeEventListener('pointerleave', onUp)
  }
  window.removeEventListener('scroll', invalidateRect, { capture: true })
  window.removeEventListener('resize', invalidateRect)
  resizeObserver?.disconnect()
  if (frame) cancelAnimationFrame(frame)
  frame = 0
})
</script>

<template>
  <div ref="wrap" class="tilt" :class="`tilt--${variant}`">
    <div ref="surface" class="tilt__surface">
      <span class="tilt__shine" aria-hidden="true" />
      <span class="tilt__edge" aria-hidden="true" />
      <div class="tilt__content">
        <slot />
      </div>
    </div>
  </div>
</template>

<style scoped>
.tilt {
  perspective: 1100px;
  min-width: 0;
}

.tilt__surface {
  --tilt-x: 0deg;
  --tilt-y: 0deg;
  --tilt-scale: 1;
  --shine-x: 50%;
  --shine-y: 0%;
  --shine-opacity: 0;
  position: relative;
  border: 1px solid rgba(255, 255, 255, 0.09);
  border-radius: var(--radius-xl);
  background: var(--glass-solid);
  box-shadow: var(--glass-depth);
  transform: rotateX(var(--tilt-x)) rotateY(var(--tilt-y)) scale(var(--tilt-scale));
  transform-style: preserve-3d;
  overflow: hidden;
  isolation: isolate;
  transition: box-shadow var(--dur-3) var(--ease-soft), border-color var(--dur-3) var(--ease-soft);
}

.tilt__surface.is-moving {
  will-change: transform;
}

.tilt--hero .tilt__surface {
  border-color: rgba(217, 164, 65, 0.2);
  background:
    radial-gradient(120% 140% at 8% 0%, rgba(217, 164, 65, 0.22), transparent 58%),
    radial-gradient(90% 120% at 100% 100%, rgba(217, 164, 65, 0.12), transparent 62%),
    linear-gradient(160deg, rgba(255, 255, 255, 0.07), rgba(255, 255, 255, 0.015)),
    rgba(8, 10, 18, 0.86);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.12),
    0 40px 90px -40px rgba(0, 0, 0, 1),
    0 0 60px -30px rgba(217, 164, 65, 0.85);
}

/* specular reflection that tracks the pointer */
.tilt__shine {
  position: absolute;
  inset: 0;
  z-index: 0;
  border-radius: inherit;
  pointer-events: none;
  opacity: var(--shine-opacity);
  background: radial-gradient(
    420px circle at var(--shine-x) var(--shine-y),
    rgba(255, 255, 255, 0.17),
    rgba(150, 190, 255, 0.11) 32%,
    rgba(120, 220, 255, 0.05) 52%,
    transparent 70%
  );
  transition: opacity var(--dur-3) var(--ease-soft);
}

/* thin light rim that shifts with the tilt */
.tilt__edge {
  position: absolute;
  inset: 0;
  z-index: 0;
  border-radius: inherit;
  pointer-events: none;
  background: linear-gradient(
    115deg,
    rgba(160, 200, 255, 0.5) 0%,
    transparent 24%,
    transparent 76%,
    rgba(230, 182, 89, 0.32) 100%
  );
  opacity: 0.5;
  mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
  -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
  mask-composite: exclude;
  -webkit-mask-composite: xor;
  padding: 1px;
}

.tilt__content {
  position: relative;
  z-index: 1;
  padding: 26px 28px;
}

@media (prefers-reduced-motion: reduce) {
  .tilt__surface {
    transform: none;
  }

  .tilt__shine {
    display: none;
  }

  .tilt__content {
    transform: none;
  }
}
</style>
