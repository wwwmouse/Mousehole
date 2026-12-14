<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import FilePreviewModal from '@/components/FilePreviewModal.vue'
import LoadingState from '@/components/LoadingState.vue'
import Modal from '@/components/Modal.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiEmpty from '@/components/ui/UiEmpty.vue'
import UiField from '@/components/ui/UiField.vue'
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
const search = ref('')
const selectedId = ref<string | null>(null)
const selectedAttachments = ref<SkillFileInfo[]>([])

const modalOpen = ref(false)
const editing = ref<Skill | null>(null)
const saving = ref(false)
const form = ref({ name: '', description: '', instruction: '', system_prompt: '' })
const formSnapshot = ref('')
const discardOpen = ref(false)
const formDirty = computed(() => JSON.stringify(form.value) !== formSnapshot.value)

const deleteTarget = ref<Skill | null>(null)
const deleting = ref(false)
const previewFileId = ref<string | null>(null)

const attachments = ref<SkillFileInfo[]>([])
type PendingAsset = { file: File; path: string }
const pendingAssets = ref<PendingAsset[]>([])
const assetUploading = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)
const folderInput = ref<HTMLInputElement | null>(null)

const visibleSkills = computed(() => {
  const q = search.value.trim().toLowerCase()
  if (!q) return skills.value
  return skills.value.filter(
    (s) =>
      s.name.toLowerCase().includes(q) ||
      (s.description ?? '').toLowerCase().includes(q),
  )
})

const selectedSkill = computed(
  () => skills.value.find((item) => item.id === selectedId.value) ?? visibleSkills.value[0] ?? null,
)

async function selectSkill(skill: Skill): Promise<void> {
  selectedId.value = skill.id
  try {
    selectedAttachments.value = await listSkillFiles(skill.id)
  } catch {
    selectedAttachments.value = []
  }
}

