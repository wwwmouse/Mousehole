<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import EmptyState from '@/components/EmptyState.vue'
import LoadingState from '@/components/LoadingState.vue'
import Modal from '@/components/Modal.vue'
import ArtifactDiffPanel from '@/components/artifacts/ArtifactDiffPanel.vue'
import ArtifactReaderEditor from '@/components/artifacts/ArtifactReaderEditor.vue'
import ArtifactRewriteModal from '@/components/artifacts/ArtifactRewriteModal.vue'
import UiPopover from '@/components/ui/UiPopover.vue'
import UiTooltip from '@/components/ui/UiTooltip.vue'
import {
  artifactDownloadUrl,
  artifactExportUrl,
  createArtifactVersion,
  deleteArtifact,
  exportArtifactToLibrary,
  getArtifactSeries,
  listArtifactSeries,
  renameArtifactSeries,
  rewriteArtifactSelection,
  setCurrentArtifact,
} from '@/api/endpoints'
import type {
  Artifact,
  ArtifactRewriteResult,
  ArtifactSeries,
  ArtifactSeriesDetail,
  CitationSelection,
} from '@/api/types'
import { useAppStore } from '@/stores/app'
import { diffLines, diffStats } from '@/utils/diff'
import { errorMessage } from '@/utils/errors'
import { formatDateTime } from '@/utils/format'
import { stripDuplicateHeading } from '@/utils/markdown'

type CanvasMode = 'read' | 'edit' | 'diff'

const REWRITE_PRESETS = [
  '精简为清晰要点',
  '改写为更专业正式的口吻',
  '补充结构化细节与依据',
  '整理为对比表格',
]

const props = defineProps<{ taskId: string; refreshKey?: number }>()
const emit = defineEmits<{
  'open-source-message': [messageId: string]
  'open-citation': [payload: CitationSelection]
}>()

const app = useAppStore()

const seriesList = ref<ArtifactSeries[]>([])
const selected = ref<ArtifactSeriesDetail | null>(null)
const selectedArtifact = ref<Artifact | null>(null)
const loading = ref(true)
const error = ref<string | null>(null)

const canvasMode = ref<CanvasMode>('read')
const editDraft = ref('')
const savingVersion = ref(false)
const settingCurrent = ref(false)

const diffBaseId = ref('')
const diffTargetId = ref('')

const readerRef = ref<InstanceType<typeof ArtifactReaderEditor> | null>(null)
const zenReaderRef = ref<InstanceType<typeof ArtifactReaderEditor> | null>(null)
const capturedSelection = ref('')

const rewriteOpen = ref(false)
const rewriteSelectedText = ref('')
const rewriteSelectionRange = ref<{ start: number; end: number } | null>(null)
const rewriteInstruction = ref('')
const rewriting = ref(false)
const rewriteError = ref<string | null>(null)
const rewritePreview = ref<ArtifactRewriteResult | null>(null)
const applyingRewrite = ref(false)

const renameOpen = ref(false)
const renameDraft = ref('')
const renaming = ref(false)

const deleteTarget = ref<Artifact | null>(null)
const deleting = ref(false)
const exporting = ref(false)
const zenOpen = ref(false)
const exportMenuOpen = ref(false)
const moreMenuOpen = ref(false)

const versions = computed(() => selected.value?.artifacts ?? [])
const nextVersionNumber = computed(() =>
  versions.value.length === 0 ? 1 : Math.max(...versions.value.map((v) => v.version)) + 1,
)
const isViewingCurrent = computed(
  () =>
    Boolean(selected.value && selectedArtifact.value) &&
    selected.value!.current_artifact_id === selectedArtifact.value!.id,
)
const displayContent = computed(() => {
  const artifact = selectedArtifact.value
  const raw = artifact?.content ?? ''
  return !artifact || !raw ? '' : stripDuplicateHeading(raw, artifact.title)
})
const hasUnsavedChanges = computed(
  () =>
    canvasMode.value === 'edit' &&
    Boolean(selectedArtifact.value) &&
    editDraft.value !== (selectedArtifact.value?.content ?? ''),
)
const computedDiff = computed(() => {
  const baseText = versions.value.find((i) => i.id === diffBaseId.value)?.content ?? ''
  const targetText = versions.value.find((i) => i.id === diffTargetId.value)?.content ?? ''
  return diffLines(baseText, targetText)
})
const computedDiffStats = computed(() => diffStats(computedDiff.value))
const rewriteDiff = computed(() =>
  rewritePreview.value
    ? diffLines(rewritePreview.value.original_text, rewritePreview.value.rewritten_text)
    : [],
)

