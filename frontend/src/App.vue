<script setup lang="ts">
import AmbientBackground from '@/components/AmbientBackground.vue'
import AppShell from '@/components/AppShell.vue'
import ToastStack from '@/components/ToastStack.vue'
</script>

<template>
  <AmbientBackground />

  <div class="app-layer">
    <AppShell>
      <RouterView v-slot="{ Component, route }">
        <Transition name="page" mode="out-in">
          <component :is="Component" :key="route.name === 'task' ? 'task-bench' : route.fullPath" />
        </Transition>
      </RouterView>
    </AppShell>
  </div>

  <ToastStack />
</template>

<style>
.app-layer {
  position: relative;
  z-index: 1;
}
</style>
