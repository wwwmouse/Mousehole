<script setup lang="ts">
import { computed } from 'vue'

import type { IndexJob } from '@/api/types'

const props = defineProps<{
  indexJob: IndexJob | null
  indexBusy: boolean
  indexError: string | null
  canReparse?: boolean
}>()

const emit = defineEmits<{
  start: []
  reparse: []
  cancel: []
  retry: []
}>()

const PIPELINE_STEPS = [
  { key: 'prepare_pages', label: '准备页面' },
  { key: 'normalize', label: '读取文本' },
  { key: 'chunk', label: '结构分块' },
  { key: 'embed', label: '生成向量' },
] as const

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
      return '结构分块'
    case 'embed':
      return '生成向量'
    case 'done':
      return '已完成'
    default:
      return '处理中'
  }
}

const statusTone = computed<'neutral' | 'active' | 'success' | 'danger' | 'cancelled'>(() => {
  const job = props.indexJob
  if (!job) return 'neutral'
  if (isActive.value) return 'active'
  if (job.status === 'completed') return 'success'
  if (job.status === 'cancelled') return 'cancelled'
  return 'danger'
})

const statusLabel = computed(() => {
  const job = props.indexJob
  if (!job) return '未建立'
  if (isActive.value) return stageText(job)
  if (job.status === 'completed') return '已就绪'
  if (job.status === 'cancelled') return '已取消'
  return '失败'
})

const activeStepIndex = computed(() => {
  const stage = props.indexJob?.stage
  if (!stage || stage === 'queued') return -1
  if (stage === 'done') return PIPELINE_STEPS.length
  return PIPELINE_STEPS.findIndex((step) => step.key === stage)
})

const progressPercent = computed<number | null>(() => {
  const job = props.indexJob
  if (!job || !isActive.value) return null
  if (job.stage === 'embed' || job.stage === 'chunk') {
    if (job.total_chunks > 0) {
      return Math.min(100, Math.max(4, Math.round((job.processed_chunks / job.total_chunks) * 100)))
    }
  }
  if (job.total_pages > 0) {
    return Math.min(100, Math.max(4, Math.round((job.processed_pages / job.total_pages) * 100)))
  }
  return null
})

function formatPct(part: number, total: number): number {
  if (total <= 0 || part <= 0) return 0
  return Math.round((part / total) * 100)
}

const nativePct = computed(() =>
  formatPct(props.indexJob?.native_pages ?? 0, props.indexJob?.total_pages ?? 0),
)
const ocrPct = computed(() =>
  formatPct(props.indexJob?.ocr_pages ?? 0, props.indexJob?.total_pages ?? 0),
)
const failedPct = computed(() =>
  formatPct(props.indexJob?.failed_pages ?? 0, props.indexJob?.total_pages ?? 0),
)

const avgChunksPerPage = computed(() => {
  const job = props.indexJob
  if (!job || !job.total_pages) return null
  return (job.total_chunks / job.total_pages).toFixed(1)
})
</script>