async function loadAttachments(skillId: string): Promise<void> {
  try {
    attachments.value = await listSkillFiles(skillId)
    if (selectedId.value === skillId) selectedAttachments.value = attachments.value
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
    app.notify('info', `已跳过 ${skippedFiles.length} 个不支持的文件`)
  }
  if (supportedFiles.length === 0) return

  const selected = supportedFiles.map((file) => ({
    file,
    path: withPath
      ? (file as File & { webkitRelativePath?: string }).webkitRelativePath || file.name
      : file.name,
  }))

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
    app.notify('success', `已添加 ${selected.length} 个参考资料`)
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
    if (skills.value.length > 0) {
      const current = skills.value.find((s) => s.id === selectedId.value) ?? skills.value[0]
      if (current) await selectSkill(current)
    }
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

async function submit(): Promise<void> {
  const name = form.value.name.trim()
  if (!name) {
    app.notify('error', '技能名称不能为空')
    return
  }
  saving.value = true
  try {
    if (editing.value) {
      await updateSkill(editing.value.id, {
        name,
        description: form.value.description,
        instruction: form.value.instruction.trim(),
        system_prompt: form.value.system_prompt,
      })
      app.notify('success', '技能已更新')
    } else {
      const stagedUploads: { fileId: string; path: string }[] = []
      for (const item of pendingAssets.value) {
        const uploaded = await uploadFile(item.file)
        stagedUploads.push({ fileId: uploaded.id, path: item.path })
      }
      const created = await createSkill({
        name,
        description: form.value.description,
        instruction: form.value.instruction.trim(),
        system_prompt: form.value.system_prompt,
      })
      for (const item of stagedUploads) {
        await addSkillFile(created.id, item.fileId, item.path)
      }
      pendingAssets.value = []
      selectedId.value = created.id
      app.notify('success', '技能已创建')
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
    if (selectedId.value === target.id) selectedId.value = null
    deleteTarget.value = null
    await load()
  } catch (err) {
    app.notifyError(err)
  } finally {
    deleting.value = false
  }
}

onMounted(() => void load())
</script>

<template>
  <section class="skills-page">
    <header class="index-head">
      <div>
        <span class="index-head__eyebrow">CAPABILITY WORKSHOP</span>
        <h1 class="index-head__title font-display">技能库</h1>
        <p class="index-head__desc">可复用的分析指令、System Prompt 与参考资料包，可在任意任务中按需引用。</p>
      </div>
      <div class="index-head__actions">
        <UiButton variant="primary" size="sm" @click="openCreate">
          <AppIcon name="plus" :size="14" />
          新建技能
        </UiButton>
      </div>
    </header>

    <LoadingState v-if="loading" label="正在加载技能库…" />

    <div v-else-if="error" class="panel panel--error">
      <AppIcon name="alert" :size="16" />
      <div>
        <p class="panel--error__title">技能库加载失败</p>
        <p class="panel--error__desc">{{ error }}</p>
      </div>
      <UiButton variant="ghost" size="sm" @click="load">重试</UiButton>
    </div>

    <UiEmpty
      v-else-if="skills.length === 0"
      icon="sparkles"
      title="还没有技能"
      description="创建常用分析模板或方法论卡片，在对话和正式执行中随时复用。"
    >
      <template #actions>
        <UiButton variant="primary" size="sm" @click="openCreate">
          <AppIcon name="plus" :size="14" />
          新建技能
        </UiButton>
      </template>
    </UiEmpty>

    <div v-else class="skills-layout">
      <div class="skills-list-col">
        <div class="index-search">
          <AppIcon name="search" :size="14" class="index-search__icon" />
          <input
            v-model="search"
            type="search"
            class="index-search__input"
            placeholder="筛选技能…"
            aria-label="筛选技能"
          />
        </div>

        <ul class="skill-rows">
          <li v-for="skill in visibleSkills" :key="skill.id">
            <button
              type="button"
              class="skill-row"
              :class="{ 'skill-row--active': selectedSkill?.id === skill.id }"
              @click="selectSkill(skill)"
            >
              <div class="skill-row__head">
                <span class="skill-row__name">{{ skill.name }}</span>
                <UiBadge v-if="skill.is_builtin" tone="accent">内置</UiBadge>
              </div>
              <p v-if="skill.description" class="skill-row__desc">{{ skill.description }}</p>
            </button>
          </li>
        </ul>
      </div>

      <article v-if="selectedSkill" class="skill-detail">
        <header class="detail-head">
          <div>
            <div class="detail-head__row">
              <h2 class="detail-head__title">{{ selectedSkill.name }}</h2>
              <UiBadge v-if="selectedSkill.is_builtin" tone="accent">内置技能</UiBadge>
            </div>
            <p class="detail-head__meta num">更新于 {{ formatDateTime(selectedSkill.updated_at) }}</p>
          </div>
          <div class="detail-head__actions">
            <UiButton variant="secondary" size="sm" @click="openEdit(selectedSkill)">
              <AppIcon name="edit" :size="13" />
              编辑
            </UiButton>
            <UiButton
              v-if="!selectedSkill.is_builtin"
              variant="danger"
              size="sm"
              @click="deleteTarget = selectedSkill"
            >
              删除
            </UiButton>
          </div>
        </header>

        <section v-if="selectedSkill.description" class="detail-section">
          <h3 class="detail-section__label">简介</h3>
          <p class="detail-section__text">{{ selectedSkill.description }}</p>
        </section>

        <section class="detail-section">
          <h3 class="detail-section__label">输出要求（Instruction）</h3>
          <pre v-if="selectedSkill.instruction" class="detail-code">{{ selectedSkill.instruction }}</pre>
          <p v-else class="detail-empty">未填写</p>
        </section>

        <section class="detail-section">
          <h3 class="detail-section__label">系统提示词（System Prompt）</h3>
          <pre v-if="selectedSkill.system_prompt" class="detail-code">{{ selectedSkill.system_prompt }}</pre>
          <p v-else class="detail-empty">未填写</p>
        </section>

        <section class="detail-section">
          <h3 class="detail-section__label">参考资料（{{ selectedAttachments.length }}）</h3>
          <ul v-if="selectedAttachments.length" class="asset-list">
            <li v-for="item in selectedAttachments" :key="item.file_id" class="asset-row">
              <button
                type="button"
                class="asset-row__btn"
                @click="previewFileId = item.file_id"
              >
                <AppIcon name="file" :size="14" />
                <span>{{ item.path || item.filename }}</span>
              </button>
            </li>
          </ul>
          <p v-else class="detail-empty">暂无附加参考资料。</p>
        </section>
      </article>
    </div>

    <Modal
      :open="modalOpen"
      :title="editing ? `编辑技能 · ${editing.name}` : '新建技能'"
      width="640px"
      @close="requestClose"
    >
      <div class="skill-form">
        <UiField label="名称" required>
          <input v-model="form.name" type="text" class="input" placeholder="例如：周报提炼" />
        </UiField>
        <UiField label="简介">
          <input v-model="form.description" type="text" class="input" placeholder="一句话说明适用场景" />
        </UiField>
        <UiField label="输出要求（Instruction）">
          <textarea v-model="form.instruction" class="textarea" rows="4" placeholder="期望输出的结构与要点…" />
        </UiField>
        <UiField label="系统提示词（System Prompt）">
          <textarea v-model="form.system_prompt" class="textarea" rows="4" placeholder="可选：角色设定与约束…" />
        </UiField>

        <div class="skill-form__assets">
          <div class="skill-form__assets-head">
            <span>参考资料</span>
            <div class="skill-form__assets-btns">
              <UiButton variant="ghost" size="sm" :disabled="assetUploading" @click="fileInput?.click()">
                <AppIcon name="upload" :size="13" />
                添加文件
              </UiButton>
              <UiButton variant="ghost" size="sm" :disabled="assetUploading" @click="folderInput?.click()">
                <AppIcon name="folder" :size="13" />
                添加文件夹
              </UiButton>
            </div>
            <input ref="fileInput" type="file" multiple :accept="SUPPORTED_FILE_ACCEPT" class="hidden-input" @change="onAssetSelected($event, false)" />
            <input ref="folderInput" type="file" webkitdirectory multiple class="hidden-input" @change="onAssetSelected($event, true)" />
          </div>

          <ul v-if="editing ? attachments.length : pendingAssets.length" class="asset-list">
            <template v-if="editing">
              <li v-for="item in attachments" :key="item.file_id" class="asset-row">
                <span>{{ item.path || item.filename }}</span>
                <UiButton variant="ghost" size="sm" @click="removeAttachment(item)">移除</UiButton>
              </li>
            </template>
            <template v-else>
              <li v-for="(item, index) in pendingAssets" :key="index" class="asset-row">
                <span>{{ item.path }}</span>
                <UiButton variant="ghost" size="sm" @click="removePendingAsset(index)">移除</UiButton>
              </li>
            </template>
          </ul>
        </div>
      </div>

      <template #footer>
        <UiButton variant="ghost" size="sm" @click="requestClose">取消</UiButton>
        <UiButton variant="primary" size="sm" :loading="saving" @click="submit">
          {{ editing ? '保存修改' : '创建技能' }}
        </UiButton>
      </template>
    </Modal>

    <ConfirmDialog
      :open="discardOpen"
      title="放弃未保存的修改？"
      message="表单内容已改动，关闭后会丢失。"
      confirm-label="放弃"
      danger
      @close="discardOpen = false"
      @confirm="discardOpen = false; modalOpen = false"
    />

    <ConfirmDialog
      :open="Boolean(deleteTarget)"
      title="删除技能"
      :message="`确定删除技能「${deleteTarget?.name ?? ''}」吗？`"
      confirm-label="删除"
      danger
      :busy="deleting"
      @close="deleteTarget = null"
      @confirm="confirmDelete"
    />

    <FilePreviewModal :file-id="previewFileId" @close="previewFileId = null" />
  </section>
</template>

<style scoped>
.skills-page {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

.index-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--space-4);
  padding-bottom: var(--space-5);
  border-bottom: 1px solid var(--rule);
}

.index-head__eyebrow {
  display: block;
  margin-bottom: 4px;
  font-family: var(--font-mono);
  font-size: 11px;
  letter-spacing: 0.1em;
  color: var(--tone-violet);
}

.index-head__title {
  margin: 0;
  font-size: 34px;
  line-height: 1.1;
}

.index-head__desc {
  margin: 6px 0 0;
  font-size: var(--text-sm);
  color: var(--text-muted);
}

.skills-layout {
  display: grid;
  grid-template-columns: 316px minmax(0, 1fr);
  gap: var(--space-6);
  align-items: start;
}

.skills-list-col {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 16px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-lg);
  background: var(--bg-paper);
  box-shadow: var(--shadow-xs), var(--surface-edge);
}

