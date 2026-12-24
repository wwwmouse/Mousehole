<script setup lang="ts">
import { computed } from 'vue'

export interface StatsBarDetail {
  dateLabel: string
  primary: string
  secondary?: string
  tag?: string
}

const props = withDefaults(
  defineProps<{
    values: number[]
    labels: string[]
    format?: (value: number) => string
    details?: StatsBarDetail[]
  }>(),
  {
    format: (value: number) => String(value),
    details: undefined,
  },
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

function detailFor(index: number, value: number): StatsBarDetail {
  const provided = props.details?.[index]
  if (provided) return provided
  return {
    dateLabel: props.labels[index] ?? '',
    primary: props.format(value),
    tag: isPeak(value) ? '峰值' : undefined,
  }
}

function alignClass(index: number): string {
  if (index === 0) return 'bar-chart__tooltip--start'
  if (index === props.values.length - 1) return 'bar-chart__tooltip--end'
  return ''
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
          <div
            class="bar-chart__tooltip"
            :class="alignClass(index)"
            role="tooltip"
          >
            <div class="bar-tip__head">
              <span class="bar-tip__date">{{ detailFor(index, value).dateLabel }}</span>
              <span
                v-if="detailFor(index, value).tag"
                class="bar-tip__tag"
                :class="{ 'bar-tip__tag--peak': detailFor(index, value).tag === '峰值' }"
              >
                {{ detailFor(index, value).tag }}
              </span>
            </div>
            <div class="bar-tip__main">
              <span
                class="bar-tip__dot"
                :class="{ 'bar-tip__dot--peak': isPeak(value) }"
                aria-hidden="true"
              />
              <strong class="bar-tip__value num">{{ detailFor(index, value).primary }}</strong>
            </div>
            <p v-if="detailFor(index, value).secondary" class="bar-tip__sub">
              {{ detailFor(index, value).secondary }}
            </p>
          </div>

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
  cursor: default;
  transition: background-color var(--dur-1) var(--ease-soft);
}

.bar-chart__item:hover,
.bar-chart__item:focus-visible {
  background: var(--bg-subtle);
}

/* Spotlight focus: gently dim sibling bars when inspecting one column */
.bar-chart__bars:hover .bar-chart__item:not(:hover) .bar-chart__bar {
  opacity: 0.48;
}

.bar-chart__tooltip {
  position: absolute;
  bottom: calc(100% + 10px);
  left: 50%;
  z-index: var(--z-popover);
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 148px;
  padding: 10px 12px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius);
  background: var(--bg-elevated);
  color: var(--text);
  box-shadow: var(--shadow-md), var(--surface-edge);
  opacity: 0;
  visibility: hidden;
  transform: translate(-50%, 6px) scale(0.96);
  transform-origin: bottom center;
  transition:
    opacity 150ms var(--ease-out),
    transform 200ms var(--ease-spring),
    visibility 150ms;
  pointer-events: none;
  white-space: nowrap;
}

.bar-chart__tooltip::after {
  content: '';
  position: absolute;
  top: 100%;
  left: 50%;
  width: 9px;
  height: 9px;
  border-right: 1px solid var(--rule-strong);
  border-bottom: 1px solid var(--rule-strong);
  background: var(--bg-elevated);
  transform: translate(-50%, -4.5px) rotate(45deg);
}

.bar-chart__tooltip--start {
  left: 0;
  transform: translate(0, 6px) scale(0.96);
  transform-origin: bottom left;
}

.bar-chart__tooltip--start::after {
  left: 24px;
}

.bar-chart__tooltip--end {
  left: auto;
  right: 0;
  transform: translate(0, 6px) scale(0.96);
  transform-origin: bottom right;
}

.bar-chart__tooltip--end::after {
  left: auto;
  right: 20px;
  transform: translate(0, -4.5px) rotate(45deg);
}

.bar-chart__item:hover .bar-chart__tooltip,
.bar-chart__item:focus-visible .bar-chart__tooltip {
  opacity: 1;
  visibility: visible;
  transform: translate(-50%, 0) scale(1);
}

.bar-chart__item:hover .bar-chart__tooltip--start,
.bar-chart__item:focus-visible .bar-chart__tooltip--start,
.bar-chart__item:hover .bar-chart__tooltip--end,
.bar-chart__item:focus-visible .bar-chart__tooltip--end {
  transform: translate(0, 0) scale(1);
}

.bar-tip__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.bar-tip__date {
  font-size: 11.5px;
  font-weight: 500;
  color: var(--text-muted);
}

.bar-tip__tag {
  padding: 1px 6px;
  border-radius: var(--radius-pill);
  border: 1px solid var(--accent-border);
  background: var(--accent-soft);
  color: var(--accent);
  font-size: 10.5px;
  font-weight: 600;
  line-height: 1.4;
}

.bar-tip__tag--peak {
  border-color: var(--tone-violet-border);
  background: var(--tone-violet-soft);
  color: var(--tone-violet);
}

.bar-tip__main {
  display: flex;
  align-items: center;
  gap: 7px;
}

.bar-tip__dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--accent);
  flex-shrink: 0;
}

.bar-tip__dot--peak {
  background: linear-gradient(135deg, var(--accent), var(--tone-violet));
}

.bar-tip__value {
  font-size: 14px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  line-height: 1.2;
  color: var(--text);
}

.bar-tip__sub {
  margin: 0;
  padding-top: 4px;
  border-top: 1px solid var(--rule);
  font-size: 11px;
  line-height: 1.35;
  color: var(--text-muted);
  font-variant-numeric: tabular-nums;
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
    rgba(var(--accent-rgb), 0.44) 0%,
    rgba(var(--accent-rgb), 0.16) 100%
  );
  transform-origin: bottom center;
  animation: bar-grow 520ms var(--ease-spring) both;
  animation-delay: calc(var(--bar-i, 0) * 55ms);
  transition:
    height 340ms var(--ease-out),
    background 160ms var(--ease-soft),
    opacity 160ms var(--ease-soft),
    transform 180ms var(--ease-spring),
    box-shadow 180ms var(--ease-soft);
}

.bar-chart__bar--peak {
  background: linear-gradient(180deg, var(--accent) 0%, var(--tone-violet) 100%);
  box-shadow: 0 6px 18px -6px rgba(var(--accent-rgb), 0.55);
}

.bar-chart__item:hover .bar-chart__bar,
.bar-chart__item:focus-visible .bar-chart__bar {
  background: linear-gradient(180deg, var(--accent-hover) 0%, var(--accent) 100%);
  transform: scaleX(1.06);
  box-shadow: 0 8px 20px -6px rgba(var(--accent-rgb), 0.48);
}

.bar-chart__label {
  height: 24px;
  padding-top: 8px;
  font-size: 11px;
  line-height: 1;
  color: var(--text-muted);
  text-align: center;
  white-space: nowrap;
  transition: color var(--dur-1) var(--ease-soft);
}

.bar-chart__item:hover .bar-chart__label,
.bar-chart__item:focus-visible .bar-chart__label {
  color: var(--text);
  font-weight: 600;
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
