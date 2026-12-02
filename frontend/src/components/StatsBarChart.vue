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
  // 14% headroom keeps the highest day from touching the top rule.
  const ratio = value / maxValue.value
  return `${Math.max(1.5, Math.round(ratio * 100))}%`
}

function isPeak(value: number): boolean {
  return maxRaw.value > 0 && value === maxRaw.value
}
</script>

<template>
  <div class="bar-chart" role="img" aria-label="近 7 天统计柱状图">
    <div class="bar-chart__axis" aria-hidden="true">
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
          <span class="bar-chart__tooltip">
            {{ labels[index] }} · {{ format(value) }}
          </span>
          <div class="bar-chart__track">
            <div
              class="bar-chart__bar"
              :class="{ 'bar-chart__bar--peak': isPeak(value) }"
              :style="{ height: barHeight(value) }"
            >
              <span class="bar-chart__cap" aria-hidden="true" />
            </div>
          </div>
          <span class="bar-chart__label">{{ labels[index] }}</span>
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
  min-height: 210px;
  padding-top: 4px;
}

.bar-chart__axis {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  width: 34px;
  padding-bottom: 22px;
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.04em;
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
  inset: 0 0 22px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  pointer-events: none;
}

.bar-chart__grid span {
  width: 100%;
  border-top: 1px dashed rgba(255, 255, 255, 0.07);
}

.bar-chart__bars {
  display: flex;
  flex: 1;
  align-items: stretch;
  gap: 6px;
  min-height: 0;
}

.bar-chart__item {
  position: relative;
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  height: 100%;
  outline: none;
}

.bar-chart__tooltip {
  position: absolute;
  bottom: calc(100% + 8px);
  left: 50%;
  z-index: var(--z-popover);
  padding: 6px 9px;
  border: 1px solid var(--accent-border);
  border-radius: 8px;
  background: rgba(10, 13, 22, 0.94);
  color: var(--text);
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.02em;
  white-space: nowrap;
  box-shadow: 0 12px 32px -12px rgba(0, 0, 0, 0.9), 0 0 20px -8px rgba(122, 162, 255, 0.8);
  opacity: 0;
  visibility: hidden;
  transform: translate(-50%, 4px);
  transition:
    opacity var(--dur-2) var(--ease-soft),
    transform var(--dur-2) var(--ease-soft),
    visibility var(--dur-2);
  pointer-events: none;
}

.bar-chart__item:hover .bar-chart__tooltip,
.bar-chart__item:focus-visible .bar-chart__tooltip {
  opacity: 1;
  visibility: visible;
  transform: translate(-50%, 0);
}

.bar-chart__track {
  display: flex;
  flex: 1;
  justify-content: center;
  align-items: flex-end;
  width: 100%;
  min-height: 0;
}

.bar-chart__bar {
  position: relative;
  width: 64%;
  max-width: 44px;
  min-height: 3px;
  border-radius: 5px 5px 2px 2px;
  background: linear-gradient(
    180deg,
    rgba(122, 162, 255, 0.95) 0%,
    rgba(79, 124, 255, 0.55) 55%,
    rgba(34, 211, 238, 0.18) 100%
  );
  box-shadow:
    0 0 18px -6px rgba(79, 124, 255, 0.9),
    inset 0 1px 0 rgba(255, 255, 255, 0.4);
  transition:
    height 380ms var(--ease-out),
    filter var(--dur-2) var(--ease-soft),
    box-shadow var(--dur-2) var(--ease-soft);
}

.bar-chart__cap {
  position: absolute;
  inset: 0 0 auto;
  height: 2px;
  border-radius: 5px 5px 0 0;
  background: rgba(220, 235, 255, 0.9);
  box-shadow: 0 0 12px rgba(160, 200, 255, 0.9);
}

.bar-chart__bar--peak {
  background: linear-gradient(
    180deg,
    #9fd6ff 0%,
    rgba(96, 170, 255, 0.85) 45%,
    rgba(34, 211, 238, 0.3) 100%
  );
  box-shadow:
    0 0 26px -4px rgba(110, 231, 255, 0.75),
    inset 0 1px 0 rgba(255, 255, 255, 0.6);
}

.bar-chart__item:hover .bar-chart__bar {
  filter: brightness(1.18) saturate(1.1);
}

.bar-chart__label {
  height: 22px;
  padding-top: 7px;
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.02em;
  color: var(--text-muted);
  text-align: center;
  white-space: nowrap;
  transition: color var(--dur-2) var(--ease-soft);
}

.bar-chart__item:hover .bar-chart__label {
  color: var(--text);
}
</style>
