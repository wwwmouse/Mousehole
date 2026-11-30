<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import EmptyState from '@/components/EmptyState.vue'
import FilePreviewModal from '@/components/FilePreviewModal.vue'
import LoadingState from '@/components/LoadingState.vue'
import Modal from '@/components/Modal.vue'
import {
  addSkillFile,
  createSkill,
  deleteSkill,
  listSkillFiles,
  listSkills,
  removeSkillFile,
  updateSkill,
  uploadFile,
} from '@/api/endpoints'
import type { Skill, SkillFileInfo } from '@/api/types'
import { useAppStore } from '@/stores/app'
import { errorMessage } from '@/utils/errors'
import { SUPPORTED_FILE_ACCEPT, isSupportedFile } from '@/utils/fileTypes'
import { formatDateTime } from '@/utils/format'

const app = useAppStore()

const skills = ref<Skill[]>([])
const loading = ref(true)
const error = ref<string | null>(null)

const modalOpen = ref(false)
const editing = ref<Skill | null>(null)
const saving = ref(false)
const form = ref({ name: '', description: '', instruction: '', system_prompt: '' })
const formSnapshot = ref('')
const discardOpen = ref(false)
const formDirty = computed(
  () => JSON.stringify(form.value) !== formSnapshot.value,
)

const deleteTarget = ref<Skill | null>(null)
const deleting = ref(false)
const previewFileId = ref<string | null>(null)

const attachments = ref<SkillFileInfo[]>([])
type PendingAsset = { file: File; path: string }
const pendingAssets = ref<PendingAsset[]>([])
const assetUploading = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)
const folderInput = ref<HTMLInputElement | null>(null)

function skippedFilesMessage(files: File[]): string {
  const names = files.slice(0, 4).map((file) => file.name)
  const suffix = files.length > 4 ? ' 等 ' + files.length + ' 个文件' : ''
  return '已跳过不支持的文件：' + names.join('、') + suffix
}

async function loadAttachments(skillId: string): Promise<void> {
  try {
    attachments.value = await listSkillFiles(skillId)
  } catch {
    attachments.value = []
  }
}

async function onAssetSelected(event: Event, withPath: boolean): Promise<void> {
  const inputEl = event.target as HTMLInputElement
  const files = Array.from(inputEl.files ?? [])
  inputEl.value = ''
  if (files.length === 0) return

  const supportedFiles = files.filter((file) => isSupportedFile(file.name))
  const skippedFiles = files.filter((file) => !isSupportedFile(file.name))
  if (skippedFiles.length) {
    app.notify(
      'info',
      skippedFilesMessage(skippedFiles),
      '支持 PDF / Markdown / TXT / JSON / YAML / CSV / HTML / CSS；其余文件不会上传。',
    )
  }
  if (supportedFiles.length === 0) return

  const selected = supportedFiles.map((file) => ({
    file,
    path: withPath
      ? (file as File & { webkitRelativePath?: string }).webkitRelativePath ||
        file.name
      : file.name,
  }))

  // 新建 Skill 尚未入库：先在弹窗内暂存，保存时再上传并关联。
  if (!editing.value) {
    pendingAssets.value = [...pendingAssets.value, ...selected]
    return
  }

  assetUploading.value = true
  try {
    for (const item of selected) {
      const uploaded = await uploadFile(item.file)
      await addSkillFile(editing.value.id, uploaded.id, item.path)
    }
    await loadAttachments(editing.value.id)
    app.notify('success', '已添加 ' + selected.length + ' 个资料文件')
  } catch (err) {
    app.notifyError(err)
  } finally {
    assetUploading.value = false
  }
}

function removePendingAsset(index: number): void {
  pendingAssets.value = pendingAssets.value.filter((_, i) => i !== index)
}

async function removeAttachment(item: SkillFileInfo): Promise<void> {
  const skill = editing.value
  if (!skill) return
  try {
    await removeSkillFile(skill.id, item.file_id)
    await loadAttachments(skill.id)
  } catch (err) {
    app.notifyError(err)
  }
}

async function load(): Promise<void> {
  loading.value = true
  error.value = null
  try {
    skills.value = await listSkills()
  } catch (err) {
    error.value = errorMessage(err)
  } finally {
    loading.value = false
  }
}

function resetFormSnapshot(): void {
  formSnapshot.value = JSON.stringify(form.value)
}

function openCreate(): void {
  editing.value = null
  attachments.value = []
  pendingAssets.value = []
  form.value = { name: '', description: '', instruction: '', system_prompt: '' }
  resetFormSnapshot()
  modalOpen.value = true
}

