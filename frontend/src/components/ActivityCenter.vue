<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import AppIcon from '@/components/AppIcon.vue'
import UiTooltip from '@/components/ui/UiTooltip.vue'
import { listFiles } from '@/api/endpoints'
import type { IndexJob } from '@/api/types'
import { indexStatusLabel, useKnowledgeStore } from '@/stores/knowledge'

const router = useRouter()
const knowledge = useKnowledgeStore()

const open = ref(false)
const rootRef = ref<HTMLElement | null>(null)
const fileNames = ref<Record<string, string>>({})

async function loadFileNames(): Promise<void> {
  if (!knowledge.jobs.length) return
  try {
    const files = await listFiles()
    const next: Record<string, string> = {}
    for (const file of files) next[file.id] = file.filename
    fileNames.value = next
  } catch {
    // ignore; fallback to short ID
  }
}

function retryRefresh(): void {
  void knowledge.refresh().then(() => {
    if (knowledge.hasActive) {
      knowledge.startPolling()
      void loadFileNames()
    }
  })
}

function toggle(): void {
  open.value = !open.value
  if (open.value) {
    retryRefresh()
  }
}

function filename(job: IndexJob): string {
  return fileNames.value[job.file_id] ?? `文件 ${job.file_id.slice(0, 8)}`
}

function progressSummary(job: IndexJob): string {
  const parts: string[] = []
  if (job.total_pages > 0) {
    const cur = job.current_page ?? Math.min(job.processed_pages + 1, job.total_pages)
    parts.push(`第 ${cur}/${job.total_pages} 页`)
  }
  if (job.total_chunks > 0) {
    parts.push(`切片 ${job.processed_chunks}/${job.total_chunks}`)
  }
  return parts.join(' · ')
}

function progressPercent(job: IndexJob): number {
  if (job.total_chunks > 0) {
    return Math.min(100, Math.round((job.processed_chunks / job.total_chunks) * 100))
  }
  if (job.total_pages > 0) {
    return Math.min(100, Math.round((job.processed_pages / job.total_pages) * 100))
  }
  return 18
}

function goLibrary(): void {
  open.value = false
  void router.push('/library')
}

function onPointerDown(event: PointerEvent): void {
  if (!open.value) return
  const target = event.target as Node | null
  if (target && rootRef.value?.contains(target)) return
  open.value = false
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape' && open.value) open.value = false
}

onMounted(() => {
  void knowledge.refresh().then(() => {
    if (knowledge.hasActive) knowledge.startPolling()
  })
  document.addEventListener('pointerdown', onPointerDown)
  document.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onPointerDown)
  document.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <div ref="rootRef" class="activity">
    <UiTooltip content="后台任务中心" side="bottom" :disabled="open">
      <button
        type="button"
        class="activity__trigger"
        :class="{ 'activity__trigger--active': knowledge.hasActive }"
        :aria-expanded="open"
        aria-haspopup="dialog"
        aria-label="后台任务中心"
        @click="toggle"
      >
        <AppIcon name="activity" :size="14" />
        <span v-if="knowledge.hasActive" class="activity__count num">
          {{ knowledge.activeCount }}
        </span>
      </button>
    </UiTooltip>

    <Transition name="pop">
      <div v-if="open" class="activity__popover" role="dialog" aria-label="后台任务中心">
        <header class="activity__head">
          <span class="activity__title">后台任务中心</span>
          <span class="activity__badge num">{{ knowledge.activeCount }} 运行中</span>
        </header>

        <div v-if="knowledge.error" class="activity__error" role="alert">
          <div class="activity__error-head">
            <AppIcon name="alert" :size="15" class="activity__error-icon" />
            <span>后台任务状态获取失败</span>
          </div>
          <p class="activity__error-msg">{{ knowledge.error }}</p>
          <button type="button" class="btn btn--ghost btn--sm" @click="retryRefresh">
            重试
          </button>
        </div>

        <div v-else-if="!knowledge.hasActive" class="activity__empty">
          <AppIcon name="cpu" :size="18" class="activity__empty-icon" />
          <span>当前没有正在进行的索引或后台任务。</span>
        </div>

        <ul v-else class="activity__list">
          <li v-for="job in knowledge.jobs" :key="job.id" class="activity__item">
            <div class="activity__row">
              <span class="activity__name" :title="filename(job)">{{ filename(job) }}</span>
              <span class="activity__status">{{ indexStatusLabel(job) }}</span>
            </div>
            <div class="activity__track">
              <span class="activity__fill" :style="{ width: `${progressPercent(job)}%` }" />
            </div>
            <div v-if="progressSummary(job)" class="activity__meta num">
              {{ progressSummary(job) }}
            </div>
            <div class="activity__actions">
              <button
                v-if="job.status === 'failed' && job.retryable"
                type="button"
                class="btn btn--ghost btn--sm"
                @click="knowledge.retry(job)"
              >
                重试
              </button>
              <button
                v-if="job.status === 'pending' || job.status === 'running'"
                type="button"
                class="btn btn--ghost btn--sm"
                @click="knowledge.cancel(job)"
              >
                取消
              </button>
            </div>
          </li>
        </ul>

        <footer class="activity__foot">
          <button type="button" class="activity__link" @click="goLibrary">
            前往资料库查看全部文件
            <AppIcon name="chevron-right" :size="13" />
          </button>
        </footer>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.activity {
  position: relative;
}

.activity__trigger {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  min-width: 32px;
  height: 32px;
  padding: 0 9px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-pill);
  background: var(--bg-paper);
  color: var(--text-secondary);
  font-size: var(--text-xs);
  cursor: pointer;
  box-shadow: var(--shadow-xs);
  transition:
    border-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft),
    background-color var(--dur-1) var(--ease-soft);
}