function syncDiffDefaults(target: Artifact | null): void {
  if (!target || versions.value.length === 0) {
    diffBaseId.value = ''
    diffTargetId.value = ''
    return
  }
  diffTargetId.value = target.id
  const idx = versions.value.findIndex((i) => i.id === target.id)
  if (idx > 0) {
    diffBaseId.value = versions.value[idx - 1].id
  } else if (versions.value.length > 1) {
    diffBaseId.value =
      versions.value[0].id === target.id ? versions.value[1].id : versions.value[0].id
  } else {
    diffBaseId.value = target.id
  }
}

function setCanvasMode(mode: CanvasMode): void {
  canvasMode.value = mode
  if (mode === 'edit' && selectedArtifact.value) {
    editDraft.value = selectedArtifact.value.content ?? ''
  } else if (mode === 'diff') {
    syncDiffDefaults(selectedArtifact.value)
  }
}

function selectVersion(artifact: Artifact): void {
  selectedArtifact.value = artifact
  capturedSelection.value = ''
  if (canvasMode.value === 'edit') editDraft.value = artifact.content ?? ''
  else if (canvasMode.value === 'diff') syncDiffDefaults(artifact)
}

function capturePreviewSelection(): void {
  const sel = window.getSelection()?.toString().trim() ?? ''
  const bodyEl = readerRef.value?.bodyRef
  if (sel && bodyEl && window.getSelection()?.anchorNode && bodyEl.contains(window.getSelection()!.anchorNode!)) {
    capturedSelection.value = sel
    return
  }
  if (!sel) capturedSelection.value = ''
}

function downloadCurrent(): void {
  exportMenuOpen.value = false
  if (selectedArtifact.value) {
    window.location.assign(artifactDownloadUrl(selectedArtifact.value.id))
  }
}

function downloadDocx(): void {
  exportMenuOpen.value = false
  if (selectedArtifact.value) {
    window.location.assign(artifactExportUrl(selectedArtifact.value.id, 'docx'))
  }
}

async function storeToLibrary(): Promise<void> {
  exportMenuOpen.value = false
  const target = selectedArtifact.value
  if (!target || exporting.value) return
  exporting.value = true
  try {
    const file = await exportArtifactToLibrary(target.id)
    app.notify('success', `已存入资料库：${file.filename}`)
  } catch (err) {
    app.notifyError(err)
  } finally {
    exporting.value = false
  }
}

async function saveEditedVersion(): Promise<void> {
  const series = selected.value
  const base = selectedArtifact.value
  if (!series || !base || savingVersion.value) return
  if (!editDraft.value.trim()) {
    app.notify('error', '成果内容不能为空')
    return
  }
  savingVersion.value = true
  try {
    const created = await createArtifactVersion(series.id, {
      content: editDraft.value,
      title: base.title,
      source_type: 'manual',
    })
    app.notify('success', `已保存新版本 v${created.version}`)
    await selectSeries(series.id, created.id)
    canvasMode.value = 'read'
  } catch (err) {
    app.notifyError(err)
  } finally {
    savingVersion.value = false
  }
}

async function makeCurrentVersion(): Promise<void> {
  const series = selected.value
  const target = selectedArtifact.value
  if (!series || !target || settingCurrent.value) return
  settingCurrent.value = true
  try {
    await setCurrentArtifact(series.id, target.id)
    app.notify('success', `已将 v${target.version} 设为当前版本`)
    await selectSeries(series.id, target.id)
  } catch (err) {
    app.notifyError(err)
  } finally {
    settingCurrent.value = false
  }
}

function openRewriteDialog(fromEditorTextarea?: HTMLTextAreaElement | null): void {
  const artifact = selectedArtifact.value
  if (!artifact) return
  rewriteError.value = null
  rewritePreview.value = null
  rewriteInstruction.value = ''
  rewriteSelectionRange.value = null

  if (fromEditorTextarea && fromEditorTextarea.selectionStart < fromEditorTextarea.selectionEnd) {
    const { selectionStart: start, selectionEnd: end, value } = fromEditorTextarea
    rewriteSelectedText.value = value.slice(start, end)
    if (!hasUnsavedChanges.value) rewriteSelectionRange.value = { start, end }
    rewriteOpen.value = true
    return
  }

  const candidate = (window.getSelection()?.toString().trim() ?? '') || capturedSelection.value
  if (candidate) {
    rewriteSelectedText.value = candidate
  } else {
    const lines = (artifact.content ?? '')
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter((line) => line && !line.startsWith('#'))
    rewriteSelectedText.value = lines[0] ?? (artifact.content ?? '').slice(0, 240)
  }
  rewriteOpen.value = true
}

