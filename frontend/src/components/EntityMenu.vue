<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import Modal from '@/components/Modal.vue'

const props = withDefaults(
  defineProps<{
    name: string
    kind: 'project' | 'task'
    archived: boolean
    busy?: boolean
  }>(),
  { busy: false },
)

const emit = defineEmits<{
  rename: [name: string]
  toggleArchive: []
  remove: []
}>()

const entityLabel = computed(() => (props.kind === 'project' ? '项目' : '任务'))
const renameTitle = computed(() => `重命名${entityLabel.value}`)
const nameLabel = computed(() => `${entityLabel.value}名称`)

const triggerRef = ref<HTMLButtonElement | null>(null)
const menuOpen = ref(false)
const popStyle = ref<{ top: string; left: string }>({ top: '0px', left: '0px' })

const renameOpen = ref(false)
const renameDraft = ref('')
const renameError = ref<string | null>(null)

const removeOpen = ref(false)

const MENU_WIDTH = 180
const MENU_HEIGHT = 132
const GAP = 6

function toggleMenu(): void {
  if (props.busy) return
  if (menuOpen.value) {
    menuOpen.value = false
    return
  }
  const trigger = triggerRef.value
  if (!trigger) return
  const rect = trigger.getBoundingClientRect()
  let left = rect.right - MENU_WIDTH
  left = Math.max(8, Math.min(left, window.innerWidth - MENU_WIDTH - 8))
  let top = rect.bottom + GAP
  if (top + MENU_HEIGHT > window.innerHeight - 8) {
    top = rect.top - GAP - MENU_HEIGHT
    if (top < 8) top = 8
  }
  popStyle.value = { top: `${Math.round(top)}px`, left: `${Math.round(left)}px` }
  menuOpen.value = true
}

function closeMenu(): void {
  menuOpen.value = false
}

function startRename(): void {
  closeMenu()
  renameDraft.value = props.name
  renameError.value = null
  renameOpen.value = true
}

function closeRename(): void {
  renameOpen.value = false
  renameError.value = null
}

function confirmRename(): void {
  const value = renameDraft.value.trim()
  if (!value) {
    renameError.value = `请填写${nameLabel.value}`
    return
  }
  closeRename()
  emit('rename', value)
}

function onToggleArchive(): void {
  closeMenu()
  emit('toggleArchive')
}

function startRemove(): void {
  closeMenu()
  removeOpen.value = true
}

function confirmRemove(): void {
  removeOpen.value = false
  emit('remove')
}

function onDocumentClick(event: MouseEvent): void {
  if (!menuOpen.value) return
  const target = event.target as Node | null
  if (target && triggerRef.value?.contains(target)) return
  closeMenu()
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape' && menuOpen.value) closeMenu()
}

