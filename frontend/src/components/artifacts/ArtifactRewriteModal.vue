<script setup lang="ts">
import AppIcon from '@/components/AppIcon.vue'
import Modal from '@/components/Modal.vue'
import type { Artifact, ArtifactRewriteResult } from '@/api/types'
import type { DiffLine } from '@/utils/diff'

defineProps<{
  open: boolean
  artifact: Artifact | null
  presets: string[]
  selectedText: string
  instruction: string
  rewriting: boolean
  error: string | null
  preview: ArtifactRewriteResult | null
  diffLines: DiffLine[]
  applying: boolean
  nextVersionNumber: number
}>()

const emit = defineEmits<{
  close: []
  'update:selectedText': [val: string]
  'update:instruction': [val: string]
  'run-preview': []
  apply: []
}>()
</script>

<template>
  <Modal
    :open="open"
    title="AI 局部改写"
    width="680px"
    :z-index="220"
    :dismissible="!rewriting && !applying"
    @close="emit('close')"
  >
    <div class="rewrite-modal">
      <label class="field">
        <span class="field__label">待改写片段（来自 v{{ artifact?.version }} 原文）</span>
        <textarea
          :value="selectedText"
          class="rewrite-modal__textarea"
          rows="5"
          placeholder="粘贴或微调需要局部改写的原文段落…"
          @input="emit('update:selectedText', ($event.target as HTMLTextAreaElement).value)"
        />
      </label>

      <div class="rewrite-presets">
        <button
          v-for="preset in presets"
          :key="preset"
          type="button"
          class="rewrite-preset"
          @click="emit('update:instruction', preset)"
        >
          {{ preset }}
        </button>
      </div>

      <label class="field">
        <span class="field__label">改写要求</span>
        <input
          :value="instruction"
          type="text"
          class="input"
          placeholder="例如：补充量化指标并改写得更紧凑"
          @input="emit('update:instruction', ($event.target as HTMLInputElement).value)"
          @keydown.enter.prevent="emit('run-preview')"
        />
      </label>

      <div v-if="error" class="panel panel--error">
        <AppIcon name="alert" :size="15" />
        <p class="panel--error__desc">{{ error }}</p>
      </div>

      <div v-if="preview" class="rewrite-preview">
        <div class="rewrite-preview__head">
          <span>改写差异预览</span>
          <span class="num">{{ preview.provider }} / {{ preview.model }}</span>
        </div>
        <div class="diff-lines">
          <div
            v-for="(line, idx) in diffLines"
            :key="idx"
            class="diff-line"
            :class="`diff-line--${line.type}`"
          >
            <span class="diff-line__sign num">
              {{ line.type === 'add' ? '+' : line.type === 'del' ? '-' : ' ' }}
            </span>
            <span class="diff-line__text">{{ line.text || ' ' }}</span>
          </div>
        </div>
      </div>
    </div>

    <template #footer>
      <button
        type="button"
        class="btn btn--ghost"
        :disabled="rewriting || applying"
        @click="emit('close')"
      >
        取消
      </button>
      <button
        type="button"
        class="btn btn--secondary"
        :disabled="rewriting || applying || !selectedText.trim() || !instruction.trim()"
        @click="emit('run-preview')"
      >
        <span v-if="rewriting" class="spinner spinner--sm" />
        {{ preview ? '重新生成' : '生成改写预览' }}
      </button>
      <button
        v-if="preview"
        type="button"
        class="btn btn--primary"
        :disabled="applying"
        @click="emit('apply')"
      >
        <span v-if="applying" class="spinner spinner--sm" />
        采纳并保存为 v{{ nextVersionNumber }}
      </button>
    </template>
  </Modal>
</template>

<style scoped>
.rewrite-modal {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.rewrite-modal__textarea {
  width: 100%;
  padding: 10px 12px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius);
  background: var(--bg-paper);
  color: var(--text);
  font-family: var(--font-mono);
  font-size: 12px;
  line-height: 1.55;
  resize: vertical;
}

.rewrite-presets {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.rewrite-preset {
  padding: 4px 10px;
  border: 1px solid var(--rule-strong);
  border-radius: 999px;
  background: var(--bg-subtle);
  color: var(--text-muted);
  font-size: var(--text-xs);
  cursor: pointer;
}

.rewrite-preset:hover {
  border-color: var(--accent-border);
  color: var(--text);
}

.rewrite-preview {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.rewrite-preview__head {
  display: flex;
  justify-content: space-between;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.diff-lines {
  border: 1px solid var(--rule);
  border-radius: var(--radius);
  overflow: auto;
  max-height: 260px;
  font-family: var(--font-mono);
  font-size: 12px;
  line-height: 1.55;
  background: var(--bg-paper);
}

.diff-line {
  display: flex;
  gap: 8px;
  padding: 1px 10px;
  white-space: pre-wrap;
  word-break: break-word;
}

.diff-line--add {
  background: var(--tone-green-soft);
  color: var(--tone-green);
}

.diff-line--del {
  background: var(--tone-red-soft);
  color: var(--tone-red);
}

.diff-line__sign {
  flex-shrink: 0;
  width: 12px;
  user-select: none;
  opacity: 0.75;
}

.diff-line__text {
  flex: 1;
}
</style>
