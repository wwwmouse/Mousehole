<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    values: number[]
    labels: string[]
    format?: (value: number) => string
  }>(),
  { format: (value: number) => String(value) },
)

function niceCeiling(value: number): number {
  if (value <= 10) return Math.max(4, Math.ceil((value * 1.2) / 2) * 2)
  const magnitude = 10 ** Math.floor(Math.log10(value))
  const step = magnitude / 2
  return Math.ceil((value * 1.18) / step) * step
}

const maxRaw = computed(() => Math.max(0, ...props.values))
const maxValue = computed(() => niceCeiling(maxRaw.value))
const midValue = computed(() => Math.round(maxValue.value / 2))

function compact(value: number): string {
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(1)}m`
  if (value >= 1_000) return `${(value / 1_000).toFixed(value >= 10_000 ? 0 : 1)}k`
  return String(value)
}

function barHeight(value: number): string {
  const ratio = value / maxValue.value
  return `${Math.max(4, Math.round(ratio * 100))}%`
}

function isPeak(value: number): boolean {
  return maxRaw.value > 0 && value === maxRaw.value
}
</script>

<template>
  <div class="bar-chart" role="img" aria-label="近 7 天统计柱状图">
    <div class="bar-chart__axis num" aria-hidden="true">
      <span>{{ compact(maxValue) }}</span>
      <span>{{ compact(midValue) }}</span>
      <span>0</span>
    </div>

    <div class="bar-chart__plot">
      <div class="bar-chart__grid" aria-hidden="true">
        <span />
        <span />
        <span />
      </div>
      <div class="bar-chart__bars">
        <div
          v-for="(value, index) in values"
          :key="labels[index] ?? index"
          class="bar-chart__item"
          tabindex="0"
        >
          <span class="bar-chart__tooltip num">
            {{ labels[index] }} · {{ format(value) }}
          </span>
          <div class="bar-chart__track">
            <div
              class="bar-chart__bar"
              :class="{ 'bar-chart__bar--peak': isPeak(value) }"
              :style="{ height: barHeight(value), '--bar-i': index }"
            />
          </div>
          <span class="bar-chart__label num">{{ labels[index] }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.bar-chart {
  display: flex;
  flex: 1;
  gap: 12px;
  min-height: 172px;
  padding-top: 8px;
}

.bar-chart__axis {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  width: 36px;
  padding-bottom: 24px;
  font-size: 11px;
  line-height: 1;
  color: var(--text-faint);
  text-align: right;
}

.bar-chart__plot {
  position: relative;
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
}

.bar-chart__grid {
  position: absolute;
  inset: 0 0 24px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  pointer-events: none;
}

.bar-chart__grid span {
  width: 100%;
  border-top: 1px dashed var(--rule);
}

.bar-chart__bars {
  display: flex;
  flex: 1;
  align-items: stretch;
  gap: 10px;
  min-height: 0;
}

.bar-chart__item {
  position: relative;
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  height: 100%;
  border-radius: var(--radius-sm);
  outline: none;
  transition: background-color var(--dur-1) var(--ease-soft);
}

.bar-chart__item:hover {
  background: var(--bg-subtle);
}

.bar-chart__tooltip {
  position: absolute;
  bottom: calc(100% + 6px);
  left: 50%;
  z-index: var(--z-popover);
  padding: 5px 10px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-pill);
  background: var(--bg-elevated);
  color: var(--text);
  font-size: 11.5px;
  font-weight: 500;
  white-space: nowrap;
  box-shadow: var(--shadow-md);
  opacity: 0;
  visibility: hidden;
  transform: translate(-50%, 6px) scale(0.95);
  transition:
    opacity 160ms var(--ease-out),
    transform 210ms var(--ease-spring),
    visibility 160ms;
  pointer-events: none;
}

.bar-chart__item:hover .bar-chart__tooltip,
.bar-chart__item:focus-visible .bar-chart__tooltip {
  opacity: 1;
  visibility: visible;
  transform: translate(-50%, 0) scale(1);
}

.bar-chart__track {
  display: flex;
  flex: 1;
  justify-content: center;
  align-items: flex-end;
  width: 100%;
  min-height: 0;
  padding: 0 2px;
}

.bar-chart__bar {
  width: 62%;
  max-width: 38px;
  min-height: 4px;
  border-radius: 7px 7px 2px 2px;
  background: linear-gradient(
    180deg,
    rgba(var(--accent-rgb), 0.42) 0%,
    rgba(var(--accent-rgb), 0.18) 100%
  );
  transform-origin: bottom center;
  animation: bar-grow 520ms var(--ease-spring) both;
  animation-delay: calc(var(--bar-i, 0) * 55ms);
  transition:
    height 340ms var(--ease-out),
    background 160ms var(--ease-soft),
    transform 180ms var(--ease-spring),
    box-shadow 180ms var(--ease-soft);
}

.bar-chart__bar--peak {
  background: linear-gradient(180deg, var(--accent) 0%, var(--tone-violet) 100%);
  box-shadow: 0 6px 18px -6px rgba(var(--accent-rgb), 0.55);
}

.bar-chart__item:hover .bar-chart__bar {
  background: linear-gradient(180deg, var(--accent-hover) 0%, var(--accent) 100%);
  transform: scaleX(1.06);
}

.bar-chart__label {
  height: 24px;
  padding-top: 8px;
  font-size: 11px;
  line-height: 1;
  color: var(--text-muted);
  text-align: center;
  white-space: nowrap;
}

@keyframes bar-grow {
  from {
    opacity: 0;
    transform: scaleY(0.15);
  }
  to {
    opacity: 1;
    transform: scaleY(1);
  }
}
</style>
