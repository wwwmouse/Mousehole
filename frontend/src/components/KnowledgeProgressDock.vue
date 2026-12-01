<script setup lang="ts">
// 模块职责：Library 的知识库浮窗进度（常态隐藏，有任务时出现）。
// 展示：文件名、阶段、页码与 text/ocr 分流、切片进度、失败原因与重试建议。
import { computed, ref } from 'vue'

import { useKnowledgeStore, indexStatusLabel } from '@/stores/knowledge'
import type { FileItem, IndexJob } from '@/api/types'

const props = defineProps<{ files: FileItem[] }>()
const store = useKnowledgeStore()
const collapsed = ref(false)

const nameById = computed(() => {
  const map = new Map<string, string>()
  for (const file of props.files) map.set(file.id, file.filename)
  return map
})

function filename(job: IndexJob): string {
  return nameById.value.get(job.file_id) ?? '（文件已删除）'
}

function pageText(job: IndexJob): string {
  if (job.total_pages <= 0) return ''
  const current =
    job.current_page ?? Math.min(job.processed_pages + 1, job.total_pages)
  const failed = job.failed_pages ? ` · 失败 ${job.failed_pages}` : ''
  return `第 ${current}/${job.total_pages} 页 · 文本 ${job.native_pages} · OCR ${job.ocr_pages}${failed}`
}

function chunkText(job: IndexJob): string {
  if (job.total_chunks <= 0) return ''
  return `切片 ${job.processed_chunks}/${job.total_chunks}`
}

function routeText(job: IndexJob): string {
  if (job.status !== 'running') return ''
  if (job.current_route === 'ocr') return '当前页：OCR'
  if (job.current_route === 'text') return '当前页：文本层'
  return ''
}
</script>

<template>
  <aside
    v-if="store.hasActive"
    class="knowledge-dock"
    :class="{ 'knowledge-dock--collapsed': collapsed }"
    aria-live="polite"
  >
    <header class="knowledge-dock__head">
      <span class="knowledge-dock__title">
        知识库处理中 · {{ store.activeCount }}
      </span>
      <button
        type="button"
        class="knowledge-dock__toggle"
        @click="collapsed = !collapsed"
      >
        {{ collapsed ? '展开' : '收起' }}
      </button>
    </header>

    <ul v-if="!collapsed" class="knowledge-dock__list">
      <li v-for="job in store.jobs" :key="job.id" class="knowledge-dock__item">
        <div class="knowledge-dock__row">
          <span class="knowledge-dock__name" :title="filename(job)">
            {{ filename(job) }}
          </span>
          <span class="knowledge-dock__status">
            {{ indexStatusLabel(job) }}
          </span>
        </div>
        <div v-if="pageText(job)" class="knowledge-dock__meta">
          {{ pageText(job) }}
          <span v-if="routeText(job)"> · {{ routeText(job) }}</span>
        </div>
        <div v-if="chunkText(job)" class="knowledge-dock__meta">
          {{ chunkText(job) }}
        </div>
        <div v-if="job.status === 'failed'" class="knowledge-dock__error">
          {{ job.error || '处理失败' }}
          <span v-if="job.retry_hint" class="knowledge-dock__hint">
            {{ job.retry_hint }}
          </span>
        </div>
        <div
          v-if="job.status === 'failed' || job.status === 'pending' || job.status === 'running'"
          class="knowledge-dock__actions"
        >
          <button
            v-if="job.status === 'failed' && job.retryable"
            type="button"
            class="btn btn--ghost btn--sm"
            @click="store.retry(job)"
          >
            重试
          </button>
          <button
            v-if="job.status === 'pending' || job.status === 'running'"
            type="button"
            class="btn btn--ghost btn--sm"
            @click="store.cancel(job)"
          >
            取消
          </button>
        </div>
      </li>
    </ul>
  </aside>
</template>

<style scoped>
/* 浮窗：常态不可见（无任务时 v-if 不渲染），固定右下角。 */
.knowledge-dock {
  position: fixed;
  right: 24px;
  bottom: 24px;
  z-index: 120;
  width: 340px;
  max-height: 50vh;
  overflow: auto;
  padding: 12px 14px;
  border: 1px solid var(--border-strong);
  border-radius: 14px;
  background: var(--bg-raised);
  backdrop-filter: blur(18px);
  box-shadow: 0 18px 48px rgba(0, 0, 0, 0.45);
}

.knowledge-dock--collapsed {
  width: 220px;
  padding: 10px 12px;
}

.knowledge-dock__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.knowledge-dock__title {
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.02em;
  color: var(--text);
}

.knowledge-dock__toggle {
  border: 0;
  background: transparent;
  color: var(--text-muted);
  font-size: 12px;
  cursor: pointer;
}

.knowledge-dock__toggle:hover {
  color: var(--text);
}

.knowledge-dock__list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: 10px 0 0;
  padding: 0;
  list-style: none;
}

.knowledge-dock__item {
  padding: 10px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--bg-subtle);
}

.knowledge-dock__row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.knowledge-dock__name {
  overflow: hidden;
  font-size: 12.5px;
  color: var(--text);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.knowledge-dock__status {
  flex-shrink: 0;
  font-size: 11px;
  color: var(--accent);
}

.knowledge-dock__meta {
  margin-top: 4px;
  font-size: 11.5px;
  color: var(--text-muted);
}

.knowledge-dock__error {
  margin-top: 6px;
  font-size: 11.5px;
  line-height: 1.5;
  color: #ff9b9b;
}

.knowledge-dock__hint {
  display: block;
  color: var(--text-muted);
}

.knowledge-dock__actions {
  display: flex;
  gap: 6px;
  margin-top: 8px;
}
</style>