<template>
  <section class="kb-card">
    <header class="kb-head">
      <div class="kb-head__left">
        <h3 class="kb-title">知识库索引</h3>
        <span class="kb-status" :class="`kb-status--${statusTone}`">
          <span class="kb-status__dot" aria-hidden="true" />
          <span>{{ statusLabel }}</span>
        </span>
      </div>

      <div class="kb-actions">
        <template v-if="!indexJob">
          <button
            type="button"
            class="btn btn--primary btn--sm"
            :disabled="indexBusy"
            @click="emit('start')"
          >
            {{ indexBusy ? '启动中…' : '开始索引' }}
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
            v-if="canReparse && (indexJob.failed_pages ?? 0) > 0"
            type="button"
            class="btn btn--primary btn--sm"
            :disabled="indexBusy"
            title="重新解析全部 PDF 页面（含 OCR）并重建索引"
            @click="emit('reparse')"
          >
            重新解析并索引
          </button>
          <template v-else>
            <button
              v-if="canReparse"
              type="button"
              class="btn btn--ghost btn--sm"
              :disabled="indexBusy"
              title="重新解析全部 PDF 页面（含 OCR）并重建索引"
              @click="emit('reparse')"
            >
              重新解析
            </button>
            <button
              type="button"
              class="btn btn--ghost btn--sm"
              :disabled="indexBusy"
              title="复用已有页文本，仅重跑分块与向量"
              @click="emit('start')"
            >
              重建索引
            </button>
          </template>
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
            v-if="canReparse"
            type="button"
            class="btn btn--ghost btn--sm"
            :disabled="indexBusy"
            title="重新解析全部 PDF 页面（含 OCR）并重建索引"
            @click="emit('reparse')"
          >
            重新解析
          </button>
          <button
            v-else
            type="button"
            class="btn btn--ghost btn--sm"
            :disabled="indexBusy"
            title="复用已有页文本，仅重跑分块与向量"
            @click="emit('start')"
          >
            重建索引
          </button>
        </template>
      </div>
    </header>

    <p v-if="!indexJob" class="kb-empty">
      尚未建立索引。开始后会自动解析文档内容、结构化分块并生成检索向量。
    </p>

    <div v-else-if="isActive" class="kb-running">
      <ol class="kb-stepper" aria-label="索引阶段">
        <li
          v-for="(step, idx) in PIPELINE_STEPS"
          :key="step.key"
          class="kb-step"
          :class="{
            'kb-step--done': activeStepIndex > idx,
            'kb-step--active': activeStepIndex === idx,
          }"
        >
          <span class="kb-step__pip" aria-hidden="true" />
          <span class="kb-step__label">{{ step.label }}</span>
        </li>
      </ol>

      <div class="kb-progress" role="progressbar" :aria-valuenow="progressPercent ?? undefined">
        <div
          class="kb-progress__fill"
          :class="{ 'kb-progress__fill--indeterminate': progressPercent === null }"
          :style="progressPercent !== null ? { width: `${progressPercent}%` } : undefined"
        />
      </div>

      <div class="kb-running__telemetry num">
        <span v-if="indexJob.total_pages > 0">
          第 {{ indexJob.current_page ?? Math.min(indexJob.processed_pages + 1, indexJob.total_pages) }}/{{ indexJob.total_pages }} 页
        </span>
        <span v-if="indexJob.total_chunks > 0">
          切片 {{ indexJob.processed_chunks }}/{{ indexJob.total_chunks }}
        </span>
        <span v-if="indexJob.total_pages > 0 && indexJob.native_pages > 0">
          文本 {{ indexJob.native_pages }}
        </span>
        <span v-if="indexJob.total_pages > 0 && indexJob.ocr_pages > 0">
          OCR {{ indexJob.ocr_pages }}
        </span>
        <span v-if="indexJob.failed_pages" class="kb-running__warn">
          失败 {{ indexJob.failed_pages }}
        </span>
        <span v-if="indexJob.current_route" class="kb-running__route">
          {{ indexJob.current_route === 'ocr' ? 'OCR 识别中' : '文本层读取中' }}
        </span>
      </div>
    </div>

    <div
      v-else-if="indexJob.status === 'completed'"
      class="kb-telemetry"
      :class="{ 'kb-telemetry--solo': !hasPageStats }"
    >
      <div v-if="hasPageStats" class="kb-pages">
        <div class="kb-pages__top">
          <div class="kb-kpi">
            <strong class="kb-kpi__val num">{{ indexJob.total_pages }}</strong>
            <span class="kb-kpi__label">页解析构成</span>
          </div>

          <div class="kb-legend">
            <span class="kb-legend__item">
              <i class="kb-legend__dot kb-legend__dot--native" aria-hidden="true" />
              <span>文本层 <b class="num">{{ indexJob.native_pages }}</b></span>
              <span class="kb-legend__pct num">{{ nativePct }}%</span>
            </span>
            <span class="kb-legend__item">
              <i class="kb-legend__dot kb-legend__dot--ocr" aria-hidden="true" />
              <span>OCR <b class="num">{{ indexJob.ocr_pages }}</b></span>
              <span class="kb-legend__pct num">{{ ocrPct }}%</span>
            </span>
            <span v-if="indexJob.failed_pages" class="kb-legend__item kb-legend__item--warn">
              <i class="kb-legend__dot kb-legend__dot--fail" aria-hidden="true" />
              <span>失败 <b class="num">{{ indexJob.failed_pages }}</b></span>
            </span>
          </div>
        </div>

        <div class="kb-seg-bar" role="img" aria-label="文档页解析方式占比">
          <span
            v-if="indexJob.native_pages > 0"
            class="kb-seg kb-seg--native"
            :style="{ flexGrow: indexJob.native_pages }"
            :title="`文本层直接提取：${indexJob.native_pages} 页 (${nativePct}%)`"
          />
          <span
            v-if="indexJob.ocr_pages > 0"
            class="kb-seg kb-seg--ocr"
            :style="{ flexGrow: indexJob.ocr_pages }"
            :title="`OCR 识别提取：${indexJob.ocr_pages} 页 (${ocrPct}%)`"
          />
          <span
            v-if="indexJob.failed_pages > 0"
            class="kb-seg kb-seg--fail"
            :style="{ flexGrow: indexJob.failed_pages }"
            :title="`解析失败：${indexJob.failed_pages} 页 (${failedPct}%)`"
          />
        </div>
      </div>

      <div v-if="hasPageStats" class="kb-telemetry__sep" aria-hidden="true" />

      <div class="kb-chunks">
        <div class="kb-kpi">
          <strong class="kb-kpi__val num">{{ indexJob.total_chunks }}</strong>
          <span class="kb-kpi__label">检索切片</span>
        </div>
        <p class="kb-chunks__sub">
          <template v-if="avgChunksPerPage">
            平均 <span class="num">{{ avgChunksPerPage }}</span> 片/页 · 检索已就绪
          </template>
          <template v-else>
            已完成分块 · 检索已就绪
          </template>
        </p>
      </div>
    </div>

    <div
      v-else
      class="kb-notice"
      :class="indexJob.status === 'cancelled' ? 'kb-notice--muted' : 'kb-notice--error'"
    >
      <p class="kb-notice__title">
        索引{{ indexJob.status === 'cancelled' ? '已取消' : '失败' }}：{{ indexJob.error || '未知错误' }}
      </p>
      <p v-if="indexJob.retry_hint" class="kb-notice__hint">{{ indexJob.retry_hint }}</p>
    </div>

    <p v-if="indexError" class="kb-action-error">{{ indexError }}</p>
  </section>
