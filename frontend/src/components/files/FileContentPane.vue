<script setup lang="ts">
import { ref } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import MarkdownText from '@/components/MarkdownText.vue'
import type { FileContent } from '@/api/types'

defineProps<{
  content: FileContent | null
  contentError?: string | null
  contentLimitLabel: string
  hasCitationContext: boolean
  locationMatched: boolean | null
  showPdfToggle: boolean
  pdfTab: 'preview' | 'text'
  isPdf: boolean
  rawUrl: string
  isRichPreview: boolean
  richMarkdown: string
  plainTextSegments: { before: string; hit: string; after: string } | null
}>()

const emit = defineEmits<{
  'update:pdfTab': [tab: 'preview' | 'text']
}>()

const previewBodyRef = ref<HTMLElement | null>(null)
const plainHitRef = ref<HTMLElement | null>(null)

defineExpose({ previewBodyRef, plainHitRef })
</script>

<template>
  <div v-if="content?.truncated || showPdfToggle" class="preview-topbar">
    <p
      v-if="content?.truncated && hasCitationContext && locationMatched === false"
      class="preview-note"
    >
      内容预览仅加载前 {{ contentLimitLabel }}，当前引用位置超出范围，请切换「切片治理」直接查看对应切片。
    </p>
    <p v-else-if="content?.truncated" class="preview-note">
      内容预览仅显示前 {{ contentLimitLabel }}，知识库索引使用全文。
    </p>
    <span v-else />
    <div v-if="showPdfToggle" class="preview-toggle" role="group" aria-label="PDF 查看方式">
      <button
        type="button"
        class="preview-toggle__item"
        :class="{ 'preview-toggle__item--active': pdfTab === 'preview' }"
        @click="emit('update:pdfTab', 'preview')"
      >
        原始页面
      </button>
      <button
        type="button"
        class="preview-toggle__item"
        :class="{ 'preview-toggle__item--active': pdfTab === 'text' }"
        @click="emit('update:pdfTab', 'text')"
      >
        文字
      </button>
    </div>
  </div>
  <div ref="previewBodyRef" class="preview-body">
    <iframe
      v-if="isPdf && pdfTab === 'preview'"
      :src="rawUrl"
      class="preview-pdf"
      title="PDF 原始页面预览"
    />
    <MarkdownText v-else-if="isRichPreview && content" :text="richMarkdown" />
    <pre v-else-if="plainTextSegments" class="preview-text">{{ plainTextSegments.before }}<mark ref="plainHitRef" class="preview-hit-mark">{{ plainTextSegments.hit }}</mark>{{ plainTextSegments.after }}</pre>
    <pre v-else-if="content" class="preview-text">{{ content.text }}</pre>
    <div v-else-if="contentError" class="panel panel--error">
      <AppIcon name="alert" :size="15" />
      <div>
        <p class="panel--error__title">文本内容加载失败</p>
        <p class="panel--error__desc">{{ contentError }}</p>
      </div>
    </div>
    <p v-else class="preview-empty">没有可显示的内容。</p>
  </div>
</template>

<style scoped>
.preview-topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 10px;
  margin-bottom: 8px;
}

.preview-note {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.preview-toggle {
  display: inline-flex;
  gap: 2px;
  margin-left: auto;
}

.preview-toggle__item {
  padding: 5px 10px 6px;
  border: 0;
  border-bottom: 2px solid transparent;
  background: transparent;
  color: var(--text-muted);
  font-size: var(--text-xs);
  cursor: pointer;
}

.preview-toggle__item--active {
  color: var(--accent);
  border-bottom-color: var(--accent);
  font-weight: 600;
}

.preview-body {
  max-height: 62vh;
  overflow: auto;
  padding: 12px;
  border: 1px solid var(--rule);
  border-radius: var(--radius);
  background: var(--bg-paper);
}

.preview-pdf {
  width: 100%;
  height: 58vh;
  border: 0;
}

.preview-text {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  font-family: var(--font-mono);
  font-size: 12px;
  line-height: 1.6;
}

.preview-hit-mark {
  background: var(--accent-soft);
  color: var(--accent);
  border-radius: 3px;
  padding: 0 2px;
}

.preview-body :deep(.preview-hit) {
  position: relative;
  border-radius: var(--radius-xs);
  background: var(--accent-soft);
  box-shadow: inset 3px 0 0 var(--accent);
}

.preview-body :deep(tr.preview-hit td) {
  background: var(--accent-soft);
}

.preview-empty {
  margin: 0;
  color: var(--text-muted);
  font-size: var(--text-sm);
}
</style>
