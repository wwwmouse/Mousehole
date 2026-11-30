<script setup lang="ts">
import Modal from '@/components/Modal.vue'

withDefaults(
  defineProps<{
    open: boolean
    title: string
    message: string
    confirmLabel?: string
    cancelLabel?: string
    danger?: boolean
    busy?: boolean
    zIndex?: number
  }>(),
  {
    confirmLabel: '确认',
    cancelLabel: '取消',
    danger: false,
    busy: false,
    zIndex: 180,
  },
)

const emit = defineEmits<{ confirm: []; close: [] }>()
</script>

<template>
  <Modal
    :open="open"
    :title="title"
    :dismissible="!busy"
    width="460px"
    :z-index="zIndex"
    @close="emit('close')"
  >
    <p class="confirm-message">{{ message }}</p>
    <slot />
    <template #footer>
      <button type="button" class="btn btn--ghost" :disabled="busy" @click="emit('close')">
        {{ cancelLabel }}
      </button>
      <button
        type="button"
        class="btn"
        :class="danger ? 'btn--danger' : 'btn--primary'"
        :disabled="busy"
        @click="emit('confirm')"
      >
        <span v-if="busy" class="spinner spinner--sm" aria-hidden="true" />
        {{ confirmLabel }}
      </button>
    </template>
  </Modal>
</template>
<style scoped>
/* ConfirmDialog — Aurora Glass
   The dialog shell is Modal.vue; the confirm copy is a quiet inset line so it
   reads as part of the dark glass panel. No text shadows. */

.confirm-message {
  position: relative;
  margin: 0;
  padding: 2px 0 2px 14px;
  border-left: 2px solid rgba(122, 162, 255, 0.45);
  color: var(--text-secondary);
  font-size: 13px;
  line-height: 1.72;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
</style>
