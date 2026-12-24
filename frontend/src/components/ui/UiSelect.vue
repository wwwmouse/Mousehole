<script setup lang="ts">
import { computed } from 'vue'
import { Check, ChevronDown } from 'lucide-vue-next'
import {
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectItemIndicator,
  SelectItemText,
  SelectLabel,
  SelectPortal,
  SelectRoot,
  SelectTrigger,
  SelectValue,
  SelectViewport,
} from 'reka-ui'

export interface UiSelectOption {
  value: string
  label: string
  disabled?: boolean
  group?: string
}

const EMPTY_SENTINEL = '__ui_select_empty__'

const props = withDefaults(
  defineProps<{
    modelValue: string
    options: UiSelectOption[]
    placeholder?: string
    ariaLabel?: string
    disabled?: boolean
    compact?: boolean
    id?: string
  }>(),
  {
    placeholder: '请选择…',
    ariaLabel: undefined,
    disabled: false,
    compact: false,
    id: undefined,
  },
)

const emit = defineEmits<{
  'update:modelValue': [value: string]
  change: [value: string]
}>()

function encodeValue(val: string): string {
  return val === '' ? EMPTY_SENTINEL : val
}

function decodeValue(val: string): string {
  return val === EMPTY_SENTINEL ? '' : val
}

const internalValue = computed({
  get: () => encodeValue(props.modelValue),
  set: (next: string) => {
    const decoded = decodeValue(next)
    emit('update:modelValue', decoded)
    emit('change', decoded)
  },
})

const groupedOptions = computed(() => {
  const ungrouped: UiSelectOption[] = []
  const groupMap = new Map<string, UiSelectOption[]>()
  for (const option of props.options) {
    if (!option.group) {
      ungrouped.push(option)
      continue
    }
    const list = groupMap.get(option.group) ?? []
    list.push(option)
    groupMap.set(option.group, list)
  }
  return {
    ungrouped,
    groups: Array.from(groupMap.entries()).map(([label, items]) => ({ label, items })),
  }
})

const selectedLabel = computed(() => {
  const found = props.options.find((opt) => opt.value === props.modelValue)
  return found?.label ?? ''
})
</script>

<template>
  <SelectRoot v-model="internalValue" :disabled="disabled">
    <SelectTrigger
      :id="id"
      class="ui-select-trigger"
      :class="{ 'ui-select-trigger--compact': compact }"
      :aria-label="ariaLabel"
    >
      <SelectValue class="ui-select-value" :placeholder="placeholder">
        {{ selectedLabel || placeholder }}
      </SelectValue>
      <ChevronDown class="ui-select-icon" :size="14" aria-hidden="true" />
    </SelectTrigger>

    <SelectPortal>
      <SelectContent
        class="ui-select-content"
        position="popper"
        :side-offset="6"
        :collision-padding="10"
      >
        <SelectViewport class="ui-select-viewport">
          <SelectItem
            v-for="opt in groupedOptions.ungrouped"
            :key="encodeValue(opt.value)"
            :value="encodeValue(opt.value)"
            :disabled="opt.disabled"
            class="ui-select-item"
          >
            <SelectItemText class="ui-select-item__text">{{ opt.label }}</SelectItemText>
            <SelectItemIndicator class="ui-select-item__indicator">
              <Check :size="13" aria-hidden="true" />
            </SelectItemIndicator>
          </SelectItem>

          <SelectGroup v-for="grp in groupedOptions.groups" :key="grp.label" class="ui-select-group">
            <SelectLabel class="ui-select-label">{{ grp.label }}</SelectLabel>
            <SelectItem
              v-for="opt in grp.items"
              :key="encodeValue(opt.value)"
              :value="encodeValue(opt.value)"
              :disabled="opt.disabled"
              class="ui-select-item"
            >
              <SelectItemText class="ui-select-item__text">{{ opt.label }}</SelectItemText>
              <SelectItemIndicator class="ui-select-item__indicator">
                <Check :size="13" aria-hidden="true" />
              </SelectItemIndicator>
            </SelectItem>
          </SelectGroup>
        </SelectViewport>
      </SelectContent>
    </SelectPortal>
  </SelectRoot>
</template>
