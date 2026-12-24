<script setup lang="ts">
import {
  TooltipArrow,
  TooltipContent,
  TooltipPortal,
  TooltipRoot,
  TooltipTrigger,
} from 'reka-ui'

withDefaults(
  defineProps<{
    content: string
    side?: 'top' | 'right' | 'bottom' | 'left'
    sideOffset?: number
    disabled?: boolean
  }>(),
  {
    side: 'top',
    sideOffset: 6,
    disabled: false,
  },
)
</script>

<template>
  <TooltipRoot :disabled="disabled || !content">
    <TooltipTrigger as-child>
      <slot />
    </TooltipTrigger>
    <TooltipPortal>
      <TooltipContent
        v-if="!disabled && content"
        class="ui-tooltip-content"
        :side="side"
        :side-offset="sideOffset"
        :collision-padding="8"
      >
        {{ content }}
        <TooltipArrow class="ui-tooltip-arrow" :width="8" :height="4" />
      </TooltipContent>
    </TooltipPortal>
  </TooltipRoot>
</template>
