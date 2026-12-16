<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'

import MarkdownText from '@/components/MarkdownText.vue'
import type { FileChunk } from '@/api/types'
import {
  csvToMarkdownTable,
  hasMarkdownTable,
  scrollChildIntoContainer,
} from '@/utils/documentLocator'

const props = defineProps<{
  chunks: FileChunk[]
  chunkTotal: number
  chunkOffset: number
  chunkLimit: number
  chunksLoading: boolean
  chunkBusy: boolean
  qaBusy: boolean
  chunkError: string | null
  highlightChunkId?: string | null
  fileType?: string | null
}>()

const emit = defineEmits<{
  refresh: []
  page: [offset: number]
  'save-chunk': [chunk: FileChunk, text: string]
  'remove-chunk': [chunk: FileChunk]
  'add-qa': [question: string, answer: string]
}>()

const editingChunkId = ref<string | null>(null)
const editingText = ref('')
const qaQuestion = ref('')
const qaAnswer = ref('')

function chunkKindLabel(kind: string): string {
  if (kind === 'qa') return 'QA 补丁'
  if (kind === 'manual') return '人工新增'
  return '自动切片'
}

function startEditChunk(chunk: FileChunk): void {
  editingChunkId.value = chunk.id
  editingText.value = chunk.text
}

function closeEditor(): void {
  editingChunkId.value = null
}

function resetQa(): void {
  qaQuestion.value = ''
  qaAnswer.value = ''
}

function shouldRenderRichChunk(chunk: FileChunk): boolean {
  if (hasMarkdownTable(chunk.text)) return true
  if (props.fileType === 'csv') {
    return chunk.text.includes(',') || chunk.text.includes('\t')
  }
  return false
}

function renderedChunkMarkdown(chunk: FileChunk): string {
  if (hasMarkdownTable(chunk.text)) return chunk.text
  if (props.fileType === 'csv') return csvToMarkdownTable(chunk.text, 200, 30)
  return chunk.text
}

const listEl = ref<HTMLUListElement | null>(null)

async function scrollToChunk(chunkId?: string | null): Promise<void> {
  const targetId = chunkId ?? props.highlightChunkId
  if (!targetId) return
  await nextTick()
  await new Promise<void>((resolve) => {
    requestAnimationFrame(() => requestAnimationFrame(() => resolve()))
  })
  const container = listEl.value
  const target = container?.querySelector<HTMLElement>(
    `[data-chunk-id="${targetId}"]`,
  )
  scrollChildIntoContainer(container, target ?? null)
}

watch(
  () => [props.highlightChunkId, props.chunksLoading, props.chunks] as const,
  async ([id, loading, list]) => {
    if (!id || loading || list.length === 0) return
    await scrollToChunk(id)
  },
  { immediate: true },
)

defineExpose({
  closeEditor,
  resetQa,
  scrollToChunk,
})
</script>

<template>
  <section class="chunk-panel">
    <header class="card-head">
      <div class="card-head__text">
        <h3 class="card-title">切片治理</h3>
      </div>
      <div class="card-actions">
        <button
          type="button"
          class="btn btn--ghost btn--sm"
          @click="emit('refresh')"
        >
          刷新
        </button>
      </div>
    </header>

    <details class="qa-box">
      <summary class="qa-box__summary">新增 QA 补丁</summary>
      <div class="qa-box__body">
        <input v-model="qaQuestion" class="field__control" placeholder="问题" />
        <textarea
          v-model="qaAnswer"
          class="field__control"
          rows="2"
          placeholder="答案"
        />
        <button
          type="button"
          class="btn btn--primary btn--sm"
          :disabled="qaBusy || !qaQuestion.trim() || !qaAnswer.trim()"
          @click="emit('add-qa', qaQuestion, qaAnswer)"
        >
          {{ qaBusy ? '写入中…' : '添加补丁' }}
        </button>
      </div>
    </details>

    <div v-if="chunksLoading" class="chunk-empty">正在加载切片…</div>
    <div v-else-if="chunks.length === 0" class="chunk-empty">
      还没有切片。完成索引后，这里会显示每个切片的结构、页码与来源。
    </div>
    <ul v-else ref="listEl" class="chunk-list">
      <li
        v-for="chunk in chunks"
        :key="chunk.id"
        :data-chunk-id="chunk.id"
        class="chunk-item"
        :class="{ 'chunk-item--highlighted': highlightChunkId === chunk.id }"
      >
        <div class="chunk-item__head">
          <span class="chip">#{{ chunk.chunk_index }}</span>
          <span v-if="chunk.heading_path" class="chunk-item__heading">
            {{ chunk.heading_path }}
          </span>
          <span class="chunk-item__page">
            p.{{ chunk.page_start }}<template v-if="chunk.page_end !== chunk.page_start">-{{ chunk.page_end }}</template>
          </span>
          <span class="chip chip--muted">{{ chunkKindLabel(chunk.chunk_kind) }}</span>
          <span v-if="chunk.chunk_kind === 'auto' && chunk.is_manual" class="chip chip--muted">已编辑</span>
          <span class="chunk-item__chars">{{ chunk.char_count }} 字</span>
        </div>
        <template v-if="editingChunkId === chunk.id">
          <textarea v-model="editingText" class="chunk-item__editor" rows="5" />
          <div class="chunk-item__actions">
            <button
              type="button"
              class="btn btn--primary btn--sm"
              :disabled="chunkBusy"
              @click="emit('save-chunk', chunk, editingText)"
            >
              保存并重嵌入
            </button>
            <button
              type="button"
              class="btn btn--ghost btn--sm"
              @click="editingChunkId = null"
            >
              取消
            </button>
          </div>
        </template>
        <template v-else>
          <div v-if="shouldRenderRichChunk(chunk)" class="chunk-item__rich">
            <MarkdownText :text="renderedChunkMarkdown(chunk)" />
          </div>
          <pre v-else class="chunk-item__text">{{ chunk.text }}</pre>
          <div class="chunk-item__actions">
            <button
              type="button"
              class="btn btn--ghost btn--sm"
              @click="startEditChunk(chunk)"
            >
              编辑
            </button>
            <button
              type="button"
              class="btn btn--ghost btn--sm"
              @click="emit('remove-chunk', chunk)"
            >
              删除
            </button>
          </div>
        </template>
      </li>
    </ul>

    <div v-if="chunkTotal > 0" class="chunk-pager">
      <button
        type="button"
        class="btn btn--ghost btn--sm"
        :disabled="chunkOffset === 0"
        @click="emit('page', chunkOffset - chunkLimit)"
      >
        上一页
      </button>
      <span class="chunk-pager__info">
        {{ chunkOffset + 1 }}–{{ Math.min(chunkOffset + chunkLimit, chunkTotal) }} / {{ chunkTotal }}
      </span>
      <button
        type="button"
        class="btn btn--ghost btn--sm"
        :disabled="chunkOffset + chunkLimit >= chunkTotal"
        @click="emit('page', chunkOffset + chunkLimit)"
      >
        下一页
      </button>
    </div>

    <span v-if="chunkError" class="kb-error__hint">{{ chunkError }}</span>
  </section>