async function runRewritePreview(): Promise<void> {
  const artifact = selectedArtifact.value
  if (!artifact || rewriting.value) return
  if (!rewriteSelectedText.value.trim() || !rewriteInstruction.value.trim()) return
  rewriting.value = true
  rewriteError.value = null
  rewritePreview.value = null
  try {
    rewritePreview.value = await rewriteArtifactSelection(artifact.id, {
      selected_text: rewriteSelectedText.value,
      instruction: rewriteInstruction.value.trim(),
      selection_start: rewriteSelectionRange.value?.start,
      selection_end: rewriteSelectionRange.value?.end,
    })
  } catch (err) {
    rewriteError.value = errorMessage(err)
  } finally {
    rewriting.value = false
  }
}

async function applyRewriteAsNewVersion(): Promise<void> {
  const series = selected.value
  const base = selectedArtifact.value
  const preview = rewritePreview.value
  if (!series || !base || !preview || applyingRewrite.value) return
  applyingRewrite.value = true
  try {
    const created = await createArtifactVersion(series.id, {
      content: preview.merged_content,
      title: base.title,
      source_type: 'manual',
    })
    rewriteOpen.value = false
    rewritePreview.value = null
    canvasMode.value = 'read'
    app.notify('success', `局部改写已保存为 v${created.version}`)
    await selectSeries(series.id, created.id)
  } catch (err) {
    rewriteError.value = errorMessage(err)
  } finally {
    applyingRewrite.value = false
  }
}

async function confirmDeleteArtifact(): Promise<void> {
  const target = deleteTarget.value
  if (!target) return
  deleting.value = true
  try {
    await deleteArtifact(target.id)
    deleteTarget.value = null
    zenOpen.value = false
    app.notify('success', '成果已删除')
    await loadSeries()
  } catch (err) {
    app.notifyError(err)
  } finally {
    deleting.value = false
  }
}

async function loadSeries(options?: { preserveEditDraft?: boolean }): Promise<void> {
  const preserveEdit = Boolean(
    options?.preserveEditDraft && canvasMode.value === 'edit' && hasUnsavedChanges.value,
  )
  const editingArtifactId = preserveEdit ? selectedArtifact.value?.id : undefined
  loading.value = true
  error.value = null
  try {
    seriesList.value = await listArtifactSeries(props.taskId)
    if (seriesList.value.length === 0) {
      selected.value = null
      selectedArtifact.value = null
      return
    }
    const target = seriesList.value.find((i) => i.id === selected.value?.id) ?? seriesList.value[0]
    await selectSeries(target.id, editingArtifactId, { preserveEditDraft: preserveEdit })
  } catch (err) {
    error.value = errorMessage(err)
  } finally {
    loading.value = false
  }
}

async function selectSeries(
  seriesId: string,
  preferArtifactId?: string,
  options?: { preserveEditDraft?: boolean },
): Promise<void> {
  try {
    const detail = await getArtifactSeries(seriesId)
    selected.value = detail
    const preferred = preferArtifactId
      ? detail.artifacts.find((i) => i.id === preferArtifactId)
      : undefined
    const current = detail.artifacts.find((i) => i.id === detail.current_artifact_id)
    const nextArtifact =
      preferred ?? current ?? detail.artifacts[detail.artifacts.length - 1] ?? null
    const keepDraft = Boolean(
      options?.preserveEditDraft &&
        canvasMode.value === 'edit' &&
        hasUnsavedChanges.value &&
        nextArtifact?.id === selectedArtifact.value?.id,
    )
    selectedArtifact.value = nextArtifact
    if (canvasMode.value === 'edit' && nextArtifact) {
      if (!keepDraft) editDraft.value = nextArtifact.content ?? ''
    } else if (canvasMode.value === 'diff') {
      syncDiffDefaults(nextArtifact)
    }
  } catch (err) {
    error.value = errorMessage(err)
  }
}