</template>

<style scoped>
.kb-card {
  margin-top: 12px;
  padding: 14px 16px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-lg);
  background: var(--bg-subtle);
}

.kb-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.kb-head__left {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.kb-title {
  margin: 0;
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--text);
}

.kb-status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 2px 8px;
  border-radius: var(--radius-pill);
  font-size: 11.5px;
  font-weight: 500;
  color: var(--text-muted);
  background: var(--bg-hover);
}

.kb-status__dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--text-faint);
}

.kb-status--success {
  color: var(--success);
  background: var(--success-soft);
}

.kb-status--success .kb-status__dot {
  background: var(--success);
}

.kb-status--active {
  color: var(--accent);
  background: var(--accent-soft);
}

.kb-status--active .kb-status__dot {
  background: var(--accent);
  animation: pulse-soft 1.4s ease-in-out infinite;
}

.kb-status--danger {
  color: var(--danger);
  background: var(--danger-soft);
}

.kb-status--danger .kb-status__dot {
  background: var(--danger);
}

.kb-actions {
  display: flex;
  flex-shrink: 0;
  align-items: center;
  gap: 8px;
}

.kb-empty {
  margin: 10px 0 0;
  font-size: var(--text-xs);
  line-height: 1.6;
  color: var(--text-muted);
}

/* ------------------------------- running pipeline ------------------------ */

.kb-running {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: 14px;
}

.kb-stepper {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
  list-style: none;
  margin: 0;
  padding: 0;
}

.kb-step {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11.5px;
  color: var(--text-faint);
}

.kb-step__pip {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  flex-shrink: 0;
  background: var(--rule-strong);
  transition: background-color var(--dur-2) var(--ease-soft);
}

.kb-step--done {
  color: var(--text-secondary);
}

.kb-step--done .kb-step__pip {
  background: var(--success);
}

.kb-step--active {
  color: var(--accent);
  font-weight: 600;
}

