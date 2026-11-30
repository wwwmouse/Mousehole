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
.md-content {
  font-size: 13.5px;
  line-height: 1.75;
  color: var(--text-secondary);
  overflow-wrap: anywhere;
}

.md-content :deep(h1),
.md-content :deep(h2),
.md-content :deep(h3),
.md-content :deep(h4),
.md-content :deep(h5),
.md-content :deep(h6) {
  margin: 18px 0 8px;
  color: var(--text);
  font-weight: 640;
  letter-spacing: -0.02em;
  line-height: 1.35;
}

.md-content :deep(h1:first-child),
.md-content :deep(h2:first-child),
.md-content :deep(h3:first-child) {
  margin-top: 0;
}

.md-content :deep(h1) {
  font-size: 20px;
}

.md-content :deep(h2) {
  font-size: 17px;
}

.md-content :deep(h3) {
  font-size: 15px;
}

.md-content :deep(h4),
.md-content :deep(h5),
.md-content :deep(h6) {
  font-size: 13.5px;
}

.md-content :deep(p) {
  margin: 0 0 10px;
}

.md-content :deep(p:last-child) {
  margin-bottom: 0;
}

.md-content :deep(ul),
.md-content :deep(ol) {
  margin: 0 0 12px;
  padding-left: 20px;
}

.md-content :deep(li) {
  margin-bottom: 5px;
}

.md-content :deep(li::marker) {
  color: var(--accent);
}

.md-content :deep(blockquote) {
  margin: 12px 0;
  padding: 8px 14px;
  border-left: 2px solid rgba(110, 231, 255, 0.45);
  border-radius: 0 8px 8px 0;
  background: rgba(34, 211, 238, 0.05);
  color: var(--text-muted);
}

.md-content :deep(blockquote p:last-child) {
  margin-bottom: 0;
}

.md-content :deep(code) {
  padding: 1px 5px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 5px;
  background: rgba(0, 0, 0, 0.35);
  font-family: var(--font-mono);
  font-size: 12px;
  color: #b9edff;
}

.md-content :deep(pre.md-code) {
  margin: 0 0 14px;
  padding: 12px 14px;
  overflow-x: auto;
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 10px;
  background: rgba(4, 6, 12, 0.72);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.05);
  line-height: 1.6;
}

.md-content :deep(pre.md-code code) {
  padding: 0;
  border: 0;
  background: none;
  font-size: 12px;
  color: #c8d6f5;
  white-space: pre;
}

.md-content :deep(strong) {
  color: var(--text);
  font-weight: 620;
}

.md-content :deep(hr) {
  margin: 18px 0;
  border: 0;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
}

.md-content :deep(.md-table-wrap) {
  margin: 0 0 14px;
  overflow-x: auto;
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 10px;
  background: rgba(4, 6, 12, 0.5);
}

.md-content :deep(.md-table) {
  width: 100%;
  border-collapse: collapse;
  font-size: 12.5px;
}

.md-content :deep(.md-table th) {
  padding: 8px 12px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
  background: rgba(122, 162, 255, 0.07);
  font-family: var(--font-mono);
  font-size: 9.5px;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--text-muted);
  text-align: left;
  white-space: nowrap;
}

.md-content :deep(.md-table td) {
  padding: 8px 12px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.05);
  color: var(--text-secondary);
  vertical-align: top;
}

.md-content :deep(.md-table tbody tr:last-child td) {
  border-bottom: 0;
}

.md-content :deep(.md-table tbody tr:hover td) {
  background: rgba(255, 255, 255, 0.025);
}
</style>
