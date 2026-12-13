<script setup lang="ts">
import { computed } from 'vue'

import type { IndexJob } from '@/api/types'

const props = defineProps<{
  indexJob: IndexJob | null
  indexBusy: boolean
  indexError: string | null
}>()

const emit = defineEmits<{
  start: []
  cancel: []
  retry: []
}>()

const isActive = computed(
  () => props.indexJob?.status === 'pending' || props.indexJob?.status === 'running',
)
const hasPageStats = computed(() => (props.indexJob?.total_pages ?? 0) > 0)

function stageText(job: IndexJob): string {
  switch (job.stage) {
    case 'queued':
      return '排队中'
    case 'prepare_pages':
      return '准备页面'
    case 'normalize':
      return '读取文本'
    case 'chunk':
      return '结构化分块'
    case 'embed':
      return '生成向量'
    case 'done':
      return '已完成'
    default:
      return '处理中'
  }
}
</script>

<template>
  <section class="kb-card">
    <header class="card-head">
      <div class="card-head__text">
        <h3 class="card-title">文件总览</h3>
      </div>
      <div class="card-actions">
        <template v-if="!indexJob">
          <button
            type="button"
            class="btn btn--primary btn--sm"
            :disabled="indexBusy"
            @click="emit('start')"
          >
            {{ indexBusy ? '启动中…' : '建立索引' }}
          </button>
        </template>
        <template v-else-if="isActive">
          <button
            type="button"
            class="btn btn--ghost btn--sm"
            :disabled="indexBusy"
            @click="emit('cancel')"
          >
            取消
          </button>
        </template>
        <template v-else-if="indexJob.status === 'completed'">
          <button
            type="button"
            class="btn btn--ghost btn--sm"
            :disabled="indexBusy"
            @click="emit('start')"
          >
            重建索引
          </button>
        </template>
        <template v-else>
          <button
            v-if="indexJob.retryable"
            type="button"
            class="btn btn--primary btn--sm"
            :disabled="indexBusy"
            @click="emit('retry')"
          >
            重试
          </button>
          <button
            type="button"
            class="btn btn--ghost btn--sm"
            :disabled="indexBusy"
            @click="emit('start')"
          >
            重建索引
          </button>
        </template>
      </div>
    </header>

    <p v-if="!indexJob" class="kb-empty">尚未建立知识库索引。</p>

    <div v-else-if="isActive" class="kb-running">
      <div class="kb-running__row">
        <span class="kb-stage">{{ stageText(indexJob) }}</span>
        <span v-if="indexJob.total_pages > 0" class="kb-metric">
          第 {{ indexJob.current_page ?? Math.min(indexJob.processed_pages + 1, indexJob.total_pages) }}/{{ indexJob.total_pages }} 页
        </span>
        <span v-if="indexJob.total_chunks > 0" class="kb-metric">
          切片 {{ indexJob.processed_chunks }}/{{ indexJob.total_chunks }}
        </span>
      </div>
      <div v-if="indexJob.total_pages > 0" class="kb-running__row kb-running__row--muted">
        <span>文本页 {{ indexJob.native_pages }}</span>
        <span>OCR 页 {{ indexJob.ocr_pages }}</span>
        <span v-if="indexJob.failed_pages">失败 {{ indexJob.failed_pages }}</span>
        <span v-if="indexJob.current_route">
          当前：{{ indexJob.current_route === 'ocr' ? 'OCR' : '文本层' }}
        </span>
      </div>
    </div>

    <div v-else-if="indexJob.status === 'completed'" class="overview-stats">
      <div v-if="hasPageStats" class="overview-pages">
        <div class="overview-stat overview-stat--total">
          <strong>{{ indexJob.total_pages }}</strong>
          <span>总页数</span>
        </div>
        <span class="overview-op">=</span>
        <div class="overview-stat">
          <strong>{{ indexJob.native_pages }}</strong>
          <span>文本页</span>
        </div>
        <span class="overview-op">+</span>
        <div class="overview-stat">
          <strong>{{ indexJob.ocr_pages }}</strong>
          <span>OCR 页</span>
        </div>
      </div>
      <span v-if="hasPageStats" class="overview-divider" aria-hidden="true" />
      <div class="overview-stat overview-stat--chunks">
        <strong>{{ indexJob.total_chunks }}</strong>
        <span>切片</span>
      </div>
      <div v-if="indexJob.failed_pages" class="overview-stat overview-stat--warn">
        <strong>{{ indexJob.failed_pages }}</strong>
        <span>失败页</span>
      </div>
    </div>

    <div v-else class="kb-error">
      <p>
        索引{{ indexJob.status === 'cancelled' ? '已取消' : '失败' }}：{{ indexJob.error || '未知错误' }}
      </p>
      <p v-if="indexJob.retry_hint" class="kb-error__hint">{{ indexJob.retry_hint }}</p>
    </div>
    <p v-if="indexError" class="kb-error__hint">{{ indexError }}</p>
  </section>
</template>

<style scoped>
.kb-card {
  margin-top: 12px;
  padding: 14px;
  border: 1px solid var(--border);
  border-radius: 12px;
  background: var(--bg-subtle);
}

.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.card-head__text {
  min-width: 0;
}

.card-title {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  letter-spacing: 0.01em;
  color: var(--text);
}

.card-actions {
  display: flex;
  flex-shrink: 0;
  align-items: center;
  gap: 8px;
}

.kb-empty {
  margin: 12px 0 0;
  font-size: 13px;
  color: var(--text-muted);
}

.kb-running {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 12px;
}

.kb-running__row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 14px;
  font-size: 13px;
  color: var(--text-secondary);
}

.kb-running__row--muted {
  font-size: 13px;
  color: var(--text-muted);
}

.kb-stage {
  font-weight: 600;
  color: var(--accent);
}

.kb-metric {
  font-size: 13px;
  color: var(--text-muted);
}

.kb-error {
  margin-top: 12px;
  font-size: 13px;
  line-height: 1.6;
  color: #ff9b9b;
}

.kb-error p {
  margin: 0 0 4px;
}

.kb-error__hint {
  margin: 8px 0 0;
  font-size: 13px;
  line-height: 1.6;
  color: var(--text-muted);
}

.overview-stats {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-top: 14px;
}

.overview-pages {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 6px;
  border: 1px solid var(--border);
  border-radius: 12px;
  background: var(--bg-raised);
}

.overview-stat {
  min-width: 66px;
  padding: 8px 12px;
  border-radius: 8px;
  text-align: center;
}

.overview-stat strong {
  display: block;
  font-size: 20px;
  font-variant-numeric: tabular-nums;
  color: var(--text);
}

.overview-stat span {
  font-size: 12px;
  color: var(--text-muted);
}

.overview-stat--total {
  background: var(--bg-subtle);
}

.overview-stat--total strong {
  font-size: 24px;
}

.overview-stat--chunks {
  border: 1px solid var(--border);
  background: var(--bg-raised);
}

.overview-stat--warn strong {
  color: #ffb86b;
}

.overview-op {
  font-size: 14px;
  color: var(--text-faint);
}

.overview-divider {
  width: 1px;
  height: 44px;
  background: var(--border);
}
</style>
