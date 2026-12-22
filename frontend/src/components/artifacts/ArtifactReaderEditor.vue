<script setup lang="ts">
import { ref } from 'vue'

import MarkdownText from '@/components/MarkdownText.vue'
import type { Citation, CitationSelection } from '@/api/types'

defineProps<{
  mode: 'read' | 'edit'
  displayContent: string
  editDraft: string
  citations?: Citation[] | null
  savingVersion: boolean
  nextVersionNumber: number
  zen?: boolean
}>()

const emit = defineEmits<{
  'update:editDraft': [val: string]
  cancel: []
  save: []
  'capture-selection': []
  'open-citation': [payload: CitationSelection]
}>()

const textareaRef = ref<HTMLTextAreaElement | null>(null)
const bodyRef = ref<HTMLElement | null>(null)

defineExpose({ textareaRef, bodyRef })
</script>

<template>
  <div
    v-if="mode === 'read'"
    ref="bodyRef"
    class="print-surface"
    :class="zen ? 'zen-reader' : 'artifacts-preview__body'"
    @mouseup="emit('capture-selection')"
    @keyup="emit('capture-selection')"
  >
    <MarkdownText
      :text="displayContent"
      :citations="citations ?? undefined"
      @open-citation="emit('open-citation', $event)"
    />
    <div v-if="citations?.length" class="artifact-citations">
      <span class="artifact-citations__label">参考来源</span>
      <button
        v-for="(cite, idx) in citations"
        :key="`${cite.file_id}-${cite.page_no}-${idx}`"
        type="button"
        class="chip chip--citation"
        @click="emit('open-citation', { citation: cite })"
      >
        {{ cite.source_id ? `[${cite.source_id}] ` : '' }}{{ cite.filename }} p.{{ cite.page_no }}
      </button>
    </div>
  </div>

  <div v-else class="canvas-editor" :class="{ 'canvas-editor--zen': zen }">
    <textarea
      ref="textareaRef"
      :value="editDraft"
      class="canvas-editor__textarea"
      :class="{ 'canvas-editor__textarea--zen': zen }"
      :rows="zen ? 20 : 16"
      placeholder="在此直接编辑成果 Markdown 内容…"
      @input="emit('update:editDraft', ($event.target as HTMLTextAreaElement).value)"
    />
    <div class="canvas-editor__foot">
      <span class="canvas-editor__count num">{{ editDraft.length }} 字</span>
      <div class="canvas-editor__btns">
        <button
          type="button"
          class="btn btn--ghost btn--sm"
          :disabled="savingVersion"
          @click="emit('cancel')"
        >
          取消
        </button>
        <button
          type="button"
          class="btn btn--primary btn--sm"
          :disabled="savingVersion || !editDraft.trim()"
          @click="emit('save')"
        >
          <span v-if="savingVersion" class="spinner spinner--sm" />
          保存为 v{{ nextVersionNumber }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.artifacts-preview__body {
  flex: 1;
  min-height: 0;
  overflow: auto;
}

.zen-reader {
  max-height: 62vh;
  overflow: auto;
  padding: 4px 2px;
}

.artifact-citations {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-top: 16px;
  padding-top: 12px;
  border-top: 1px solid var(--rule);
}

.artifact-citations__label {
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.canvas-editor {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.canvas-editor__textarea {
  width: 100%;
  padding: 10px 12px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius);
  background: var(--bg-paper);
  color: var(--text);
  font-family: var(--font-mono);
  font-size: 13px;
  line-height: 1.6;
  resize: vertical;
}

.canvas-editor__textarea--zen {
  min-height: 54vh;
}

.canvas-editor__foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.canvas-editor__count {
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.canvas-editor__btns {
  display: inline-flex;
  gap: 8px;
}
</style>