.index-search {
  display: flex;
  align-items: center;
  gap: 8px;
  height: 36px;
  padding: 0 12px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-sm);
  background: var(--bg);
}

.index-search:focus-within {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px var(--accent-soft);
}

.index-search__icon {
  color: var(--text-faint);
}

.index-search__input {
  flex: 1;
  min-width: 0;
  border: 0;
  background: transparent;
  color: var(--text);
  font-size: var(--text-xs);
  outline: none;
}

.skill-rows {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.skill-row {
  display: flex;
  flex-direction: column;
  gap: 4px;
  width: 100%;
  padding: 10px;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  background: transparent;
  text-align: left;
  cursor: pointer;
}

.skill-row:hover {
  background: var(--bg-hover);
}

.skill-row--active {
  border-color: var(--accent-border);
  background: var(--accent-soft);
}

.skill-row__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.skill-row__name {
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--text);
}

.skill-row__desc {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--text-muted);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.skill-detail {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.detail-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-4);
  padding-bottom: 14px;
  border-bottom: 1px solid var(--rule);
}

.detail-head__row {
  display: flex;
  align-items: center;
  gap: 10px;
}

.detail-head__title {
  margin: 0;
  font-size: var(--text-lg);
}

.detail-head__meta {
  margin: 4px 0 0;
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.detail-head__actions {
  display: flex;
  gap: 8px;
}

.detail-section__label {
  margin: 0 0 8px;
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--text-muted);
}

.detail-section__text {
  margin: 0;
  font-size: var(--text-base);
  color: var(--text-secondary);
}

.detail-code {
  margin: 0;
  padding: 12px 14px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--bg-sunken);
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  line-height: 1.65;
  color: var(--text-secondary);
  white-space: pre-wrap;
  word-break: break-word;
}

.detail-empty {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--text-faint);
}

.asset-list {
  list-style: none;
  margin: 0;
  padding: 0;
  border-top: 1px solid var(--rule);
}

.asset-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 4px;
  border-bottom: 1px solid var(--rule);
  font-size: var(--text-sm);
  color: var(--text-secondary);
}

.asset-row__btn {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  border: 0;
  background: transparent;
  color: inherit;
  cursor: pointer;
}

.asset-row__btn:hover {
  color: var(--accent-hover);
}

.skill-form {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.skill-form__assets-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
  font-size: var(--text-sm);
  color: var(--text-secondary);
}

.skill-form__assets-btns {
  display: flex;
  gap: 6px;
}

.hidden-input {
  display: none;
}
</style>