function openEdit(skill: Skill): void {
  editing.value = skill
  pendingAssets.value = []
  form.value = {
    name: skill.name,
    description: skill.description ?? '',
    instruction: skill.instruction,
    system_prompt: skill.system_prompt,
  }
  resetFormSnapshot()
  modalOpen.value = true
  void loadAttachments(skill.id)
}

function requestClose(): void {
  if (saving.value) return
  if (formDirty.value) {
    discardOpen.value = true
    return
  }
  modalOpen.value = false
}

function discardChanges(): void {
  discardOpen.value = false
  modalOpen.value = false
}

async function submit(): Promise<void> {
  const name = form.value.name.trim()
  const instruction = form.value.instruction.trim()
  if (!name) {
    app.notify('error', 'Skill 名称不能为空')
    return
  }
  saving.value = true
  try {
    if (editing.value) {
      await updateSkill(editing.value.id, {
        name,
        description: form.value.description,
        instruction,
        system_prompt: form.value.system_prompt,
      })
      app.notify('success', 'Skill 已更新')
    } else {
      const stagedUploads: { fileId: string; path: string }[] = []
      for (const item of pendingAssets.value) {
        const uploaded = await uploadFile(item.file)
        stagedUploads.push({ fileId: uploaded.id, path: item.path })
      }
      const skill = await createSkill({
        name,
        description: form.value.description,
        instruction,
        system_prompt: form.value.system_prompt,
      })
      for (const item of stagedUploads) {
        await addSkillFile(skill.id, item.fileId, item.path)
      }
      pendingAssets.value = []
      app.notify('success', 'Skill 已添加')
    }
    modalOpen.value = false
    await load()
  } catch (err) {
    app.notifyError(err)
  } finally {
    saving.value = false
  }
}

async function confirmDelete(): Promise<void> {
  const target = deleteTarget.value
  if (!target) return
  deleting.value = true
  try {
    await deleteSkill(target.id)
    app.notify('success', `已删除「${target.name}」`)
    deleteTarget.value = null
    await load()
  } catch (err) {
    app.notifyError(err)
  } finally {
    deleting.value = false
  }
}

onMounted(() => {
  void load()
})
</script>