.kb-step--active .kb-step__pip {
  background: var(--accent);
  box-shadow: 0 0 0 3px var(--accent-soft);
}

.kb-step__label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kb-progress {
  position: relative;
  height: 4px;
  border-radius: var(--radius-pill);
  background: var(--rule);
  overflow: hidden;
}

.kb-progress__fill {
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, var(--accent), var(--tone-teal));
  transition: width 320ms var(--ease-out);
}

.kb-progress__fill--indeterminate {
  width: 38%;
  animation: kb-indeterminate 1.4s ease-in-out infinite;
}

@keyframes kb-indeterminate {
  0% {
    transform: translateX(-100%);
  }
  100% {
    transform: translateX(300%);
  }
}

.kb-running__telemetry {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  font-size: 11.5px;
  color: var(--text-muted);
}

.kb-running__warn {
  color: var(--warning);
}

.kb-running__route {
  margin-left: auto;
  color: var(--accent);
}

/* ------------------------------- completed telemetry --------------------- */

.kb-telemetry {
  display: flex;
  align-items: stretch;
  gap: 20px;
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--rule);
}

.kb-telemetry--solo {
  margin-top: 12px;
}

.kb-pages {
  flex: 1 1 0;
  min-width: 0;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 10px;
}

.kb-pages__top {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px 16px;
}

.kb-kpi {
  display: inline-flex;
  align-items: baseline;
  gap: 6px;
}

.kb-kpi__val {
  font-size: 22px;
  font-weight: 600;
  line-height: 1;
  letter-spacing: -0.02em;
  color: var(--text);
}

.kb-kpi__label {
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.kb-legend {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  font-size: var(--text-xs);
  color: var(--text-secondary);
}

.kb-legend__item {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.kb-legend__item b {
  font-weight: 600;
  color: var(--text);
}

.kb-legend__item--warn {
  color: var(--warning);
}

.kb-legend__item--warn b {
  color: var(--warning);
}

.kb-legend__pct {
  color: var(--text-faint);
  font-size: 11px;
}

.kb-legend__dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  flex-shrink: 0;
}

.kb-legend__dot--native {
  background: var(--tone-teal);
}

.kb-legend__dot--ocr {
  background: var(--tone-violet);
}

.kb-legend__dot--fail {
  background: var(--warning);
}

.kb-seg-bar {
  display: flex;
  gap: 2px;
  height: 7px;
  border-radius: var(--radius-pill);
  background: var(--rule);
  overflow: hidden;
}

.kb-seg {
  min-width: 4px;
  height: 100%;
  transition: flex-grow var(--dur-3) var(--ease-out);
}

.kb-seg--native {
  background: var(--tone-teal);
}

.kb-seg--ocr {
  background: var(--tone-violet);
}

.kb-seg--fail {
  background: var(--warning);
}

.kb-telemetry__sep {
  width: 1px;
  flex-shrink: 0;
  background: var(--rule);
}

.kb-chunks {
  flex: 0 0 auto;
  min-width: 148px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 6px;
}

.kb-chunks__sub {
  margin: 0;
  font-size: 11.5px;
  color: var(--text-muted);
  white-space: nowrap;
}

/* ------------------------------- notice / error -------------------------- */

.kb-notice {
  margin-top: 12px;
  padding: 10px 12px;
  border-left: 3px solid var(--danger);
  border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
  background: var(--danger-soft);
}

.kb-notice--muted {
  border-left-color: var(--rule-hi);
  background: var(--bg-hover);
}

.kb-notice__title {
  margin: 0;
  font-size: var(--text-xs);
  font-weight: 500;
  line-height: 1.55;
  color: var(--danger);
}

.kb-notice--muted .kb-notice__title {
  color: var(--text-secondary);
}

.kb-notice__hint {
  margin: 4px 0 0;
  font-size: var(--text-xs);
  line-height: 1.55;
  color: var(--text-muted);
}

.kb-action-error {
  margin: 8px 0 0;
  font-size: var(--text-xs);
  color: var(--danger);
}

@media (max-width: 640px) {
  .kb-telemetry {
    flex-direction: column;
    gap: 14px;
  }

  .kb-telemetry__sep {
    width: 100%;
    height: 1px;
  }
}
</style>
