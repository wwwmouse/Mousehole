<script setup lang="ts">
import AppIcon from '@/components/AppIcon.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiEmpty from '@/components/ui/UiEmpty.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import type { LibrarySearchItem, LibrarySearchResult } from '@/api/types'

defineProps<{
  results: LibrarySearchResult | null
  searching: boolean
  error: string | null
  creatingTask: boolean
}>()

const emit = defineEmits<{
  retry: []
  'open-hit': [hit: LibrarySearchItem]
  'create-task': []
}>()
</script>

<template>
  <UiSkeleton v-if="searching" variant="card" :rows="3" />

  <div v-else-if="error" class="panel panel--error">
    <AppIcon name="alert" :size="16" />
    <div>
      <p class="panel--error__title">全局检索失败</p>
      <p class="panel--error__desc">{{ error }}</p>
    </div>
    <UiButton variant="ghost" size="sm" @click="emit('retry')">重试</UiButton>
  </div>

  <div v-else-if="results" class="search-panel">
    <div class="search-panel__bar">
      <div class="search-panel__meta">
        <span>命中 <strong class="num">{{ results.total }}</strong> 个片段</span>
        <UiBadge :tone="results.mode === 'hybrid' ? 'success' : 'accent'">
          {{ results.mode === 'hybrid' ? '混合召回' : '词法降级' }}
        </UiBadge>
        <span v-if="results.degraded_reason" class="search-panel__reason">
          {{ results.degraded_reason }}
        </span>
      </div>
      <UiButton
        v-if="results.items.length"
        variant="primary"
        size="sm"
        :loading="creatingTask"
        @click="emit('create-task')"
      >
        带命中文件新建任务
      </UiButton>
    </div>

    <UiEmpty
      v-if="results.items.length === 0"
      icon="search"
      title="没有命中相关片段"
      description="请尝试换一个关键词，或确认资料已完成知识库索引。"
    />

    <div v-else class="search-panel__list">
      <article
        v-for="hit in results.items"
        :key="hit.chunk_id"
        class="search-hit"
        @click="emit('open-hit', hit)"
      >
        <div class="search-hit__top">
          <strong class="search-hit__name">{{ hit.filename }}</strong>
          <UiBadge tone="neutral" mono>
            p.{{ hit.page_start }}{{ hit.page_end > hit.page_start ? `-${hit.page_end}` : '' }}
          </UiBadge>
        </div>
        <p v-if="hit.heading_path" class="search-hit__path">
          {{ hit.heading_path }}
        </p>
        <p class="search-hit__snippet">{{ hit.snippet }}</p>
      </article>
    </div>
  </div>

  <UiEmpty
    v-else
    icon="search"
    title="免建任务，直接搜全部资料内容"
    description="输入关键词后按 Enter，即可跨文档定位原文页码与切片，并支持一键带命中文件开新任务。"
  />
</template>

<style scoped>
.search-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.search-panel__bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.search-panel__meta {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--text-sm);
  color: var(--text-muted);
}

.search-panel__reason {
  color: var(--text-secondary);
}

.search-panel__list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.search-hit {
  padding: 14px 16px;
  border: 1px solid var(--rule);
  border-radius: var(--radius);
  background: var(--bg-paper);
  cursor: pointer;
  transition:
    border-color var(--dur-1) var(--ease-soft),
    box-shadow var(--dur-1) var(--ease-soft);
}

.search-hit:hover {
  border-color: var(--accent-border);
  box-shadow: var(--shadow-sm);
}

.search-hit__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.search-hit__name {
  font-size: var(--text-sm);
  color: var(--text);
}

.search-hit__path {
  margin: 4px 0 0;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.search-hit__snippet {
  margin: 6px 0 0;
  font-size: var(--text-sm);
  line-height: 1.6;
  color: var(--text-secondary);
  white-space: pre-wrap;
}
</style>