<template>
  <div class="skills-view">
    <header class="page-head">
      <div>
        <h1 class="page-head__title">Skill Library</h1>
        <p class="page-head__desc">
          全局 Skill 库。Task 内部只能引用这里添加的 Skill；执行时由所选 Skill 决定输出。
        </p>
      </div>
      <button type="button" class="btn btn--primary btn--sm" @click="openCreate">
        <AppIcon name="plus" :size="15" />
        添加 Skill
      </button>
    </header>

    <LoadingState v-if="loading" label="正在加载 Skill…" />

    <div v-else-if="error" class="panel panel--error">
      <AppIcon name="alert" :size="16" />
      <div>
        <p class="panel--error__title">Skill 加载失败</p>
        <p class="panel--error__desc">{{ error }}</p>
      </div>
      <button type="button" class="btn btn--ghost btn--sm" @click="load">重试</button>
    </div>

    <EmptyState
      v-else-if="skills.length === 0"
      icon="sparkles"
      title="还没有 Skill"
      description="添加一个 Skill，定义它的指令与输出要求，然后在 Task 对话中引用。"
    >
      <button type="button" class="btn btn--primary" @click="openCreate">
        <AppIcon name="plus" :size="16" />
        添加 Skill
      </button>
    </EmptyState>

    <ul v-else class="skill-cards">
      <li v-for="skill in skills" :key="skill.id" class="skill-card" data-glow>
        <header class="skill-card__head">
          <span class="skill-card__icon"><AppIcon name="sparkles" :size="16" /></span>
          <div class="skill-card__title-wrap">
            <h2 class="skill-card__title">
              <button type="button" class="skill-card__title-button" @click="openEdit(skill)">
                {{ skill.name }}
              </button>
            </h2>
            <span v-if="skill.is_builtin" class="chip chip--muted">内置</span>
          </div>
          <div class="skill-card__actions">
            <button type="button" class="btn btn--ghost btn--sm" @click="deleteTarget = skill">
              删除
            </button>
          </div>
        </header>
        <button type="button" class="skill-card__content" @click="openEdit(skill)">
          <span class="skill-card__desc">{{ skill.description || '（无描述）' }}</span>
          <span v-if="skill.instruction" class="skill-card__instruction">{{ skill.instruction }}</span>
        </button>
        <p class="skill-card__meta">更新于 {{ formatDateTime(skill.updated_at) }}</p>
      </li>
    </ul>

    <Modal
      :open="modalOpen"
      :title="editing ? '编辑 Skill' : '添加 Skill'"
      width="620px"
      :dismissible="!saving"
      @close="requestClose"
    >
      <div class="form-stack">
        <p class="skill-form__intro">
          Skill 是给 Agent 使用的可复用能力单元：它把一段指令、输入说明和输出要求封装成一个可发现、可调用、可编排的“能力包”，让 Agent 在特定场景下稳定完成某类任务。
        </p>
        <label class="field">
          <span class="field__label-row">
            <span class="field__label">名称 <span class="required">*</span></span>
          </span>
          <input
            v-model="form.name"
            class="input"
            type="text"
            maxlength="100"
            placeholder="例如：视觉设计评审"
          />
        </label>
        <label class="field">
          <span class="field__label-row">
            <span class="field__label">描述</span>
          </span>
          <textarea
            v-model="form.description"
            class="textarea"
            rows="3"
            maxlength="2000"
            placeholder="一个用于【任务】的 Skill，可根据【输入】产出【输出】，适用于【场景】"
          />
        </label>
        <label class="field">
          <span class="field__label-row">
            <span class="field__label">指令 / 输出要求</span>
          </span>
          <textarea
            v-model="form.instruction"
            class="textarea"
            rows="4"
            placeholder="指令：告诉 Skill 以什么角色、按什么步骤和约束去完成任务。&#10;&#10;输出要求：告诉 Skill 最终要产出什么内容、什么格式、边界和异常情况怎么输出"
          />
        </label>
        <label class="field">
          <span class="field__label-row">
            <span class="field__label">System Prompt</span>
          </span>
          <textarea
            v-model="form.system_prompt"
            class="textarea"
            rows="3"
            placeholder="设定该 Skill 的系统级角色、行为边界和全局约束，优先级高于用户输入和普通指令"
          />
        </label>

        <div class="field skill-assets">
          <div class="skill-assets__head">
            <span class="field__label">资料文件 / 文件夹</span>
            <div class="skill-assets__actions">
              <button
                type="button"
                class="btn btn--ghost btn--sm"
                :disabled="assetUploading"
                @click="fileInput?.click()"
              >
                <AppIcon name="upload" :size="13" />
                上传文件
              </button>
              <button
                type="button"
                class="btn btn--ghost btn--sm"
                :disabled="assetUploading"
                @click="folderInput?.click()"
              >
                <AppIcon name="folder" :size="13" />
                上传文件夹
              </button>
            </div>
          </div>
          <ul v-if="attachments.length || pendingAssets.length" class="skill-assets__list">
            <li
              v-for="(item, index) in pendingAssets"
              :key="'pending-' + index"
              class="skill-assets__item"
            >
              <AppIcon name="file" :size="12" />
              <span class="skill-assets__path">{{ item.path }}</span>
              <span class="skill-assets__pending">待保存</span>
              <button
                type="button"
                class="btn btn--ghost btn--sm"
                @click="removePendingAsset(index)"
              >
                移除
              </button>
            </li>
            <li v-for="item in attachments" :key="item.file_id" class="skill-assets__item">
              <AppIcon name="file" :size="12" />
              <button
                type="button"
                class="skill-assets__path skill-assets__path--button"
                @click="previewFileId = item.file_id"
              >
                {{ item.path || item.filename }}
              </button>
              <button
                type="button"
                class="btn btn--ghost btn--sm"
                @click="removeAttachment(item)"
              >
                移除
              </button>
            </li>
          </ul>
          <p class="skill-assets__formats">
            支持文档、结构化数据与设计文本：PDF / Markdown / TXT / JSON / YAML / CSV / HTML / CSS。
          </p>
          <input
            ref="fileInput"
            class="hidden-input"
            type="file"
            multiple
            :accept="SUPPORTED_FILE_ACCEPT"
            @change="onAssetSelected($event, false)"
          />
          <input
            ref="folderInput"
            class="hidden-input"
            type="file"
            multiple
            webkitdirectory
            @change="onAssetSelected($event, true)"
          />
        </div>
      </div>
      <template #footer>
        <button type="button" class="btn btn--ghost" :disabled="saving" @click="requestClose">
          取消
        </button>
        <button type="button" class="btn btn--primary" :disabled="saving" @click="submit">
          保存
        </button>
      </template>
    </Modal>

    <Modal
      :open="Boolean(deleteTarget)"
      title="删除 Skill"
      width="420px"
      :dismissible="!deleting"
      @close="deleteTarget = null"
    >
      <p class="delete-copy">
        删除「{{ deleteTarget?.name }}」后，Task 中的引用会一并移除；已产生的 Execution 快照不受影响。
      </p>
      <template #footer>
        <button type="button" class="btn btn--ghost" :disabled="deleting" @click="deleteTarget = null">
          取消
        </button>
        <button type="button" class="btn btn--primary" :disabled="deleting" @click="confirmDelete">
          删除
        </button>
      </template>
    </Modal>

    <FilePreviewModal
      :file-id="previewFileId"
      @close="previewFileId = null"
    />

    <ConfirmDialog
      :open="discardOpen"
      title="放弃未保存的修改？"
      message="当前 Skill 的修改尚未保存。关闭后，这些修改会丢失。"
      confirm-label="放弃修改"
      cancel-label="继续编辑"
      @confirm="discardChanges"
      @close="discardOpen = false"
    />
  </div>
