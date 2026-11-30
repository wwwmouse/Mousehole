<script setup lang="ts">
import AmbientBackground from '@/components/AmbientBackground.vue'
import AppShell from '@/components/AppShell.vue'
import ToastStack from '@/components/ToastStack.vue'
import { usePointerLight } from '@/composables/usePointerLight'

// ambient light follows the pointer for the whole session
usePointerLight()
</script>

<template>
  <AmbientBackground />

  <div class="app-layer">
    <AppShell>
      <RouterView />
    </AppShell>
  </div>

  <ToastStack />

  <div class="noise" aria-hidden="true" />
</template>

<style>
.app-layer {
  position: relative;
  z-index: 1;
}

/* film grain: sits above the UI, never an ancestor of glass surfaces */
.noise {
  position: fixed;
  inset: 0;
  z-index: 400;
  pointer-events: none;
  opacity: 0.032;
  mix-blend-mode: overlay;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='180' height='180'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='180' height='180' filter='url(%23n)'/%3E%3C/svg%3E");
  background-size: 180px 180px;
}

@media (prefers-reduced-motion: reduce) {
  .noise {
    opacity: 0.022;
  }
}
</style>
