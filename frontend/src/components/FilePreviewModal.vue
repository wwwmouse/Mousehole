<script setup lang="ts">
import { ref } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import Modal from '@/components/Modal.vue'
import FileChunksPanel from '@/components/file-preview/FileChunksPanel.vue'
import FileIndexCard from '@/components/file-preview/FileIndexCard.vue'
import FileContentPane from '@/components/files/FileContentPane.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import { useFilePreview } from '@/composables/useFilePreview'
import { fileTypeLabel, formatBytes, formatDateTime } from '@/utils/format'

const props = defineProps<{
  fileId: string | null
  page?: number
  chunkId?: string | null
  headingPath?: string | null
  sourceId?: string | null
  quote?: string | null
  initialTab?: 'content' | 'chunks'
}>()
const emit = defineEmits<{ close: [] }>()

const chunksPanelRef = ref<InstanceType<typeof FileChunksPanel> | null>(null)
const contentPaneRef = ref<InstanceType<typeof FileContentPane> | null>(null)

const {
  detail,
  content,
  contentError,
  loading,
  error,
  indexJob,
  indexBusy,
  indexError,
  pdfTab,
  viewTab,
  chunks,
  chunkTotal,
  chunkOffset,
  chunkLimit,
  chunksLoading,
  chunkError,
  chunkBusy,
  qaBusy,
  highlightedChunk,
  locationMatched,
  isOpen,
  isPdf,
  hasCitationContext,
  effectiveLocationPage,
  effectiveHeadingPath,
  rawUrl,
  isRichPreview,
  richMarkdown,
  plainTextSegments,
  showPdfToggle,
  displayChunkTotal,
  contentLimitLabel,
  loadChunks,
  saveChunk,
  removeChunk,
  addQa,
  retryIndex,
  cancelIndex,
  startIndex,
} = useFilePreview(props, chunksPanelRef, contentPaneRef)
</script>

<template>
  <Modal
    :open="isOpen"
    :title="detail?.filename ?? '文件预览'"
    width="880px"
    :z-index="200"
    @close="emit('close')"
  >
    <UiSkeleton v-if="loading" variant="line" :rows="6" />

    <div v-else-if="error" class="panel panel--error">
      <AppIcon name="alert" :size="16" />
      <div>
        <p class="panel--error__title">文件读取失败</p>
        <p class="panel--error__desc">{{ error }}</p>
      </div>
    </div>

    <template v-else-if="detail">
      <div class="preview-meta">
        <span class="chip">{{ fileTypeLabel(detail.file_type) }}</span>
        <span>{{ formatBytes(detail.size) }}</span>
        <span>更新于 {{ formatDateTime(detail.updated_at) }}</span>
      </div>

      <FileIndexCard
        :index-job="indexJob"
        :index-busy="indexBusy"
        :index-error="indexError"
        :can-reparse="isPdf"
        @start="startIndex(false)"
        @reparse="startIndex(true)"
        @cancel="cancelIndex"
        @retry="retryIndex"
      />

      <div
        v-if="hasCitationContext"
        class="citation-quote"
        role="region"
        aria-label="当前核验的回答原句"
      >
        <div class="citation-quote__meta">
          <span class="citation-quote__badge num">
            {{ sourceId ? `[${sourceId}]` : '引用溯源' }}
          </span>
          <span class="citation-quote__label">引自回答</span>
          <span v-if="effectiveLocationPage" class="citation-quote__loc num">
            第 {{ effectiveLocationPage }} 页
          </span>
          <span v-if="effectiveHeadingPath" class="citation-quote__path">
            {{ effectiveHeadingPath }}
          </span>
          <span v-if="highlightedChunk" class="citation-quote__chunk num">
            #{{ highlightedChunk.chunk_index }}
          </span>
        </div>
        <blockquote v-if="quote" class="citation-quote__body">
          {{ quote }}
        </blockquote>
        <p v-else class="citation-quote__fallback">
          正在对照原文档第 {{ effectiveLocationPage ?? 1 }} 页核验上下文
        </p>
      </div>

      <nav class="view-switcher">
        <button
          type="button"
          class="view-switcher__item"
          :class="{ 'view-switcher__item--active': viewTab === 'content' }"
          @click="viewTab = 'content'"
        >
          文件内容
        </button>
        <button
          type="button"
          class="view-switcher__item"
          :class="{ 'view-switcher__item--active': viewTab === 'chunks' }"
          @click="viewTab = 'chunks'"
        >
          切片治理
          <span
            v-if="highlightedChunk"
            class="view-switcher__dot"
            title="已定位到对应切片"
          />
          <span class="view-switcher__count">{{ displayChunkTotal }}</span>
        </button>
      </nav>

      <FileContentPane
        v-if="viewTab === 'content'"
        ref="contentPaneRef"
        :content="content"
        :content-error="contentError"
        :content-limit-label="contentLimitLabel"
        :has-citation-context="hasCitationContext"
        :location-matched="locationMatched"
        :show-pdf-toggle="showPdfToggle"
        :pdf-tab="pdfTab"
        :is-pdf="isPdf"
        :raw-url="rawUrl"
        :is-rich-preview="isRichPreview"
        :rich-markdown="richMarkdown"
        :plain-text-segments="plainTextSegments"
        @update:pdf-tab="pdfTab = $event"
      />

      <FileChunksPanel
        v-else
        ref="chunksPanelRef"
        :chunks="chunks"
        :chunk-total="chunkTotal"
        :chunk-offset="chunkOffset"
        :chunk-limit="chunkLimit"
        :chunks-loading="chunksLoading"
        :chunk-busy="chunkBusy"
        :qa-busy="qaBusy"
        :chunk-error="chunkError"
        :highlight-chunk-id="highlightedChunk?.id ?? chunkId ?? null"
        :file-type="detail.file_type"
        @refresh="loadChunks(chunkOffset)"
        @page="loadChunks($event)"
        @save-chunk="saveChunk"
        @remove-chunk="removeChunk"
        @add-qa="addQa"
      />
    </template>
  </Modal>