</template>

<style scoped>
/* Skills · Aurora Glass — glass card grid under a PageHeader-style masthead. */

.skills-view {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

/* ------------------------- masthead (PageHeader parity) ------------------- */

.page-head {
  position: relative;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 24px;
  margin-bottom: 26px;
  padding-bottom: 20px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}

.page-head > div {
  min-width: 0;
}

/* aurora hairline — same treatment as PageHeader */
.page-head::after {
  content: '';
  position: absolute;
  left: 0;
  right: 0;
  bottom: -1px;
  height: 1px;
  background: linear-gradient(
    90deg,
    rgba(122, 162, 255, 0.4),
    rgba(110, 231, 255, 0.16) 40%,
    transparent 80%
  );
  pointer-events: none;
}

.page-head__title {
  margin: 0;
  font-family: var(--font-display);
  font-size: 34px;
  font-weight: 700;
  letter-spacing: -0.04em;
  line-height: 1.12;
  overflow-wrap: anywhere;
  background: linear-gradient(
    100deg,
    var(--text) 0%,
    var(--text) 42%,
    var(--accent-hover) 78%,
    var(--aqua) 100%
  );
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}

.page-head__desc {
  margin: 10px 0 0;
  max-width: 680px;
  font-size: 13px;
  line-height: 1.65;
  color: var(--text-secondary);
  overflow-wrap: anywhere;
}

.page-head > .btn {
  flex-shrink: 0;
  margin-top: 6px;
}

/* -------------------------------- grid ----------------------------------- */

.skill-cards {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
  gap: 16px;
}

.skill-card {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 16px 18px 14px;
  border: 1px solid rgba(255, 255, 255, 0.075);
  border-radius: var(--radius-lg);
  background: var(--glass-solid);
  box-shadow: var(--glass-depth);
  transition:
    border-color var(--dur-2) var(--ease-soft),
    background var(--dur-2) var(--ease-soft),
    box-shadow var(--dur-2) var(--ease-soft),
    transform var(--dur-2) var(--ease-soft);
}

.skill-card:hover {
  border-color: var(--accent-border);
  background: var(--glass-solid-hover);
  box-shadow:
    var(--glass-depth),
    0 0 0 1px rgba(122, 162, 255, 0.1),
    0 20px 48px -28px rgba(79, 124, 255, 0.75);
  transform: translateY(-2px);
}

.skill-card__head {
  display: flex;
  align-items: center;
  gap: 10px;
}

.skill-card__icon {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  flex-shrink: 0;
  border: 1px solid rgba(122, 162, 255, 0.18);
  border-radius: 9px;
  background: linear-gradient(150deg, rgba(79, 124, 255, 0.18), rgba(34, 211, 238, 0.05));
  color: var(--accent-hover);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.1);
}

.skill-card__title-wrap {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.skill-card__title {
  margin: 0;
  min-width: 0;
  font-family: var(--font-display);
  font-size: 16px;
  font-weight: 640;
  letter-spacing: -0.02em;
  line-height: 1.3;
  color: var(--text);
}

.skill-card__title-button {
  padding: 0;
  border: 0;
  border-radius: 3px;
  background: transparent;
  color: inherit;
  font: inherit;
  letter-spacing: inherit;
  text-align: left;
  cursor: pointer;
  transition: color var(--dur-2) var(--ease-soft);
}

.skill-card__title-button:hover {
  color: var(--accent-hover);
}

.skill-card__title-button:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}

/* built-in badge */
.skill-card__title-wrap .chip {
  flex-shrink: 0;
  height: 18px;
  padding: 0 7px;
  border: 1px solid rgba(110, 231, 255, 0.24);
  border-radius: 4px;
  background: rgba(34, 211, 238, 0.08);
  color: var(--aqua);
  font-family: var(--font-mono);
  font-size: 9px;
  letter-spacing: 0.12em;
  text-transform: uppercase;
}