</template>

<style scoped>
.chunk-panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: 12px;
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

.qa-box {
  margin-top: 4px;
  border: 1px solid var(--rule);
  border-radius: var(--radius);
  background: var(--bg-subtle);
}

.qa-box__summary {
  padding: 10px 12px;
  font-size: 13px;
  color: var(--text-secondary);
  cursor: pointer;
  list-style: none;
}

.qa-box__summary::-webkit-details-marker {
  display: none;
}

.qa-box__body {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 0 12px 12px;
}

.field__control {
  width: 100%;
  padding: 7px 9px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--bg-paper);
  color: var(--text);
  font-size: 13px;
  line-height: 1.5;
}

.field__control:focus {
  outline: none;
  border-color: var(--accent-border);
}

.chunk-empty {
  padding: 16px;
  font-size: 13px;
  color: var(--text-muted);
  text-align: center;
}

.chunk-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: 46vh;
  overflow-y: auto;
  margin: 0;
  padding: 2px;
  list-style: none;
}

.chunk-item {
  padding: 11px 12px;
  border: 1px solid var(--rule);
  border-radius: var(--radius);
  background: var(--bg-paper);
  transition:
    border-color var(--dur-1) var(--ease-soft),
    background-color var(--dur-1) var(--ease-soft);
}

.chunk-item--highlighted {
  border-color: var(--accent);
  background: var(--accent-soft);
  box-shadow: 0 0 0 1px var(--accent-border);
}

.chunk-item .chip {
  font-size: 12px;
}

.chunk-item__head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: var(--text-muted);
}

.chunk-item__heading {
  color: var(--text-secondary);
}

.chunk-item__page,
.chunk-item__chars {
  font-size: 12px;
}

.chunk-item__chars {
  margin-left: auto;
}

.chunk-item__text {
  margin: 8px 0 0;
  max-height: 180px;
  overflow: auto;
  font-family: var(--font-sans);
  font-size: 13px;
  line-height: 1.65;
  color: var(--text);
  white-space: pre-wrap;
  word-break: break-word;
}

.chunk-item__rich {
  margin: 8px 0 0;
  max-height: 220px;
  overflow: auto;
}

.chunk-item__rich :deep(.md-table-wrap) {
  margin: 0;
  background: var(--bg-paper);
}

.chunk-item__rich :deep(.md-table) {
  font-size: 12.5px;
  font-variant-numeric: tabular-nums;
}

.chunk-item__rich :deep(.md-table th),
.chunk-item__rich :deep(.md-table td) {
  padding: 6px 10px;
}

.chunk-item__editor {
  width: 100%;
  margin-top: 8px;
  padding: 8px;
  border: 1px solid var(--accent-border);
  border-radius: var(--radius-sm);
  background: var(--bg-sunken);
  color: var(--text);
  font-size: 12.5px;
  line-height: 1.6;
  resize: vertical;
}

.chunk-item__actions {
  display: flex;
  gap: 6px;
  margin-top: 8px;
}

.chunk-pager {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
}

.chunk-pager__info {
  font-size: 12px;
  color: var(--text-muted);
}

.kb-error__hint {
  margin: 8px 0 0;
  font-size: 13px;
  line-height: 1.6;
  color: var(--text-muted);
}
</style>
