<script setup lang="ts">
withDefaults(
  defineProps<{
    variant?: 'line' | 'card' | 'list'
    rows?: number
    height?: string
  }>(),
  {
    variant: 'list',
    rows: 4,
    height: undefined,
  },
)
</script>

<template>
  <div
    class="ui-skeleton"
    :class="`ui-skeleton--${variant}`"
    role="status"
    aria-busy="true"
    aria-label="加载中"
  >
    <template v-if="variant === 'line'">
      <span
        v-for="idx in rows"
        :key="idx"
        class="ui-skeleton__bar"
        :style="{
          height: height ?? '14px',
          width: idx === rows && rows > 1 ? '64%' : '100%',
        }"
      />
    </template>

    <template v-else-if="variant === 'card'">
      <div
        v-for="idx in rows"
        :key="idx"
        class="ui-skeleton__card"
        :style="height ? { minHeight: height } : undefined"
      >
        <span class="ui-skeleton__bar" style="width: 48%; height: 15px" />
        <span class="ui-skeleton__bar" style="width: 92%; height: 12px" />
        <span class="ui-skeleton__bar" style="width: 72%; height: 12px" />
      </div>
    </template>

    <template v-else>
      <div v-for="idx in rows" :key="idx" class="ui-skeleton__row">
        <span class="ui-skeleton__bar" style="width: 42%; height: 14px" />
        <span class="ui-skeleton__bar" style="width: 14%; height: 14px" />
        <span class="ui-skeleton__bar" style="width: 16%; height: 14px" />
      </div>
    </template>
  </div>
</template>
