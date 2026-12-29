<script setup lang="ts">
import { computed, onBeforeUnmount } from 'vue'

import type { Citation, CitationSelection } from '@/api/types'
import { extractSentenceFromCiteButton } from '@/utils/citation'
import { renderMarkdown } from '@/utils/markdown'

const props = defineProps<{ text: string; citations?: Citation[] }>()
const emit = defineEmits<{ 'open-citation': [payload: CitationSelection] }>()

const html = computed(() => renderMarkdown(props.text, props.citations))
const resetTimers = new WeakMap<HTMLElement, number>()

async function handleClick(event: MouseEvent): Promise<void> {
  const target = event.target as HTMLElement | null
  const citeBtn = target?.closest<HTMLButtonElement>('button[data-cite-idx]')
  if (citeBtn) {
    const idx = Number(citeBtn.dataset.citeIdx)
    const citation = Number.isInteger(idx) ? props.citations?.[idx] : undefined
    if (citation) {
      const quote = extractSentenceFromCiteButton(citeBtn)
      emit('open-citation', { citation, quote })
    }
    return
  }

  const button = target?.closest<HTMLButtonElement>('button[data-copy-code]')
  if (!button) return

  const block = button.closest('.md-code-block')
  const code = block?.querySelector('pre > code')
  const content = code?.textContent ?? ''
  if (!content) return

  try {
    await navigator.clipboard.writeText(content)
    button.textContent = '已复制'
    button.classList.add('md-code-copy--copied')
    const prevTimer = resetTimers.get(button)
    if (prevTimer) window.clearTimeout(prevTimer)
    const timer = window.setTimeout(() => {
      button.textContent = '复制'
      button.classList.remove('md-code-copy--copied')
      resetTimers.delete(button)
    }, 1600)
    resetTimers.set(button, timer)
  } catch {
    button.textContent = '复制失败'
    window.setTimeout(() => {
      button.textContent = '复制'
    }, 1600)
  }
}

onBeforeUnmount(() => {
  /* WeakMap entries clean up with DOM nodes */
})
</script>

<template>
  <div class="md-content" @click="handleClick" v-html="html" />
</template>

<style scoped>
/* Precision Reading Register: calm, editorial, zero distraction */
.md-content {
  font-size: 14.5px;
  line-height: 1.78;
  color: var(--text-secondary);
  overflow-wrap: anywhere;
}

.md-content :deep(h1),
.md-content :deep(h2),
.md-content :deep(h3),
.md-content :deep(h4),
.md-content :deep(h5),
.md-content :deep(h6) {
  margin: 22px 0 10px;
  color: var(--text);
  font-weight: 600;
  letter-spacing: -0.02em;
  line-height: 1.35;
}

.md-content :deep(h1:first-child),
.md-content :deep(h2:first-child),
.md-content :deep(h3:first-child) {
  margin-top: 0;
}

.md-content :deep(h1) {
  font-size: 22px;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--rule);
}

.md-content :deep(h2) {
  font-size: 18px;
}

.md-content :deep(h3) {
  font-size: 15.5px;
}

.md-content :deep(h4),
.md-content :deep(h5),
.md-content :deep(h6) {
  font-size: 14px;
}

.md-content :deep(p) {
  margin: 0 0 12px;
}

.md-content :deep(p:last-child) {
  margin-bottom: 0;
}

.md-content :deep(ul),
.md-content :deep(ol) {
  margin: 0 0 14px;
  padding-left: 22px;
}

.md-content :deep(li) {
  margin-bottom: 6px;
}

.md-content :deep(li::marker) {
  color: var(--accent);
}

.md-content :deep(blockquote) {
  margin: 14px 0;
  padding: 10px 16px;
  border-left: 3px solid var(--accent);
  border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
  background: var(--quote-bg);
  color: var(--text-secondary);
}

.md-content :deep(blockquote p:last-child) {
  margin-bottom: 0;
}

.md-content :deep(code) {
  padding: 1.5px 6px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-xs);
  background: var(--code-bg);
  font-family: var(--font-mono);
  font-size: 0.88em;
  color: var(--code-inline-text);
}

.md-content :deep(.md-code-block) {
  margin: 0 0 16px;
  border: 1px solid var(--rule);
  border-radius: var(--radius);
  background: var(--code-block-bg);
  overflow: hidden;
}

.md-content :deep(.md-code-head) {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 7px 14px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
  background: rgba(255, 255, 255, 0.03);
}

.md-content :deep(.md-code-lang) {
  font-family: var(--font-mono);
  font-size: 11px;
  letter-spacing: 0.04em;
  text-transform: lowercase;
  color: rgba(230, 235, 245, 0.56);
}

.md-content :deep(.md-code-copy) {
  padding: 2px 8px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  border-radius: var(--radius-xs);
  background: transparent;
  color: rgba(230, 235, 245, 0.72);
  font-family: var(--font-sans);
  font-size: 11px;
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease-soft),
    border-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.md-content :deep(.md-code-copy:hover) {
  border-color: rgba(255, 255, 255, 0.3);
  background: rgba(255, 255, 255, 0.08);
  color: #ffffff;
}

.md-content :deep(.md-code-copy--copied) {
  border-color: var(--tone-emerald-border);
  background: rgba(14, 138, 100, 0.22);
  color: #6ee7b7;
}

.md-content :deep(pre.md-code) {
  margin: 0;
  padding: 13px 16px;
  overflow-x: auto;
  line-height: 1.65;
}

