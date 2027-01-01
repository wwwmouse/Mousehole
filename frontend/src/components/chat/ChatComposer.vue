<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import ModelControls from '@/components/ModelControls.vue'
import type { McpServer, ModelInfo, Skill, Task, TaskAvailableFile } from '@/api/types'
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
  mcpServers?: McpServer[]
  selectedMcpIds?: string[]
}>()

const emit = defineEmits<{
  'update:input': [value: string]
  'update:mode': [value: 'chat' | 'work']
  'update:skillPickerOpen': [value: boolean]
  'update:selectedMcpIds': [value: string[]]
  send: []
  'quick-send-skill': []
  stop: []
  'upload-file': [file: File]
  'remove-extra': [item: TaskAvailableFile]
  'open-skill-picker': []
  'choose-skill': [skill: Skill]
  'clear-skill': []
  'go-skill-library': []
  'go-tools-library': []
  'task-updated': [task: Task]
  'notify-error': [message: string]
}>()

const menuOpen = ref(false)
const mcpMenuOpen = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)
const inputRef = ref<HTMLTextAreaElement | null>(null)

const activeMcpCount = computed(() => props.selectedMcpIds?.length ?? 0)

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
  mcpMenuOpen.value = false
  emit('update:skillPickerOpen', false)
}

function toggleMcpMenu(): void {
  menuOpen.value = false
  emit('update:skillPickerOpen', false)
  mcpMenuOpen.value = !mcpMenuOpen.value
}

function toggleMcpServer(serverId: string): void {
  const current = new Set(props.selectedMcpIds ?? [])
  if (current.has(serverId)) current.delete(serverId)
  else current.add(serverId)
  emit('update:selectedMcpIds', Array.from(current))
}

function clearMcpSelection(): void {
  emit('update:selectedMcpIds', [])
}

function goToolsLibrary(): void {
  mcpMenuOpen.value = false
  emit('go-tools-library')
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
          class="chip__action"
          title="按此 Skill 一键发送（工作模式）"
          :disabled="sending || !hasModel"
          @click="emit('quick-send-skill')"
        >
          一键发送
        </button>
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
          <Transition name="pop">
            <div v-if="menuOpen" class="composer__menu" @click.stop>
              <button type="button" class="composer__menu-item" @click="pickFile">
                <AppIcon name="upload" :size="14" />
                上传文件（临时引用）
              </button>
              <button type="button" class="composer__menu-item" @click="emit('open-skill-picker')">
                <AppIcon name="sparkles" :size="14" />
                引用技能
              </button>
              <button type="button" class="composer__menu-item" @click="goSkillLibrary">
                <AppIcon name="library" :size="14" />
                管理技能库
              </button>
            </div>
          </Transition>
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
          <div v-if="mode === 'work' && mcpServers?.length" class="mcp-toggle-wrap" @click.stop>
            <button
              type="button"
              class="mcp-toggle"
              :class="{ 'mcp-toggle--active': activeMcpCount > 0 }"
              :disabled="sending"
              title="选择本轮对话允许调用的外部 MCP 连接器"
              @click="toggleMcpMenu"
            >
              <AppIcon name="plug" :size="12" />
              <span>外部工具</span>
              <span class="num">{{ activeMcpCount }}</span>
            </button>
            <Transition name="pop">
              <div v-if="mcpMenuOpen" class="mcp-popover">
                <header class="mcp-popover__head">
                  <span>本轮外部工具</span>
                  <button
                    v-if="activeMcpCount > 0"
                    type="button"
                    class="mcp-popover__link"
                    @click="clearMcpSelection"
                  >
                    全部关闭
                  </button>
                </header>
                <label
                  v-for="server in mcpServers"
                  :key="server.id"
                  class="mcp-popover__item"
                >
                  <input
                    type="checkbox"
                    :checked="selectedMcpIds?.includes(server.id)"
                    @change="toggleMcpServer(server.id)"
                  />
                  <span class="mcp-popover__name">{{ server.name }}</span>
                  <span class="mcp-popover__count num">{{ server.enabled_tool_count }}</span>
                </label>
                <footer class="mcp-popover__foot">
                  <button type="button" class="mcp-popover__link" @click="goToolsLibrary">
                    管理工具库 →
                  </button>
                </footer>
              </div>
            </Transition>
          </div>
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
              title="工作模式：可调用工具（读取文件 / 保存成果 / 外部 MCP 工具），由模型自行判断"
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
        <span>引用技能</span>
        <button
          type="button"
          class="btn btn--ghost btn--sm"
          @click="emit('update:skillPickerOpen', false)"
        >
          关闭
        </button>
      </header>
      <p class="skill-picker__label">从技能库选择（仅对下一条消息生效）</p>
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
  flex-shrink: 0;
  max-width: 780px;
  width: 100%;
  margin: 2px auto 0;
  padding-top: 4px;
}

.composer__chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 8px;
}

.chip--file,
.chip--skill {
  max-width: 100%;
  color: var(--text-secondary);
}

.chip--skill {
  border-color: var(--tone-violet-border);
  background: var(--tone-violet-soft);
  color: var(--tone-violet);
}

.chip__action {
  display: inline-flex;
  align-items: center;
  padding: 1px 8px;
  border: 1px solid var(--tone-violet-border);
  border-radius: var(--radius-pill);
  background: var(--bg-paper);
  color: var(--tone-violet);
  font-size: 11px;
  font-weight: 500;
  line-height: 1.5;
  white-space: nowrap;
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft),
    border-color var(--dur-1) var(--ease-soft);
}