onMounted(() => {
  window.addEventListener('click', onDocumentClick)
  window.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  window.removeEventListener('click', onDocumentClick)
  window.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <div class="entity-menu">
    <button
      ref="triggerRef"
      type="button"
      class="entity-menu__trigger"
      :class="{ 'entity-menu__trigger--active': menuOpen }"
      :disabled="busy"
      aria-haspopup="menu"
      :aria-expanded="menuOpen"
      :aria-label="`${entityLabel}操作`"
      title="更多操作"
      @click.stop.prevent="toggleMenu"
    >
      <AppIcon name="more" :size="16" />
    </button>

    <Teleport to="body">
      <Transition name="entity-menu">
        <div v-if="menuOpen" class="entity-menu__pop" :style="popStyle" role="menu" data-glow @click.stop>
          <button type="button" role="menuitem" class="entity-menu__item" @click="startRename">
            <AppIcon name="edit" :size="14" />
            重命名
          </button>
          <button type="button" role="menuitem" class="entity-menu__item" @click="onToggleArchive">
            <AppIcon name="archive" :size="14" />
            {{ archived ? '取消归档' : '归档' }}
          </button>
          <button
            type="button"
            role="menuitem"
            class="entity-menu__item entity-menu__item--danger"
            @click="startRemove"
          >
            <AppIcon name="trash" :size="14" />
            删除
          </button>
        </div>
      </Transition>
    </Teleport>

    <Modal
      :open="renameOpen"
      :title="renameTitle"
      width="460px"
      :dismissible="!busy"
      @close="closeRename"
    >
      <form class="entity-menu__form" @submit.prevent="confirmRename">
        <label class="field">
          <span class="field__label">{{ nameLabel }}</span>
          <input
            v-model="renameDraft"
            class="input"
            type="text"
            maxlength="200"
            :placeholder="name"
            autofocus
          />
        </label>
        <p v-if="renameError" class="form-error">{{ renameError }}</p>
      </form>

      <template #footer>
        <button type="button" class="btn btn--ghost" :disabled="busy" @click="closeRename">取消</button>
        <button type="button" class="btn btn--primary" :disabled="busy" @click="confirmRename">确定</button>
      </template>
    </Modal>

    <ConfirmDialog
      :open="removeOpen"
      title="删除确认"
      :message="`确定删除「${name}」吗？此操作不可撤销。`"
      confirm-label="删除"
      danger
      :busy="busy"
      @close="removeOpen = false"
      @confirm="confirmRemove"
    />
  </div>
</template>
<style scoped>
/* EntityMenu — Aurora Glass
   Ghost icon trigger, dark glass popover teleported to body, hairline
   separator above the tinted danger item. */

.entity-menu {
  position: relative;
  display: inline-flex;
  flex-shrink: 0;
}

.entity-menu__trigger {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  padding: 0;
  border: 1px solid transparent;
  border-radius: 8px;
  background: transparent;
  color: var(--text-muted);
  cursor: pointer;
  transition:
    background var(--dur-1) var(--ease-soft),
    border-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft),
    box-shadow var(--dur-2) var(--ease-soft);
}

.entity-menu__trigger:hover {
  border-color: rgba(255, 255, 255, 0.09);
  background: rgba(255, 255, 255, 0.06);
  color: var(--text);
}

.entity-menu__trigger--active {
  border-color: var(--accent-border);
  background: rgba(122, 162, 255, 0.14);
  color: var(--accent-hover);
  box-shadow:
    0 0 0 1px rgba(122, 162, 255, 0.1),
    0 0 20px -10px rgba(122, 162, 255, 0.9);
}

.entity-menu__trigger:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.entity-menu__trigger:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

/* -------------------------------- popover -------------------------------- */

.entity-menu__pop {
  position: fixed;
  z-index: 200;
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 180px;
  padding: 5px;
  border: 1px solid rgba(255, 255, 255, 0.11);
  border-radius: 12px;
  background:
    linear-gradient(
      160deg,
      rgba(255, 255, 255, 0.07) 0%,
      rgba(255, 255, 255, 0.02) 52%,
      rgba(255, 255, 255, 0.008) 100%
    ),
    rgba(11, 14, 23, 0.95);
  box-shadow:
    var(--shadow-lg),
    0 0 0 1px rgba(122, 162, 255, 0.07),
    inset 0 1px 0 rgba(255, 255, 255, 0.08);
  backdrop-filter: blur(var(--glass-blur)) saturate(140%);
  -webkit-backdrop-filter: blur(var(--glass-blur)) saturate(140%);
}

.entity-menu__item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 9px;
  width: 100%;
  padding: 8px 10px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--text-secondary);
  font-size: 12.5px;
  text-align: left;
  cursor: pointer;
  transition:
    background var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.entity-menu__item svg {
  flex-shrink: 0;
  color: var(--text-faint);
  transition: color var(--dur-1) var(--ease-soft);
}

.entity-menu__item:hover {
  background: rgba(122, 162, 255, 0.12);
  color: var(--text);
}

.entity-menu__item:hover svg {
  color: var(--accent-hover);
}

.entity-menu__item:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: -2px;
  border-radius: 7px;
}

/* hairline separator above the destructive action */
.entity-menu__item--danger {
  margin-top: 4px;
  color: var(--danger);
}

.entity-menu__item--danger::before {
  content: '';
  position: absolute;
  top: -3px;
  left: 8px;
  right: 8px;
  height: 1px;
  background: rgba(255, 255, 255, 0.07);
  pointer-events: none;
}

.entity-menu__item--danger svg {
  color: rgba(251, 113, 133, 0.75);
}

.entity-menu__item--danger:hover {
  background: rgba(251, 113, 133, 0.14);
  color: var(--danger);
}

.entity-menu__item--danger:hover svg {
  color: var(--danger);
}

/* --------------------------------- forms --------------------------------- */

.entity-menu__form {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.field__label {
  font-family: var(--font-mono);
  font-size: 9px;
  font-weight: 500;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: var(--text-faint);
}

.form-error {
  margin: 0;
  font-family: var(--font-mono);
  font-size: 10px;
  letter-spacing: 0.04em;
  color: var(--danger);
}

/* -------------------------------- motion --------------------------------- */

.entity-menu-enter-active,
.entity-menu-leave-active {
  transition:
    opacity var(--dur-2) var(--ease-soft),
    transform var(--dur-2) var(--ease-soft);
}

.entity-menu-enter-from,
.entity-menu-leave-to {
  opacity: 0;
  transform: translateY(-4px) scale(0.985);
}

@media (prefers-reduced-motion: reduce) {
  .entity-menu-enter-active,
  .entity-menu-leave-active {
    transition: none;
  }
}
</style>
