<script setup lang="ts">
import { computed } from 'vue'
import type { Artifact } from '@/api/types'
import UiSelect, { type UiSelectOption } from '@/components/ui/UiSelect.vue'
import type { DiffLine } from '@/utils/diff'

const props = defineProps<{
  versions: Artifact[]
  currentArtifactId: string | null
  baseId: string
  targetId: string
  lines: DiffLine[]
  stats: { added: number; removed: number }
}>()

const emit = defineEmits<{
  'update:baseId': [id: string]
  'update:targetId': [id: string]
}>()

const versionOptions = computed<UiSelectOption[]>(() =>
  props.versions.map((v) => ({
    value: v.id,
    label: `v${v.version}${props.currentArtifactId === v.id ? ' (当前)' : ''}`,
  })),
)
</script>

<template>
  <div class="canvas-diff">
    <div v-if="versions.length < 2" class="canvas-diff__single">
      当前系列只有 1 个版本；保存编辑或 AI 局部改写后即可进行版本对比。
    </div>
    <template v-else>
      <div class="canvas-diff__controls">
        <label class="canvas-diff__select-wrap">
          <span>基准</span>
          <UiSelect
            :model-value="baseId"
            :options="versionOptions"
            compact
            aria-label="基准版本"
            @update:model-value="emit('update:baseId', $event)"
          />
        </label>
        <span class="canvas-diff__arrow">→</span>
        <label class="canvas-diff__select-wrap">
          <span>对比</span>
          <UiSelect
            :model-value="targetId"
            :options="versionOptions"
            compact
            aria-label="对比版本"
            @update:model-value="emit('update:targetId', $event)"
          />
        </label>
        <span class="canvas-diff__summary num">
          <em class="diff-stat--add">+{{ stats.added }}</em>
          <em class="diff-stat--del">-{{ stats.removed }}</em>
        </span>
      </div>

      <div class="diff-lines">
        <div
          v-for="(line, idx) in lines"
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
    </template>
  </div>
</template>

<style scoped>
.canvas-diff {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.canvas-diff__single {
  padding: 20px;
  border: 1px dashed var(--rule-strong);
  border-radius: var(--radius);
  color: var(--text-muted);
  font-size: var(--text-sm);
  text-align: center;
}

.canvas-diff__controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.canvas-diff__select-wrap {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.canvas-diff__arrow {
  color: var(--text-faint);
}

.canvas-diff__summary {
  margin-left: auto;
  display: inline-flex;
  gap: 8px;
  font-size: var(--text-xs);
}

.diff-stat--add {
  font-style: normal;
  color: var(--tone-green);
}

.diff-stat--del {
  font-style: normal;
  color: var(--tone-red);
}

.diff-lines {
  border: 1px solid var(--rule);
  border-radius: var(--radius);
  overflow: auto;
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
