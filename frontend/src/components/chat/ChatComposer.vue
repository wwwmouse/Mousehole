<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import ModelControls from '@/components/ModelControls.vue'
import type { ModelInfo, Skill, Task, TaskAvailableFile } from '@/api/types'
import { SUPPORTED_FILE_ACCEPT } from '@/utils/fileTypes'

const props = defineProps<{
  input: string
  mode: 'chat' | 'work'
  hasModel: boolean
  sending: boolean
  uploading: boolean
  task: Task
  models: ModelInfo[]
  extraFiles: TaskAvailableFile[]
  selectedSkill: Skill | null
  librarySkills: Skill[]
  skillPickerOpen: boolean
}>()

const emit = defineEmits<{
  'update:input': [value: string]
  'update:mode': [value: 'chat' | 'work']
  'update:skillPickerOpen': [value: boolean]
  send: []
  stop: []
  'upload-file': [file: File]
  'remove-extra': [item: TaskAvailableFile]
  'open-skill-picker': []
  'choose-skill': [skill: Skill]
  'clear-skill': []
  'go-skill-library': []
  'task-updated': [task: Task]
  'notify-error': [message: string]
}>()

const menuOpen = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)
const inputRef = ref<HTMLTextAreaElement | null>(null)

const selectedSkillId = computed(() => props.selectedSkill?.id ?? '')
const selectedSkillLabel = computed(() => props.selectedSkill?.name ?? '')