.skill-card__actions {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: 4px;
}

.skill-card__actions .btn--ghost:not(:disabled) {
  height: 26px;
  padding: 0 9px;
  border-color: transparent;
  background: transparent;
  color: var(--text-faint);
  font-size: 11px;
}

.skill-card__actions .btn--ghost:not(:disabled):hover {
  border-color: rgba(251, 113, 133, 0.3);
  background: var(--danger-soft);
  color: var(--danger);
  box-shadow: none;
}

.skill-card__content {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 0;
  border: 0;
  border-radius: var(--radius-xs);
  background: transparent;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.skill-card__content:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}

.skill-card__desc {
  display: block;
  margin: 0;
  font-size: 12.5px;
  line-height: 1.6;
  color: var(--text-muted);
  transition: color var(--dur-2) var(--ease-soft);
}

.skill-card__content:hover .skill-card__desc {
  color: var(--text);
}

.skill-card__instruction {
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
  margin: 0;
  padding: 8px 11px;
  border: 1px solid rgba(255, 255, 255, 0.05);
  border-left: 2px solid rgba(122, 162, 255, 0.32);
  border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
  background: rgba(255, 255, 255, 0.018);
  font-size: 11.5px;
  line-height: 1.65;
  color: var(--text-muted);
  transition:
    color var(--dur-2) var(--ease-soft),
    border-color var(--dur-2) var(--ease-soft);
}

.skill-card:hover .skill-card__instruction {
  border-left-color: var(--accent-border);
  color: var(--text-secondary);
}

.skill-card__meta {
  margin: 0;
  padding-top: 10px;
  border-top: 1px solid rgba(255, 255, 255, 0.055);
  font-family: var(--font-mono);
  font-size: 10px;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  color: var(--text-faint);
}

/* ------------------------------ modal form -------------------------------- */

.form-stack {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.skill-form__intro {
  margin: 0;
  padding: 11px 13px;
  border: 1px solid rgba(122, 162, 255, 0.16);
  border-radius: var(--radius);
  background: linear-gradient(120deg, rgba(79, 124, 255, 0.09), rgba(34, 211, 238, 0.03));
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1.75;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.field__label-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
}

.field__label-row .field__label {
  margin: 0;
}

.field__label {
  font-family: var(--font-mono);
  font-size: 9.5px;
  font-weight: 500;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: var(--text-faint);
}

.required {
  color: var(--accent);
}

/* ----------------------------- attachments -------------------------------- */

.skill-assets {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px;
  border: 1px solid rgba(255, 255, 255, 0.06);
  border-radius: var(--radius);
  background: rgba(255, 255, 255, 0.02);
}

.skill-assets__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.skill-assets__actions {
  display: flex;
  gap: 6px;
}

.skill-assets__list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
  max-height: 148px;
  overflow-y: auto;
}

.skill-assets__item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 9px;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  font-size: 11.5px;
  color: var(--text-secondary);
  transition:
    background var(--dur-1) var(--ease-soft),
    border-color var(--dur-1) var(--ease-soft);
}

.skill-assets__item:hover {
  border-color: rgba(255, 255, 255, 0.06);
  background: rgba(255, 255, 255, 0.03);
}

.skill-assets__item svg {
  flex-shrink: 0;
  color: var(--text-faint);
}

.skill-assets__path {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: var(--font-mono);
  font-size: 11px;
  letter-spacing: 0.01em;
}

.skill-assets__pending {
  flex-shrink: 0;
  padding: 1px 7px;
  border: 1px solid rgba(122, 162, 255, 0.3);
  border-radius: 4px;
  background: var(--accent-soft);
  color: var(--accent-hover);
  font-family: var(--font-mono);
  font-size: 9px;
  letter-spacing: 0.1em;
  text-transform: uppercase;
}

.skill-assets__path--button {
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--text-secondary);
  font: inherit;
  font-family: var(--font-mono);
  font-size: 11px;
  text-align: left;
  cursor: pointer;
  transition: color var(--dur-1) var(--ease-soft);
}

.skill-assets__path--button:hover {
  color: var(--aqua);
}

.skill-assets__formats {
  margin: 0;
  padding-top: 9px;
  border-top: 1px solid rgba(255, 255, 255, 0.055);
  color: var(--text-faint);
  font-family: var(--font-mono);
  font-size: 9.5px;
  line-height: 1.7;
  letter-spacing: 0.03em;
}

.hidden-input {
  display: none;
}

.delete-copy {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--text-secondary);
}

@media (max-width: 760px) {
  .page-head {
    flex-direction: column;
    gap: 14px;
  }

  .skill-cards {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