.chip__action:hover:not(:disabled) {
  border-color: var(--tone-violet);
  background: var(--tone-violet);
  color: var(--accent-ink);
}

.chip__action:disabled {
  opacity: 0.5;
  cursor: not-allowed;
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
  background: var(--bg-hover);
  color: var(--text-muted);
  cursor: pointer;
}

.chip__close:hover {
  background: var(--danger-soft);
  color: var(--danger);
}

.composer__box {
  display: flex;
  flex-direction: column;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-lg);
  background: var(--bg-paper);
  box-shadow: var(--shadow-sm), var(--surface-edge);
  transition:
    border-color var(--dur-2) var(--ease-soft),
    box-shadow var(--dur-2) var(--ease-out);
}

.composer__box:focus-within {
  border-color: var(--accent);
  box-shadow:
    0 0 0 3px var(--accent-soft),
    var(--shadow-md);
}

.composer__input {
  width: 100%;
  min-height: 48px;
  max-height: 168px;
  padding: 13px 15px 6px;
  border: 0;
  background: transparent;
  color: var(--text);
  font-size: var(--text-base);
  line-height: 1.62;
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
  padding: 6px 10px 9px 11px;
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
  width: 30px;
  height: 30px;
  padding: 0;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--bg-subtle);
  color: var(--text-secondary);
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft),
    border-color var(--dur-1) var(--ease-soft);
}

.composer__plus:hover {
  border-color: var(--accent-border);
  background: var(--accent-soft);
  color: var(--accent);
}

.composer__hint {
  font-size: var(--text-xs);
  color: var(--warning);
}

.composer__menu {
  position: absolute;
  bottom: calc(100% + 8px);
  left: 0;
  z-index: var(--z-popover);
  min-width: 232px;
  padding: 6px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius);
  background: var(--bg-elevated);
  box-shadow: var(--shadow-lg), var(--surface-edge);
}

.composer__menu-item {
  display: flex;
  align-items: center;
  gap: 9px;
  width: 100%;
  padding: 8px 10px;
  border: 0;
  border-radius: var(--radius-xs);
  background: transparent;
  color: var(--text-secondary);
  font-size: var(--text-sm);
  text-align: left;
  cursor: pointer;
}

.composer__menu-item:hover {
  background: var(--bg-hover);
  color: var(--text);
}

.composer__mode {
  display: inline-flex;
  gap: 2px;
  padding: 2px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--bg-sunken);
}

.composer__mode-btn {
  padding: 4px 10px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--text-muted);
  font-size: var(--text-xs);
  font-weight: 500;
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft),
    box-shadow var(--dur-1) var(--ease-soft);
}

.composer__mode-btn:hover {
  color: var(--text);
}

.composer__mode-btn--active {
  background: var(--bg-paper);
  color: var(--accent);
  font-weight: 600;
  box-shadow: var(--shadow-xs);
}

.hidden-input {
  display: none;
}

.skill-picker {
  position: absolute;
  right: 0;
  bottom: calc(100% + 8px);
  z-index: var(--z-popover);
  width: 380px;
  max-height: 360px;
  overflow-y: auto;
  padding: 14px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-lg);
  background: var(--bg-elevated);
  box-shadow: var(--shadow-lg), var(--surface-edge);
}

.skill-picker__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 6px;
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--text);
}

.skill-picker__label {
  margin: 0 0 10px;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.skill-picker__list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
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
  border-radius: var(--radius-sm);
  background: var(--bg-subtle);
  text-align: left;
  color: inherit;
  cursor: pointer;
}

.skill-picker__pick:hover {
  border-color: var(--accent-border);
  background: var(--accent-soft);
}

.skill-picker__pick--active {
  border-color: var(--accent);
  background: var(--accent-soft);
}

.skill-picker__name {
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--text);
}

.skill-picker__desc {
  font-size: var(--text-xs);
  line-height: 1.5;
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mcp-toggle-wrap {
  position: relative;
}

.mcp-toggle {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 8px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-pill);
  background: transparent;
  color: var(--text-muted);
  font-size: 12px;
  cursor: pointer;
  white-space: nowrap;
  transition:
    border-color var(--dur-1) var(--ease-soft),
    background-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.mcp-toggle:hover:not(:disabled) {
  border-color: var(--tone-teal-border);
  color: var(--text);
}

.mcp-toggle--active {
  border-color: var(--tone-teal-border);
  background: var(--tone-teal-soft);
  color: var(--tone-teal);
}

.mcp-popover {
  position: absolute;
  bottom: calc(100% + 8px);
  left: 0;
  min-width: 220px;
  padding: 8px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius);
  background: var(--bg-elevated);
  box-shadow: var(--shadow-md);
  z-index: 40;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.mcp-popover__head,
.mcp-popover__foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 4px 6px;
  font-size: 11.5px;
  color: var(--text-muted);
}

.mcp-popover__foot {
  border-top: 1px solid var(--rule);
  margin-top: 4px;
  padding-top: 6px;
}

.mcp-popover__item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px;
  border-radius: var(--radius-xs);
  cursor: pointer;
  font-size: 12.5px;
  color: var(--text);
}

.mcp-popover__item:hover {
  background: var(--bg-hover);
}

.mcp-popover__name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mcp-popover__count {
  font-size: 11.5px;
  color: var(--text-faint);
}

.mcp-popover__link {
  border: 0;
  background: transparent;
  padding: 0;
  color: var(--accent);
  font-size: 11.5px;
  cursor: pointer;
}

.mcp-popover__link:hover {
  text-decoration: underline;
}
</style>