function resizeInput(): void {
  const el = inputRef.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 160)}px`
}

function resetHeight(): void {
  const el = inputRef.value
  if (!el) return
  el.style.height = 'auto'
}

function onInput(event: Event): void {
  const target = event.target as HTMLTextAreaElement
  emit('update:input', target.value)
  resizeInput()
}

function toggleMenu(): void {
  menuOpen.value = !menuOpen.value
}

function closeMenus(): void {
  menuOpen.value = false
  emit('update:skillPickerOpen', false)
}

function pickFile(): void {
  fileInput.value?.click()
}

function onFileSelected(event: Event): void {
  const inputEl = event.target as HTMLInputElement
  const file = inputEl.files?.[0]
  inputEl.value = ''
  if (!file) return
  emit('upload-file', file)
}

function chooseSkill(skill: Skill): void {
  emit('choose-skill', skill)
  menuOpen.value = false
}

function goSkillLibrary(): void {
  menuOpen.value = false
  emit('go-skill-library')
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    emit('send')
  }
}

function onClickOutside(event: MouseEvent): void {
  const target = event.target as HTMLElement | null
  if (target?.closest('.composer')) return
  closeMenus()
}

onMounted(() => {
  document.addEventListener('click', onClickOutside)
})

onBeforeUnmount(() => {
  document.removeEventListener('click', onClickOutside)
})

defineExpose({
  closeMenus,
  resetHeight,
})
</script>

<template>
  <div class="composer">
    <div v-if="extraFiles.length || selectedSkill" class="composer__chips">
      <span v-for="item in extraFiles" :key="item.file.id" class="chip chip--file">
        <AppIcon name="file" :size="11" />
        {{ item.file.filename }}
        <button
          type="button"
          class="chip__close"
          title="移除临时引用"
          @click="emit('remove-extra', item)"
        >
          <AppIcon name="close" :size="10" />
        </button>
      </span>
      <span v-if="selectedSkill" class="chip chip--skill">
        <AppIcon name="sparkles" :size="11" />
        {{ selectedSkillLabel }}
        <button
          type="button"
          class="chip__close"
          title="取消选择"
          @click="emit('clear-skill')"
        >
          <AppIcon name="close" :size="10" />
        </button>
      </span>
    </div>

    <div class="composer__box">
      <textarea
        ref="inputRef"
        :value="input"
        class="composer__input"
        rows="2"
        :placeholder="hasModel ? '输入消息…（Enter 发送，Shift+Enter 换行）' : '请先配置模型'"
        :disabled="sending"
        aria-label="对话输入框"
        @input="onInput"
        @keydown="onKeydown"
      />
      <div class="composer__bar">
        <div class="composer__left">
          <button
            type="button"
            class="composer__plus"
            title="添加文件 / 引用 Skill"
            :disabled="sending"
            @click.stop="toggleMenu"
          >
            <AppIcon name="plus" :size="15" />
          </button>
          <div v-if="menuOpen" class="composer__menu" @click.stop>
            <button type="button" class="composer__menu-item" @click="pickFile">
              <AppIcon name="upload" :size="14" />
              上传文件（临时引用）
            </button>
            <button type="button" class="composer__menu-item" @click="emit('open-skill-picker')">
              <AppIcon name="sparkles" :size="14" />
              引用 Skill
            </button>
            <button type="button" class="composer__menu-item" @click="goSkillLibrary">
              <AppIcon name="library" :size="14" />
              管理 Skill Library
            </button>
          </div>
          <input
            ref="fileInput"
            class="hidden-input"
            type="file"
            :accept="SUPPORTED_FILE_ACCEPT"
            @change="onFileSelected"
          />
          <span v-if="uploading" class="composer__hint">上传中…</span>
          <ModelControls
            :task="task"
            :models="models"
            @task-updated="emit('task-updated', $event)"
            @notify="emit('notify-error', $event)"
          />
        </div>
        <div class="composer__right">
          <div class="composer__mode" role="group" aria-label="对话模式">
            <button
              type="button"
              class="composer__mode-btn"
              :class="{ 'composer__mode-btn--active': mode === 'chat' }"
              :aria-pressed="mode === 'chat'"
              :disabled="sending"
              title="对话模式：不调用工具，适合问答与讨论"
              @click="emit('update:mode', 'chat')"
            >
              对话
            </button>
            <button
              type="button"
              class="composer__mode-btn"
              :class="{ 'composer__mode-btn--active': mode === 'work' }"
              :aria-pressed="mode === 'work'"
              :disabled="sending"
              title="工作模式：可调用工具（读取文件 / 保存成果 / 启动执行），由模型自行判断"
              @click="emit('update:mode', 'work')"
            >
              工作
            </button>
          </div>
          <button v-if="sending" type="button" class="btn btn--ghost btn--sm" @click="emit('stop')">
            停止
          </button>
          <button
            v-else
            type="button"
            class="btn btn--primary btn--sm"
            :disabled="!input.trim() || !hasModel"
            @click="emit('send')"
          >
            <AppIcon name="send" :size="14" />
            发送
          </button>
        </div>
      </div>
    </div>

    <div v-if="skillPickerOpen" class="skill-picker" @click.stop>
      <header class="skill-picker__head">
        <span>引用 Skill</span>
        <button
          type="button"
          class="btn btn--ghost btn--sm"
          @click="emit('update:skillPickerOpen', false)"
        >
          关闭
        </button>
      </header>
      <p class="skill-picker__label">从 Skill Library 选择（仅对下一条消息生效）</p>
      <ul class="skill-picker__list">
        <li v-for="skill in librarySkills" :key="skill.id" class="skill-picker__row">
          <button
            type="button"
            class="skill-picker__pick"
            :class="{ 'skill-picker__pick--active': selectedSkillId === skill.id }"
            @click="chooseSkill(skill)"
          >
            <span class="skill-picker__name">{{ skill.name }}</span>
            <span class="skill-picker__desc">{{ skill.description }}</span>
          </button>
          <span v-if="selectedSkillId === skill.id" class="chip chip--muted">已选</span>
        </li>
      </ul>
    </div>
  </div>
</template>

<style scoped>
.composer {
  position: relative;
  margin-top: 2px;
  padding-top: 4px;
}

.composer__chips {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-bottom: 7px;
}

.chip--file,
.chip--skill {
  max-width: 100%;
  color: var(--text-secondary);
}

.chip--skill {
  border-color: rgba(196, 168, 255, 0.34);
  background: rgba(196, 168, 255, 0.1);
  color: #d8c8ff;
}

.chip__close {
  display: grid;
  place-items: center;
  width: 15px;
  height: 15px;
  margin-right: -4px;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.08);
  color: var(--text-muted);
  cursor: pointer;
}

.chip__close:hover {
  background: rgba(251, 113, 133, 0.24);
  color: #ffd9df;
}

.composer__box {
  display: flex;
  flex-direction: column;
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 14px;
  background: rgba(6, 8, 14, 0.55);
  transition:
    border-color var(--dur-2) var(--ease-soft),
    box-shadow var(--dur-2) var(--ease-soft),
    background var(--dur-2) var(--ease-soft);
}

.composer__box:focus-within {
  border-color: rgba(217, 164, 65, 0.55);
  background: rgba(8, 11, 20, 0.72);
  box-shadow:
    0 0 0 3px rgba(217, 164, 65, 0.14),
    0 0 30px -8px rgba(217, 164, 65, 0.55);
}

.composer__input {
  width: 100%;
  min-height: 46px;
  max-height: 168px;
  padding: 12px 14px 4px;
  border: 0;
  background: transparent;
  color: var(--text);
  font-size: 13.5px;
  line-height: 1.6;
  resize: none;
  outline: none;
}

.composer__input::placeholder {
  color: var(--text-faint);
}

.composer__bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 6px 8px 8px 10px;
}

.composer__left,
.composer__right {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.composer__plus {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  padding: 0;
  border: 1px solid var(--glass-border);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-muted);
  cursor: pointer;
  transition:
    background var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft),
    border-color var(--dur-1) var(--ease-soft);
}

.composer__plus:hover {
  border-color: rgba(217, 164, 65, 0.4);
  background: rgba(217, 164, 65, 0.12);
  color: var(--text);
}

.composer__hint {
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.06em;
  color: var(--warning);
}

.composer__menu {
  position: absolute;
  bottom: calc(100% + 8px);
  left: 0;
  z-index: var(--z-popover);
  min-width: 232px;
  padding: 5px;
  border: 1px solid var(--glass-border);
  border-radius: 12px;
  background: rgba(12, 15, 24, 0.97);
  box-shadow: var(--shadow-lg), 0 0 0 1px rgba(217, 164, 65, 0.08);
}

.composer__menu-item {
  display: flex;
  align-items: center;
  gap: 9px;
  width: 100%;
  padding: 8px 10px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--text-secondary);
  font-size: 13px;
  text-align: left;
  cursor: pointer;
}

.composer__menu-item:hover {
  background: rgba(217, 164, 65, 0.12);
  color: var(--text);
}

.composer__mode {
  display: inline-flex;
  gap: 2px;
  padding: 2px;
  border: 1px solid var(--glass-border);
  border-radius: 8px;
  background: rgba(0, 0, 0, 0.28);
}

.composer__mode-btn {
  padding: 4px 9px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--text-faint);
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.08em;
  cursor: pointer;
  transition:
    background var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.composer__mode-btn:hover {
  color: var(--text);
}

.composer__mode-btn--active {
  background: rgba(217, 164, 65, 0.18);
  color: #e6b659;
  box-shadow: inset 0 0 0 1px rgba(217, 164, 65, 0.3);
}

.hidden-input {
  display: none;
}

.skill-picker {
  position: absolute;
  right: 16px;
  bottom: 92px;
  z-index: var(--z-popover);
  width: 380px;
  max-height: 360px;
  overflow-y: auto;
  padding: 12px;
  border: 1px solid var(--glass-border);
  border-radius: 14px;
  background: rgba(12, 15, 24, 0.98);
  box-shadow: var(--shadow-lg);
}

.skill-picker__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 6px;
  font-size: 13px;
  font-weight: 600;
  color: var(--text);
}

.skill-picker__label {
  margin: 0 0 8px;
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.06em;
  color: var(--text-faint);
}

.skill-picker__list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.skill-picker__row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.skill-picker__pick {
  display: flex;
  flex-direction: column;
  gap: 2px;
  flex: 1;
  min-width: 0;
  padding: 8px 10px;
  border: 1px solid transparent;
  border-radius: 9px;
  background: rgba(255, 255, 255, 0.025);
  text-align: left;
  color: inherit;
  cursor: pointer;
}

.skill-picker__pick:hover {
  border-color: rgba(217, 164, 65, 0.3);
  background: rgba(217, 164, 65, 0.09);
}

.skill-picker__pick--active {
  border-color: rgba(217, 164, 65, 0.45);
  background: rgba(217, 164, 65, 0.14);
}

.skill-picker__name {
  font-size: 13px;
  color: var(--text);
}

.skill-picker__desc {
  font-size: 12px;
  line-height: 1.5;
  color: var(--text-faint);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