.md-content :deep(pre.md-code code) {
  padding: 0;
  border: 0;
  background: none;
  font-size: 12.5px;
  color: var(--code-block-text);
  white-space: pre;
}

.md-content :deep(strong) {
  color: var(--text);
  font-weight: 600;
}

.md-content :deep(em) {
  font-style: italic;
  color: var(--text);
}

.md-content :deep(hr) {
  margin: 22px 0;
  border: 0;
  border-top: 1px solid var(--rule);
}

.md-content :deep(.md-table-wrap) {
  margin: 0 0 16px;
  overflow-x: auto;
  border: 1px solid var(--rule);
  border-radius: var(--radius);
  background: var(--bg-paper);
}

.md-content :deep(.md-table) {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-sm);
}

.md-content :deep(.md-table th) {
  padding: 9px 12px;
  border-bottom: 1px solid var(--rule-strong);
  background: var(--bg-subtle);
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--text);
  text-align: left;
  white-space: nowrap;
}

.md-content :deep(.md-table td) {
  padding: 9px 12px;
  border-bottom: 1px solid var(--rule);
  color: var(--text-secondary);
}

.md-content :deep(.md-table tr:last-child td) {
  border-bottom: 0;
}

.md-content :deep(.md-cite) {
  display: inline-flex;
  align-items: center;
  padding: 0 6px;
  margin: 0 2px;
  border: 1px solid var(--accent-border);
  border-radius: var(--radius-pill);
  background: var(--accent-soft);
  color: var(--accent);
  font-family: var(--font-mono);
  font-size: 11.5px;
  font-weight: 600;
  line-height: 1.55;
  vertical-align: baseline;
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease-soft),
    border-color var(--dur-1) var(--ease-soft);
}

.md-content :deep(.md-cite:hover) {
  border-color: var(--accent);
  background: var(--accent-soft-strong);
}

.md-content :deep(.md-link) {
  color: var(--accent);
  text-decoration: underline;
  text-underline-offset: 2px;
  text-decoration-color: var(--accent-border);
  transition:
    color var(--dur-1) var(--ease-soft),
    text-decoration-color var(--dur-1) var(--ease-soft);
}

.md-content :deep(.md-link:hover) {
  text-decoration-color: var(--accent);
}

/* Task lists (read-only checkboxes) */
.md-content :deep(.md-task-list) {
  list-style: none;
  padding-left: 0;
}

.md-content :deep(.md-task-item) {
  position: relative;
  padding-left: 24px;
}

.md-content :deep(.md-task-checkbox) {
  position: absolute;
  left: 2px;
  top: 5px;
  margin: 0;
  width: 14px;
  height: 14px;
  accent-color: var(--accent);
  cursor: default;
}

/* Math (KaTeX) */
.md-content :deep(.md-math-inline) {
  display: inline-block;
  vertical-align: middle;
}

.md-content :deep(.md-math-block) {
  margin: 14px 0;
  padding: 10px 14px;
  overflow-x: auto;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--bg-subtle);
  text-align: center;
}

.md-content :deep(.md-math-block .katex-display) {
  margin: 0;
}

/* Footnotes */
.md-content :deep(.md-footnote-link) {
  color: var(--accent);
  font-family: var(--font-mono);
  font-size: 10.5px;
  text-decoration: none;
  padding: 0 2px;
}

.md-content :deep(.md-footnote-link:hover) {
  text-decoration: underline;
}

.md-content :deep(.footnotes-sep) {
  margin: 20px 0 12px;
  border-top: 1px solid var(--rule);
}

.md-content :deep(.footnotes) {
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.md-content :deep(.footnotes-list) {
  padding-left: 18px;
  margin: 0;
}

.md-content :deep(.footnote-backref) {
  margin-left: 4px;
  color: var(--accent);
  text-decoration: none;
}

/* Syntax highlighting tokens on dark code surface (high contrast in both themes) */
.md-content :deep(.hljs-comment),
.md-content :deep(.hljs-quote) {
  color: #8b9bb4;
  font-style: italic;
}

.md-content :deep(.hljs-keyword),
.md-content :deep(.hljs-selector-tag),
.md-content :deep(.hljs-subst),
.md-content :deep(.hljs-literal) {
  color: #93c5fd;
}

.md-content :deep(.hljs-string),
.md-content :deep(.hljs-doctag),
.md-content :deep(.hljs-addition) {
  color: #86efac;
}

.md-content :deep(.hljs-number),
.md-content :deep(.hljs-symbol),
.md-content :deep(.hljs-bullet),
.md-content :deep(.hljs-link) {
  color: #fcd34d;
}

.md-content :deep(.hljs-title),
.md-content :deep(.hljs-section),
.md-content :deep(.hljs-name),
.md-content :deep(.hljs-selector-id),
.md-content :deep(.hljs-selector-class) {
  color: #c4b5fd;
}

.md-content :deep(.hljs-attr),
.md-content :deep(.hljs-attribute),
.md-content :deep(.hljs-variable),
.md-content :deep(.hljs-template-variable),
.md-content :deep(.hljs-built_in) {
  color: #7dd3fc;
}

.md-content :deep(.hljs-deletion) {
  color: #fda4af;
}

.md-content :deep(.hljs-emphasis) {
  font-style: italic;
}

.md-content :deep(.hljs-strong) {
  font-weight: 600;
}
</style>