</template>

<style scoped>
/* Precision Reading Register for File & Chunk Inspection */

.preview-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 14px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--rule);
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.preview-meta .chip {
  height: 22px;
  padding: 0 9px;
  border-color: var(--tone-teal-border);
  background: var(--tone-teal-soft);
  color: var(--tone-teal);
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 600;
}

.view-switcher {
  display: flex;
  gap: 4px;
  margin-top: 12px;
  margin-bottom: 12px;
  padding: 4px;
  border: 1px solid var(--rule);
  border-radius: var(--radius);
  background: var(--bg-sunken);
}

.view-switcher__item {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 1;
  gap: 5px;
  padding: 8px 10px;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--text-muted);
  font-size: var(--text-sm);
  font-weight: 500;
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft),
    box-shadow var(--dur-1) var(--ease-soft);
}

.view-switcher__item--active {
  background: var(--bg-paper);
  color: var(--text);
  font-weight: 600;
  box-shadow: var(--shadow-xs);
}

.view-switcher__dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--accent);
  flex-shrink: 0;
}

.view-switcher__count {
  font-family: var(--font-mono);
  font-size: 11.5px;
  color: var(--text-muted);
}

.citation-quote {
  margin: 12px 0 0;
  padding: 10px 14px;
  border: 1px solid var(--accent-border);
  border-left: 3px solid var(--accent);
  border-radius: var(--radius);
  background: var(--accent-soft);
}

.citation-quote__meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  font-size: var(--text-xs);
}

.citation-quote__badge {
  padding: 1px 7px;
  border-radius: var(--radius-xs);
  background: var(--accent);
  color: var(--accent-ink);
  font-weight: 600;
}

.citation-quote__label {
  font-weight: 600;
  color: var(--accent);
}

.citation-quote__loc {
  color: var(--text);
  font-weight: 500;
}

.citation-quote__path {
  color: var(--text-secondary);
}

.citation-quote__chunk {
  margin-left: auto;
  color: var(--text-muted);
}

.citation-quote__body {
  margin: 7px 0 0;
  max-height: 92px;
  overflow-y: auto;
  font-family: var(--font-sans);
  font-size: 13.5px;
  line-height: 1.65;
  color: var(--text);
}

.citation-quote__fallback {
  margin: 6px 0 0;
  font-size: var(--text-xs);
  color: var(--text-secondary);
}
</style>
