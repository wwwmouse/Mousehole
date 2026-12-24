<script setup lang="ts">
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import type { DiagnosticCheckItem, SystemDiagnostics } from '@/api/types'

defineProps<{
  diagnostics: SystemDiagnostics | null
  running: boolean
}>()

const emit = defineEmits<{
  run: []
}>()

function statusTone(
  status: DiagnosticCheckItem['status'],
): 'success' | 'danger' | 'accent' | 'neutral' {
  if (status === 'ok') return 'success'
  if (status === 'error') return 'danger'
  if (status === 'warning') return 'accent'
  return 'neutral'
}
</script>

<template>
  <section class="settings-section">
    <div class="section-intro">
      <h2 class="section-title">系统健康检查</h2>
      <p class="section-desc">一键探测数据库、默认模型、Embedding、OCR 与 MCP 连接器的可达性与延迟。</p>
    </div>

    <div class="section-actions">
      <UiButton variant="primary" size="sm" :loading="running" @click="emit('run')">
        立即检测
      </UiButton>
    </div>

    <UiSkeleton v-if="running && !diagnostics" variant="list" :rows="4" />

    <div v-else-if="diagnostics" class="provider-list">
      <div v-for="item in diagnostics.checks" :key="item.key" class="provider-block">
        <div class="provider-block__head">
          <div class="provider-block__title">
            <strong>{{ item.label }}</strong>
            <UiBadge :tone="statusTone(item.status)">
              {{ item.status }}
            </UiBadge>
          </div>
          <span class="num section-desc">{{ item.latency_ms }} ms</span>
        </div>
        <p class="section-desc diag-msg">{{ item.message }}</p>
      </div>
    </div>
  </section>
</template>

<style scoped>
.settings-section {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.section-intro {
  padding-bottom: 12px;
  border-bottom: 1px solid var(--rule);
}

.section-title {
  margin: 0;
  font-size: var(--text-lg);
}

.section-desc {
  margin: 4px 0 0;
  font-size: var(--text-sm);
  color: var(--text-muted);
}

.section-actions {
  display: flex;
  gap: 8px;
}

.provider-list {
  display: flex;
  flex-direction: column;
}

.provider-block {
  padding: 16px 0;
  border-bottom: 1px solid var(--rule);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.provider-block:first-child {
  padding-top: 0;
}

.provider-block__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.provider-block__title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--text-base);
}

.diag-msg {
  margin: 0;
}
</style>
