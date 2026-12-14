<script setup lang="ts">
import { computed } from 'vue'

import { renderMarkdown } from '@/utils/markdown'

const props = defineProps<{ text: string }>()

const html = computed(() => renderMarkdown(props.text))
</script>

<template>
  <div class="md-content" v-html="html" />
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

.md-content :deep(pre.md-code) {
  margin: 0 0 16px;
  padding: 14px 16px;
  overflow-x: auto;
  border: 1px solid var(--rule);
  border-radius: var(--radius);
  background: var(--code-block-bg);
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
</style>
