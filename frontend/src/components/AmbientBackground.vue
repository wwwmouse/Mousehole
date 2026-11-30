<script setup lang="ts">
/**
 * Ambient sky: aurora blobs, technical grid, pointer torch and vignette.
 *
 * Everything here is decorative, pointer-transparent and painted below the UI
 * layer. It must never get `filter`, `opacity < 1` or `mix-blend-mode` on an
 * ancestor of glass panels, otherwise backdrop-filter silently dies.
 */
</script>

<template>
  <div class="sky" aria-hidden="true">
    <div class="sky__aurora">
      <span class="sky__blob sky__blob--indigo" />
      <span class="sky__blob sky__blob--cyan" />
      <span class="sky__blob sky__blob--magenta" />
    </div>
    <div class="sky__grid" />
    <div class="sky__torch" />
    <div class="sky__horizon" />
    <div class="sky__vignette" />
  </div>
</template>

<style scoped>
.sky {
  position: fixed;
  inset: 0;
  z-index: 0;
  overflow: hidden;
  pointer-events: none;
  isolation: isolate;
  background:
    radial-gradient(120% 70% at 50% -18%, rgba(79, 124, 255, 0.16), transparent 62%),
    linear-gradient(180deg, #070810 0%, #05060b 48%, #04050a 100%);
}

.sky__aurora {
  position: absolute;
  inset: 0;
  contain: strict;
}

.sky__blob {
  position: absolute;
  width: 58vmax;
  height: 58vmax;
  border-radius: 50%;
  filter: blur(72px);
  mix-blend-mode: screen;
  will-change: transform;
}

.sky__blob--indigo {
  top: -26vmax;
  left: -14vmax;
  background: radial-gradient(circle at 50% 50%, rgba(79, 124, 255, 0.62), transparent 62%);
  opacity: 0.55;
  animation: drift-a 68s ease-in-out infinite;
}

.sky__blob--cyan {
  right: -20vmax;
  top: 8vmax;
  background: radial-gradient(circle at 50% 50%, rgba(34, 211, 238, 0.5), transparent 62%);
  opacity: 0.45;
  animation: drift-b 94s ease-in-out infinite;
}

.sky__blob--magenta {
  left: 18vmax;
  bottom: -34vmax;
  width: 48vmax;
  height: 48vmax;
  background: radial-gradient(circle at 50% 50%, rgba(232, 121, 249, 0.42), transparent 64%);
  opacity: 0.4;
  animation: drift-c 126s ease-in-out infinite;
}

@keyframes drift-a {
  0%,
  100% {
    transform: translate3d(0, 0, 0) scale(1);
  }
  50% {
    transform: translate3d(7vmax, 6vmax, 0) scale(1.14);
  }
}

@keyframes drift-b {
  0%,
  100% {
    transform: translate3d(0, 0, 0) scale(1.06);
  }
  50% {
    transform: translate3d(-8vmax, 5vmax, 0) scale(0.94);
  }
}

@keyframes drift-c {
  0%,
  100% {
    transform: translate3d(0, 0, 0) scale(1);
  }
  50% {
    transform: translate3d(-6vmax, -7vmax, 0) scale(1.1);
  }
}

.sky__grid {
  position: absolute;
  inset: -10%;
  background-image:
    linear-gradient(to right, rgba(148, 178, 255, 0.055) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(148, 178, 255, 0.055) 1px, transparent 1px);
  background-size: 64px 64px;
  mask-image: radial-gradient(ellipse 70% 55% at 50% 0%, #000 0%, transparent 78%);
  -webkit-mask-image: radial-gradient(ellipse 70% 55% at 50% 0%, #000 0%, transparent 78%);
  transform: perspective(900px) rotateX(0deg);
}

/* cursor torch: position is intentionally NOT transitioned */
.sky__torch {
  position: absolute;
  inset: 0;
  background:
    radial-gradient(
      540px circle at var(--mx) var(--my),
      rgba(122, 162, 255, 0.2),
      rgba(122, 162, 255, 0.06) 42%,
      transparent 66%
    ),
    radial-gradient(
      180px circle at var(--mx) var(--my),
      rgba(110, 231, 255, 0.12),
      transparent 72%
    );
}

.sky__horizon {
  position: absolute;
  left: 50%;
  top: -32vmax;
  width: 120vmax;
  height: 60vmax;
  transform: translateX(-50%);
  background: radial-gradient(
    ellipse at 50% 50%,
    rgba(110, 160, 255, 0.13),
    transparent 60%
  );
  filter: blur(30px);
}

.sky__vignette {
  position: absolute;
  inset: 0;
  background:
    radial-gradient(130% 100% at 50% 0%, transparent 42%, rgba(2, 3, 8, 0.55) 100%),
    linear-gradient(180deg, transparent 70%, rgba(2, 3, 8, 0.5));
}

@media (prefers-reduced-motion: reduce) {
  .sky__blob {
    animation: none;
  }

  .sky__torch {
    background: none;
  }
}
</style>