function openRename(): void {
  moreMenuOpen.value = false
  if (!selected.value) return
  renameDraft.value = selected.value.title
  renameOpen.value = true
}

function requestDeleteCurrent(): void {
  moreMenuOpen.value = false
  if (selectedArtifact.value) deleteTarget.value = selectedArtifact.value
}

async function submitRename(): Promise<void> {
  const current = selected.value
  const title = renameDraft.value.trim()
  if (!current || !title) return
  renaming.value = true
  try {
    await renameArtifactSeries(current.id, title)
    renameOpen.value = false
    app.notify('success', '系列标题已更新')
    await loadSeries()
  } catch (err) {
    app.notifyError(err)
  } finally {
    renaming.value = false
  }
}

watch(
  () => [props.taskId, props.refreshKey] as const,
  ([nextTaskId], [prevTaskId]) => {
    const taskChanged = nextTaskId !== prevTaskId
    if (!taskChanged && canvasMode.value === 'edit' && hasUnsavedChanges.value) {
      void loadSeries({ preserveEditDraft: true })
      return
    }
    canvasMode.value = 'read'
    void loadSeries()
  },
)

onMounted(() => void loadSeries())
</script>

<template>
  <section class="artifacts-panel">
    <LoadingState v-if="loading" compact label="正在加载成果…" />

    <div v-else-if="error" class="panel panel--error">
      <AppIcon name="alert" :size="16" />
      <div>
        <p class="panel--error__title">成果加载失败</p>
        <p class="panel--error__desc">{{ error }}</p>
      </div>
      <button type="button" class="btn btn--ghost btn--sm" @click="loadSeries()">重试</button>
    </div>

    <EmptyState
      v-else-if="seriesList.length === 0"
      icon="layers"
      title="还没有成果"
      description="在该任务中让 AI 总结、撰写或一键运行技能后，版本化成果会独立沉淀在这里。"
      compact
    />

    <div v-else class="artifacts-stack">
      <div class="artifacts-nav" :class="{ 'artifacts-nav--single': seriesList.length === 1 }">
        <div
          v-if="seriesList.length > 1"
          class="artifacts-series-strip"
          role="tablist"
          aria-label="成果系列"
        >
          <button
            v-for="series in seriesList"
            :key="series.id"
            type="button"
            role="tab"
            class="artifacts-series__head"
            :class="{ 'artifacts-series__head--active': selected?.id === series.id }"
            :aria-selected="selected?.id === series.id"
            @click="selectSeries(series.id)"
          >
            <AppIcon name="layers" :size="13" />
            <span class="artifacts-series__title">{{ series.title }}</span>
          </button>
        </div>
        <div v-else class="artifacts-series-kicker">
          <AppIcon name="layers" :size="12" />
          <span class="artifacts-series__title">{{ seriesList[0].title }}</span>
        </div>

        <div v-if="versions.length > 0" class="artifacts-version-bar">
          <span v-if="seriesList.length > 1" class="artifacts-version-bar__label">版本</span>
          <div class="artifacts-versions" role="group" aria-label="版本列表">
            <button
              v-for="artifact in versions"
              :key="artifact.id"
              type="button"
              class="artifacts-version"
              :class="{ 'artifacts-version--active': selectedArtifact?.id === artifact.id }"
              @click="selectVersion(artifact)"
            >
              <span class="num">v{{ artifact.version }}</span>
              <span v-if="selected?.current_artifact_id === artifact.id" class="artifacts-version__cur">当前</span>
            </button>
          </div>
        </div>
      </div>

      <article v-if="selectedArtifact" class="artifacts-preview">
        <header class="artifacts-preview__head">
          <div class="artifacts-preview__title-row">
            <h2 class="artifacts-preview__title">{{ selectedArtifact.title }}</h2>
            <div class="artifacts-preview__head-icons no-print">
              <UiTooltip :content="exporting ? '正在存入…' : '存入资料库'">
                <button
                  type="button"
                  class="btn btn--ghost btn--sm btn--icon"
                  aria-label="存入资料库"
                  :disabled="exporting"
                  @click="storeToLibrary"
                >
                  <AppIcon name="library" :size="14" />
                </button>
              </UiTooltip>
              <UiTooltip content="全屏画布">
                <button
                  type="button"
                  class="btn btn--ghost btn--sm btn--icon"
                  aria-label="全屏画布"
                  @click="zenOpen = true"
                >
                  <AppIcon name="maximize" :size="14" />
                </button>
              </UiTooltip>
              <UiPopover v-model:open="moreMenuOpen" align="end">
                <template #trigger>
                  <button
                    type="button"
                    class="btn btn--ghost btn--sm btn--icon"
                    title="更多操作"
                    aria-label="更多操作"
                  >
                    <AppIcon name="more" :size="15" />
                  </button>
                </template>
                <div class="ui-menu" role="menu" aria-label="成果更多操作">
                  <button type="button" role="menuitem" class="ui-menu__item" @click="openRename">
                    <AppIcon name="edit" :size="13" /> 重命名系列
                  </button>
                  <div class="ui-menu__sep" role="separator" />
                  <button
                    type="button"
                    role="menuitem"
                    class="ui-menu__item ui-menu__item--danger"
                    @click="requestDeleteCurrent"
                  >
                    <AppIcon name="trash" :size="13" /> 删除当前版本
                  </button>
                </div>
              </UiPopover>
            </div>
          </div>

          <p class="artifacts-preview__meta">
            <span class="artifacts-preview__ver num">v{{ selectedArtifact.version }}</span>
            <button
              v-if="selectedArtifact.source_message_id"
              type="button"
              class="artifacts-source-link"
              @click="emit('open-source-message', selectedArtifact.source_message_id)"
            >
              查看来源消息
            </button>
            <span class="artifacts-preview__dot" aria-hidden="true">·</span>
            <span class="num">{{ formatDateTime(selectedArtifact.created_at) }}</span>
          </p>

          <div class="canvas-toolbar no-print">
            <div class="canvas-seg" role="tablist" aria-label="成果画布模式">
              <button
                type="button"
                role="tab"
                class="canvas-seg__btn"
                :class="{ 'canvas-seg__btn--active': canvasMode === 'read' }"
                :aria-selected="canvasMode === 'read'"
                @click="setCanvasMode('read')"
              >
                <AppIcon name="eye" :size="12" /> 阅读
              </button>
              <button
                type="button"
                role="tab"
                class="canvas-seg__btn"
                :class="{ 'canvas-seg__btn--active': canvasMode === 'edit' }"
                :aria-selected="canvasMode === 'edit'"
                @click="setCanvasMode('edit')"
              >
                <AppIcon name="edit" :size="12" /> 编辑
              </button>
              <button
                type="button"
                role="tab"
                class="canvas-seg__btn"
                :class="{ 'canvas-seg__btn--active': canvasMode === 'diff' }"
                :aria-selected="canvasMode === 'diff'"
                title="版本对比（Diff）"
                @click="setCanvasMode('diff')"
              >
                <AppIcon name="diff" :size="12" /> 对比
              </button>
            </div>

            <div class="canvas-toolbar__actions">
              <button
                type="button"
                class="btn btn--secondary btn--sm canvas-rewrite-btn"
                title="选中段落后使用 AI 局部改写"
                @click="openRewriteDialog(canvasMode === 'edit' ? readerRef?.textareaRef : null)"
              >
                <AppIcon name="wand" :size="13" /> AI 改写
              </button>

              <UiPopover v-model:open="exportMenuOpen" align="end">
                <template #trigger>
                  <button
                    type="button"
                    class="btn btn--secondary btn--sm"
                    aria-label="导出成果"
                  >
                    <AppIcon name="download" :size="13" /> 导出
                    <AppIcon name="chevron-down" :size="12" />
                  </button>
                </template>
                <div class="ui-menu ui-menu--export" role="menu" aria-label="导出格式">
                  <div class="ui-menu__label">导出到本地</div>
                  <button
                    type="button"
                    role="menuitem"
                    class="ui-menu__item ui-menu__item--split"
                    @click="downloadDocx"
                  >
                    <span>Word 文档</span>
                    <span class="ui-menu__ext">.docx</span>
                  </button>
                  <button
                    type="button"
                    role="menuitem"
                    class="ui-menu__item ui-menu__item--split"
                    @click="downloadCurrent"
                  >
                    <span>Markdown</span>
                    <span class="ui-menu__ext">.md</span>
                  </button>
                </div>
              </UiPopover>
            </div>
          </div>
        </header>

        <div v-if="!isViewingCurrent" class="history-banner">
          <span>正在查看历史版本 <strong class="num">v{{ selectedArtifact.version }}</strong></span>
          <button type="button" class="btn btn--ghost btn--sm" :disabled="settingCurrent" @click="makeCurrentVersion">
            <AppIcon name="rotate-ccw" :size="12" />
            {{ settingCurrent ? '切换中…' : '设为当前版本' }}
          </button>
        </div>

        <ArtifactReaderEditor
          v-if="canvasMode !== 'diff'"
          ref="readerRef"
          :mode="canvasMode"
          :display-content="displayContent"
          :edit-draft="editDraft"
          :citations="selectedArtifact.citations"
          :saving-version="savingVersion"
          :next-version-number="nextVersionNumber"
          @update:edit-draft="editDraft = $event"
          @cancel="setCanvasMode('read')"
          @save="saveEditedVersion"
          @capture-selection="capturePreviewSelection"
          @open-citation="emit('open-citation', $event)"
        />
        <ArtifactDiffPanel
          v-else
          :versions="versions"
          :current-artifact-id="selected?.current_artifact_id ?? null"
          :base-id="diffBaseId"
          :target-id="diffTargetId"
          :lines="computedDiff"
          :stats="computedDiffStats"
          @update:base-id="diffBaseId = $event"
          @update:target-id="diffTargetId = $event"
        />
      </article>
      <p v-else class="artifacts-preview-empty">选择一个版本查看内容。</p>
    </div>

    <Modal :open="zenOpen && Boolean(selectedArtifact)" :title="selectedArtifact ? `${selectedArtifact.title} · v${selectedArtifact.version}` : ''" width="920px" @close="zenOpen = false">
      <div v-if="selectedArtifact" class="zen-canvas">
        <div class="zen-canvas__bar">
          <div class="canvas-seg" role="tablist" aria-label="全屏画布模式">
            <button type="button" class="canvas-seg__btn" :class="{ 'canvas-seg__btn--active': canvasMode === 'read' }" @click="setCanvasMode('read')">阅读</button>
            <button type="button" class="canvas-seg__btn" :class="{ 'canvas-seg__btn--active': canvasMode === 'edit' }" @click="setCanvasMode('edit')">编辑</button>
            <button type="button" class="canvas-seg__btn" :class="{ 'canvas-seg__btn--active': canvasMode === 'diff' }" @click="setCanvasMode('diff')">对比 Diff</button>
          </div>
          <button type="button" class="btn btn--secondary btn--sm" @click="openRewriteDialog(canvasMode === 'edit' ? zenReaderRef?.textareaRef : null)">
            <AppIcon name="wand" :size="13" /> AI 局部改写
          </button>
        </div>
        <ArtifactReaderEditor
          v-if="canvasMode !== 'diff'"
          ref="zenReaderRef"
          zen
          :mode="canvasMode"
          :display-content="displayContent"
          :edit-draft="editDraft"
          :citations="selectedArtifact.citations"
          :saving-version="savingVersion"
          :next-version-number="nextVersionNumber"
          @update:edit-draft="editDraft = $event"
          @cancel="setCanvasMode('read')"
          @save="saveEditedVersion"
          @open-citation="emit('open-citation', $event)"
        />
        <ArtifactDiffPanel
          v-else
          :versions="versions"
          :current-artifact-id="selected?.current_artifact_id ?? null"
          :base-id="diffBaseId"
          :target-id="diffTargetId"
          :lines="computedDiff"
          :stats="computedDiffStats"
          @update:base-id="diffBaseId = $event"
          @update:target-id="diffTargetId = $event"
        />
      </div>
      <template #footer>
        <button type="button" class="btn btn--secondary btn--sm" @click="downloadCurrent"><AppIcon name="download" :size="13" /> 下载 Markdown</button>
        <button type="button" class="btn btn--secondary btn--sm" @click="downloadDocx"><AppIcon name="file" :size="13" /> 导出 DOCX</button>
        <button type="button" class="btn btn--primary btn--sm" :disabled="exporting" @click="storeToLibrary"><AppIcon name="library" :size="13" /> {{ exporting ? '存入中…' : '存入资料库' }}</button>
      </template>
    </Modal>

    <ArtifactRewriteModal
      :open="rewriteOpen"
      :artifact="selectedArtifact"
      :presets="REWRITE_PRESETS"
      :selected-text="rewriteSelectedText"
      :instruction="rewriteInstruction"
      :rewriting="rewriting"
      :error="rewriteError"
      :preview="rewritePreview"
      :diff-lines="rewriteDiff"
      :applying="applyingRewrite"
      :next-version-number="nextVersionNumber"
      @close="rewriteOpen = false"
      @update:selected-text="rewriteSelectedText = $event"
      @update:instruction="rewriteInstruction = $event"
      @run-preview="runRewritePreview"
      @apply="applyRewriteAsNewVersion"
    />

    <Modal :open="Boolean(deleteTarget)" title="删除成果版本" width="420px" :dismissible="!deleting" @close="deleteTarget = null">
      <p class="artifacts-delete-copy">删除「{{ deleteTarget?.title }} v{{ deleteTarget?.version }}」后不可恢复；同系列其他版本不受影响。</p>
      <template #footer>
        <button type="button" class="btn btn--ghost" :disabled="deleting" @click="deleteTarget = null">取消</button>
        <button type="button" class="btn btn--danger" :disabled="deleting" @click="confirmDeleteArtifact">删除</button>
      </template>
    </Modal>

    <Modal :open="renameOpen" title="重命名成果系列" width="460px" :dismissible="!renaming" @close="renameOpen = false">
      <label class="field">
        <span class="field__label">系列标题</span>
        <input v-model="renameDraft" class="input" type="text" maxlength="300" />
      </label>
      <template #footer>
        <button type="button" class="btn btn--ghost" :disabled="renaming" @click="renameOpen = false">取消</button>
        <button type="button" class="btn btn--primary" :disabled="renaming" @click="submitRename">保存</button>
      </template>
    </Modal>
  </section>
