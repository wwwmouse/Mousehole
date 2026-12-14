<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import { useAppStore } from '@/stores/app'
import { useKnowledgeStore } from '@/stores/knowledge'

/**
 * Dual-register ambient studio backdrop:
 * - Uses component class binding for theme (never `:global(html[data-theme])`
 *   in scoped CSS, which Vue's compiler can mis-target onto `<html>`).
 * - Expressive drifting skylight mesh on Today / overview pages.
 * - Calm, low-distraction surface on Task reading workbench.
 * - Subtle top live sweep when AI streaming or local RAG/OCR jobs run.
 */
const route = useRoute()
const app = useAppStore()
const knowledge = useKnowledgeStore()

const isReadingMode = computed(() => route.name === 'task')
const isExpressive = computed(() => route.name === 'home')
const isDark = computed(() => app.theme === 'dark')
const isLive = computed(() => app.aiActivity || knowledge.hasActive)
</script>

<template>
  <div
    class="atelier-ambient"
    :class="{
      'atelier-ambient--dark': isDark,
      'atelier-ambient--expressive': isExpressive,
      'atelier-ambient--reading': isReadingMode,
      'atelier-ambient--live': isLive,
    }"
    aria-hidden="true"
  >
    <div class="atelier-ambient__orb atelier-ambient__orb--one" />
    <div class="atelier-ambient__orb atelier-ambient__orb--two" />
    <div class="atelier-ambient__orb atelier-ambient__orb--three" />
    <div class="atelier-ambient__grain" />
    <div class="atelier-ambient__live-beam" />
  </div>
</template>

<style scoped>
.atelier-ambient {
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  overflow: hidden;
  background: var(--bg);
  transition: background-color var(--dur-3) var(--ease-soft);
}

.atelier-ambient__orb {
  position: absolute;
  border-radius: 50%;
  filter: blur(88px);
  opacity: 0.45;
  will-change: transform, opacity;
  transition: opacity 600ms var(--ease-soft);
}

/* Light theme: airy daylight skylight wash */
.atelier-ambient__orb--one {
  top: -18%;
  left: 14%;
  width: 58vw;
  height: 46vh;
  background: radial-gradient(
    circle,
    rgba(37, 84, 255, 0.14),
    rgba(108, 71, 255, 0.05) 55%,
    transparent 74%
  );
  animation: drift-one 20s ease-in-out infinite alternate;
}

.atelier-ambient__orb--two {
  top: 2%;
  right: -10%;
  width: 48vw;
  height: 46vh;
  background: radial-gradient(
    circle,
    rgba(14, 138, 100, 0.11),
    rgba(11, 123, 148, 0.04) 55%,
    transparent 74%
  );
  animation: drift-two 24s ease-in-out infinite alternate;
}

.atelier-ambient__orb--three {
  bottom: -22%;
  left: 26%;
  width: 52vw;
  height: 40vh;
  background: radial-gradient(circle, rgba(108, 71, 255, 0.085), transparent 72%);
  animation: drift-three 28s ease-in-out infinite alternate;
}

/* Dark theme: luminous slate-blue & jade mist */
.atelier-ambient--dark .atelier-ambient__orb--one {
  background: radial-gradient(
    circle,
    rgba(104, 144, 255, 0.22),
    rgba(167, 139, 250, 0.08) 55%,
    transparent 74%
  );
}

.atelier-ambient--dark .atelier-ambient__orb--two {
  background: radial-gradient(
    circle,
    rgba(61, 209, 156, 0.14),
    rgba(73, 200, 224, 0.06) 55%,
    transparent 74%
  );
}

.atelier-ambient--dark .atelier-ambient__orb--three {
  background: radial-gradient(circle, rgba(167, 139, 250, 0.13), transparent 72%);
}

/* Expressive mode (Today welcome screen): richer living light */
.atelier-ambient--expressive .atelier-ambient__orb {
  opacity: 0.92;
}

/* Precision reading mode (Task workbench): ultra-calm, almost invisible */
.atelier-ambient--reading .atelier-ambient__orb {
  opacity: 0.16;
  animation-play-state: paused;
}

/* Subtle tactile paper grain */
.atelier-ambient__grain {
  position: absolute;
  inset: 0;
  opacity: 0.022;
  background-image: url("data:image/svg+xml,%3Csvg viewBox='0 0 200 200' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E");
  background-size: 180px 180px;
}

.atelier-ambient--dark .atelier-ambient__grain {
  opacity: 0.03;
}

/* Living top activity beam when AI / RAG / OCR is computing locally */
.atelier-ambient__live-beam {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 2px;
  opacity: 0;
  background: linear-gradient(
    90deg,
    transparent 0%,
    var(--accent) 28%,
    var(--tone-violet) 52%,
    var(--tone-emerald) 76%,
    transparent 100%
  );
  background-size: 200% 100%;
  transition: opacity 320ms var(--ease-soft);
}

.atelier-ambient--live .atelier-ambient__live-beam {
  opacity: 0.95;
  animation: live-sweep 2.4s linear infinite;
}

@keyframes drift-one {
  0% {
    transform: translate3d(0, 0, 0) scale(1);
  }
  100% {
    transform: translate3d(5%, 7%, 0) scale(1.1);
  }
}

@keyframes drift-two {
  0% {
    transform: translate3d(0, 0, 0) scale(1);
  }
  100% {
    transform: translate3d(-6%, 5%, 0) scale(1.12);
  }
}

@keyframes drift-three {
  0% {
    transform: translate3d(0, 0, 0) scale(1);
  }
  100% {
    transform: translate3d(5%, -5%, 0) scale(1.08);
  }
}

@keyframes live-sweep {
  0% {
    background-position: 200% 0;
  }
  100% {
    background-position: -200% 0;
  }
}

@media (prefers-reduced-motion: reduce) {
  .atelier-ambient__orb,
  .atelier-ambient__live-beam {
    animation: none !important;
  }
}
</style>