.activity__trigger:hover {
  border-color: var(--rule-hi);
  color: var(--text);
}

.activity__trigger--active {
  border-color: var(--accent-border);
  background: var(--accent-soft);
  color: var(--accent);
}

.activity__count {
  font-weight: 600;
}

.activity__popover {
  position: absolute;
  right: 0;
  top: calc(100% + 10px);
  width: 332px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-lg);
  background: var(--bg-elevated);
  box-shadow: var(--shadow-lg), var(--surface-edge);
  z-index: var(--z-popover);
  overflow: hidden;
}

.activity__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 14px;
  border-bottom: 1px solid var(--rule);
}

.activity__title {
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--text);
}

.activity__badge {
  font-size: var(--text-xs);
  color: var(--accent);
  font-weight: 500;
}

.activity__empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 28px 16px;
  text-align: center;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.activity__empty-icon {
  color: var(--text-faint);
}

.activity__error {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 20px 16px;
  text-align: center;
}

.activity__error-head {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--danger);
}

.activity__error-icon {
  color: var(--danger);
}

.activity__error-msg {
  margin: 0;
  font-size: var(--text-xs);
  line-height: 1.5;
  color: var(--text-muted);
  overflow-wrap: anywhere;
}

.activity__list {
  list-style: none;
  margin: 0;
  padding: 8px;
  max-height: 300px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.activity__item {
  padding: 10px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--bg-subtle);
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.activity__row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.activity__name {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.activity__status {
  font-size: 11px;
  color: var(--accent);
  white-space: nowrap;
}

.activity__track {
  height: 4px;
  border-radius: 99px;
  background: var(--rule);
  overflow: hidden;
}

.activity__fill {
  display: block;
  height: 100%;
  border-radius: 99px;
  background: linear-gradient(90deg, var(--accent), var(--tone-violet));
  transition: width 300ms var(--ease-out);
}

.activity__meta {
  font-size: 11px;
  color: var(--text-muted);
}

.activity__actions {
  display: flex;
  justify-content: flex-end;
  gap: 4px;
}

.activity__foot {
  padding: 8px 10px;
  border-top: 1px solid var(--rule);
  background: var(--bg-subtle);
}

.activity__link {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  padding: 6px 8px;
  border: 0;
  border-radius: var(--radius-xs);
  background: transparent;
  color: var(--text-secondary);
  font-size: var(--text-xs);
  font-weight: 500;
  cursor: pointer;
}

.activity__link:hover {
  background: var(--bg-hover);
  color: var(--text);
}
</style>