</template>

<style scoped>
.artifacts-panel,
.artifacts-stack {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.artifacts-nav {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.artifacts-nav--single {
  flex-direction: row;
  flex-wrap: nowrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.artifacts-series-kicker {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
  color: var(--text-muted);
  font-size: var(--text-xs);
}
.artifacts-series-kicker .artifacts-series__title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.artifacts-series-strip,
.artifacts-versions,
.artifacts-version-bar,
.artifacts-preview__meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.artifacts-version-bar {
  flex-shrink: 0;
}
.artifacts-preview__title-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}
.artifacts-preview__head-icons {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  flex-shrink: 0;
}
.canvas-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}
.canvas-toolbar__actions {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}
.artifacts-series__head,
.artifacts-version {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  border: 1px solid var(--rule);
  border-radius: var(--radius);
  background: var(--bg-paper);
  color: var(--text-muted);
  font-size: var(--text-xs);
  white-space: nowrap;
  flex-shrink: 0;
  cursor: pointer;
}
.artifacts-series__head--active,
.artifacts-version--active {
  border-color: var(--accent-border);
  background: var(--accent-soft);
  color: var(--text);
  font-weight: 600;
}
.artifacts-version__cur {
  font-family: var(--font-sans);
  font-size: 10px;
  font-weight: 600;
  line-height: 1.2;
  padding: 1.5px 5px;
  border-radius: 4px;
  background: var(--accent-soft-strong);
  color: var(--accent);
}
.artifacts-preview {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 14px;
  border: 1px solid var(--rule);
  border-radius: var(--radius);
  background: var(--bg-paper);
}
.artifacts-preview__head {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--rule);
}
.artifacts-preview__title {
  margin: 0;
  flex: 1;
  min-width: 0;
  font-size: var(--text-md);
  line-height: 1.35;
}
.artifacts-preview__meta {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--text-muted);
}
.artifacts-source-link {
  border: 0;
  background: transparent;
  padding: 0;
  color: var(--accent);
  font-size: var(--text-xs);
  cursor: pointer;
}
.canvas-seg {
  display: inline-flex;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius);
  overflow: hidden;
}
.canvas-seg__btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 10px;
  border: 0;
  background: var(--bg-paper);
  color: var(--text-muted);
  font-size: var(--text-xs);
  cursor: pointer;
}
.canvas-seg__btn--active {
  background: var(--accent-soft);
  color: var(--accent);
  font-weight: 600;
}
.history-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 12px;
  border-radius: var(--radius);
  background: var(--bg-subtle);
  font-size: var(--text-xs);
}
.zen-canvas {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.zen-canvas__bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.artifacts-delete-btn {
  color: var(--tone-red);
}
.artifacts-delete-copy,
.artifacts-preview-empty {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--text-muted);
}
</style>
