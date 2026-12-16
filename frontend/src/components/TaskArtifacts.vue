<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import EmptyState from '@/components/EmptyState.vue'
import LoadingState from '@/components/LoadingState.vue'
import MarkdownText from '@/components/MarkdownText.vue'
import Modal from '@/components/Modal.vue'
import {
  artifactDownloadUrl,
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
const emit = defineEmits<{ 'open-source-message': [messageId: string] }>()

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

const previewBodyRef = ref<HTMLElement | null>(null)
const editorTextareaRef = ref<HTMLTextAreaElement | null>(null)
const zenTextareaRef = ref<HTMLTextAreaElement | null>(null)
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

const versions = computed(() => selected.value?.artifacts ?? [])

const nextVersionNumber = computed(() => {
  if (versions.value.length === 0) return 1
  return Math.max(...versions.value.map((v) => v.version)) + 1
})

const isViewingCurrent = computed(
  () =>
    Boolean(selected.value && selectedArtifact.value) &&
    selected.value!.current_artifact_id === selectedArtifact.value!.id,
)

const displayContent = computed(() => {
  const artifact = selectedArtifact.value
  const raw = artifact?.content ?? ''
  if (!artifact || !raw) return ''
  return stripDuplicateHeading(raw, artifact.title)
})

const hasUnsavedChanges = computed(
  () =>
    canvasMode.value === 'edit' &&
    Boolean(selectedArtifact.value) &&
    editDraft.value !== (selectedArtifact.value?.content ?? ''),
)

const diffBaseArtifact = computed(
  () => versions.value.find((item) => item.id === diffBaseId.value) ?? null,
)
const diffTargetArtifact = computed(
  () => versions.value.find((item) => item.id === diffTargetId.value) ?? null,
)

const computedDiff = computed(() => {
  const baseText = diffBaseArtifact.value?.content ?? ''
  const targetText = diffTargetArtifact.value?.content ?? ''
  return diffLines(baseText, targetText)
})

const computedDiffStats = computed(() => diffStats(computedDiff.value))

const rewriteDiff = computed(() => {
  if (!rewritePreview.value) return []
  return diffLines(rewritePreview.value.original_text, rewritePreview.value.rewritten_text)
})

function syncDiffDefaults(target: Artifact | null): void {
  if (!target || versions.value.length === 0) {
    diffBaseId.value = ''
    diffTargetId.value = ''
    return
  }
  diffTargetId.value = target.id
  const idx = versions.value.findIndex((item) => item.id === target.id)
  if (idx > 0) {
    diffBaseId.value = versions.value[idx - 1].id
  } else if (versions.value.length > 1) {
    diffBaseId.value = versions.value[0].id === target.id ? versions.value[1].id : versions.value[0].id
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
  if (canvasMode.value === 'edit') {
    editDraft.value = artifact.content ?? ''
  } else if (canvasMode.value === 'diff') {
    syncDiffDefaults(artifact)
  }
}

function capturePreviewSelection(): void {
  const sel = window.getSelection()?.toString().trim() ?? ''
  if (sel && previewBodyRef.value) {
    const anchor = window.getSelection()?.anchorNode
    if (anchor && previewBodyRef.value.contains(anchor)) {
      capturedSelection.value = sel
      return
    }
  }
  if (!sel) capturedSelection.value = ''
}

function downloadCurrent(): void {
  if (!selectedArtifact.value) return
  window.location.assign(artifactDownloadUrl(selectedArtifact.value.id))
}

async function storeToLibrary(): Promise<void> {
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

  if (fromEditorTextarea) {
    const start = fromEditorTextarea.selectionStart
    const end = fromEditorTextarea.selectionEnd
    if (start < end) {
      rewriteSelectedText.value = fromEditorTextarea.value.slice(start, end)
      if (!hasUnsavedChanges.value) {
        rewriteSelectionRange.value = { start, end }
      }
      rewriteOpen.value = true
      return
    }
  }

  const winSel = window.getSelection()?.toString().trim() ?? ''
  const candidate = winSel || capturedSelection.value
  if (candidate) {
    rewriteSelectedText.value = candidate
  } else {
    // 默认预填第一段非标题文本，方便直接调整或替换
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
  const selectedText = rewriteSelectedText.value.trim()
  const instruction = rewriteInstruction.value.trim()
  if (!selectedText || !instruction) return

  rewriting.value = true
  rewriteError.value = null
  rewritePreview.value = null
  try {
    rewritePreview.value = await rewriteArtifactSelection(artifact.id, {
      selected_text: rewriteSelectedText.value,
      instruction,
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

async function loadSeries(): Promise<void> {
  loading.value = true
  error.value = null
  try {
    seriesList.value = await listArtifactSeries(props.taskId)
    if (seriesList.value.length === 0) {
      selected.value = null
      selectedArtifact.value = null
      return
    }
    const currentId = selected.value?.id
    const target =
      seriesList.value.find((item) => item.id === currentId) ?? seriesList.value[0]
    await selectSeries(target.id)
  } catch (err) {
    error.value = errorMessage(err)
  } finally {
    loading.value = false
  }
}

async function selectSeries(seriesId: string, preferArtifactId?: string): Promise<void> {
  try {
    const detail = await getArtifactSeries(seriesId)
    selected.value = detail
    const preferred = preferArtifactId
      ? detail.artifacts.find((item) => item.id === preferArtifactId)
      : undefined
    const current = detail.artifacts.find((item) => item.id === detail.current_artifact_id)
    const nextArtifact =
      preferred ?? current ?? detail.artifacts[detail.artifacts.length - 1] ?? null
    selectedArtifact.value = nextArtifact
    if (canvasMode.value === 'edit' && nextArtifact) {
      editDraft.value = nextArtifact.content ?? ''
    } else if (canvasMode.value === 'diff') {
      syncDiffDefaults(nextArtifact)
    }
  } catch (err) {
    error.value = errorMessage(err)
  }
}

function openRename(): void {
  if (!selected.value) return
  renameDraft.value = selected.value.title
  renameOpen.value = true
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
  () => [props.taskId, props.refreshKey],
  () => {
    canvasMode.value = 'read'
    void loadSeries()
  },
)

onMounted(() => {
  void loadSeries()
})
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
      <button type="button" class="btn btn--ghost btn--sm" @click="loadSeries">重试</button>
    </div>

    <EmptyState
      v-else-if="seriesList.length === 0"
      icon="layers"
      title="还没有成果"
      description="在该任务中让 AI 总结、撰写或执行技能后，版本化 Markdown 成果会独立沉淀在这里。"
      compact
    />

    <!-- Precision Reading & Canvas Layout -->
    <div v-else class="artifacts-stack">
      <div class="artifacts-nav" :class="{ 'artifacts-nav--single': seriesList.length === 1 }">
        <div class="artifacts-series-strip" role="tablist" aria-label="成果系列">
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

        <div v-if="versions.length > 0" class="artifacts-version-bar">
          <span v-if="seriesList.length > 1" class="artifacts-version-bar__label">版本</span>
          <div class="artifacts-versions" role="group" aria-label="版本列表">
            <button
              v-for="artifact in versions"
              :key="artifact.id"
              type="button"
              class="artifacts-version num"
              :class="{ 'artifacts-version--active': selectedArtifact?.id === artifact.id }"
              @click="selectVersion(artifact)"
            >
              <span>v{{ artifact.version }}</span>
              <span
                v-if="selected?.current_artifact_id === artifact.id"
                class="artifacts-version__cur"
              >
                当前
              </span>
            </button>
          </div>
        </div>
      </div>

      <article v-if="selectedArtifact" class="artifacts-preview">
        <header class="artifacts-preview__head">
          <div class="artifacts-preview__title-row">
            <h2 class="artifacts-preview__title">{{ selectedArtifact.title }}</h2>
            <button
              type="button"
              class="btn btn--ghost btn--sm btn--icon"
              title="全屏画布（阅读 / 编辑 / 对比）"
              aria-label="全屏画布"
              @click="zenOpen = true"
            >
              <AppIcon name="maximize" :size="14" />
            </button>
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

          <div class="canvas-toolbar">
            <div class="canvas-seg" role="tablist" aria-label="成果画布模式">
              <button
                type="button"
                role="tab"
                class="canvas-seg__btn"
                :class="{ 'canvas-seg__btn--active': canvasMode === 'read' }"
                :aria-selected="canvasMode === 'read'"
                @click="setCanvasMode('read')"
              >
                <AppIcon name="eye" :size="12" />
                阅读
              </button>
              <button
                type="button"
                role="tab"
                class="canvas-seg__btn"
                :class="{ 'canvas-seg__btn--active': canvasMode === 'edit' }"
                :aria-selected="canvasMode === 'edit'"
                @click="setCanvasMode('edit')"
              >
                <AppIcon name="edit" :size="12" />
                编辑
              </button>
              <button
                type="button"
                role="tab"
                class="canvas-seg__btn"
                :class="{ 'canvas-seg__btn--active': canvasMode === 'diff' }"
                :aria-selected="canvasMode === 'diff'"
                @click="setCanvasMode('diff')"
              >
                <AppIcon name="diff" :size="12" />
                对比 Diff
              </button>
            </div>

            <button
              type="button"
              class="btn btn--secondary btn--sm canvas-rewrite-btn"
              title="选中一段文字后点击，或点击后指定片段由 AI 局部改写"
              @click="openRewriteDialog(canvasMode === 'edit' ? editorTextareaRef : null)"
            >
              <AppIcon name="wand" :size="13" />
              AI 局部改写
            </button>
          </div>

          <div class="artifacts-preview__actions">
            <button type="button" class="btn btn--secondary btn--sm" @click="downloadCurrent">
              <AppIcon name="download" :size="13" />
              下载
            </button>
            <button
              type="button"
              class="btn btn--secondary btn--sm"
              :disabled="exporting"
              title="复制到全局资料库，之后可被任意项目或任务引用"
              @click="storeToLibrary"
            >
              <AppIcon name="library" :size="13" />
              {{ exporting ? '存入中…' : '存入资料库' }}
            </button>
            <button type="button" class="btn btn--ghost btn--sm" @click="openRename">
              重命名
            </button>
            <button
              type="button"
              class="btn btn--ghost btn--sm artifacts-delete-btn"
              @click="deleteTarget = selectedArtifact"
            >
              删除
            </button>
          </div>
        </header>

        <div v-if="!isViewingCurrent" class="history-banner">
          <span>正在查看历史版本 <strong class="num">v{{ selectedArtifact.version }}</strong></span>
          <button
            type="button"
            class="btn btn--ghost btn--sm"
            :disabled="settingCurrent"
            @click="makeCurrentVersion"
          >
            <AppIcon name="rotate-ccw" :size="12" />
            {{ settingCurrent ? '切换中…' : '设为当前版本' }}
          </button>
        </div>

        <div
          v-if="canvasMode === 'read'"
          ref="previewBodyRef"
          class="artifacts-preview__body"
          @mouseup="capturePreviewSelection"
          @keyup="capturePreviewSelection"
        >
          <MarkdownText :text="displayContent" />
        </div>

        <div v-else-if="canvasMode === 'edit'" class="canvas-editor">
          <textarea
            ref="editorTextareaRef"
            v-model="editDraft"
            class="canvas-editor__textarea"
            rows="16"
            placeholder="在此直接编辑成果 Markdown 内容…"
          />
          <div class="canvas-editor__foot">
            <span class="canvas-editor__count num">{{ editDraft.length }} 字</span>
            <div class="canvas-editor__btns">
              <button
                type="button"
                class="btn btn--ghost btn--sm"
                :disabled="savingVersion"
                @click="setCanvasMode('read')"
              >
                取消
              </button>
              <button
                type="button"
                class="btn btn--primary btn--sm"
                :disabled="savingVersion || !editDraft.trim()"
                @click="saveEditedVersion"
              >
                <span v-if="savingVersion" class="spinner spinner--sm" />
                保存为 v{{ nextVersionNumber }}
              </button>
            </div>
          </div>
        </div>

        <div v-else class="canvas-diff">
          <div v-if="versions.length < 2" class="canvas-diff__single">
            当前系列只有 1 个版本；保存编辑或 AI 局部改写后即可进行版本对比。
          </div>
          <template v-else>
            <div class="canvas-diff__controls">
              <label class="canvas-diff__select-wrap">
                <span>基准</span>
                <select v-model="diffBaseId" class="select select--compact">
                  <option v-for="v in versions" :key="v.id" :value="v.id">
                    v{{ v.version }}{{ selected?.current_artifact_id === v.id ? ' (当前)' : '' }}
                  </option>
                </select>
              </label>
              <span class="canvas-diff__arrow">→</span>
              <label class="canvas-diff__select-wrap">
                <span>对比</span>
                <select v-model="diffTargetId" class="select select--compact">
                  <option v-for="v in versions" :key="v.id" :value="v.id">
                    v{{ v.version }}{{ selected?.current_artifact_id === v.id ? ' (当前)' : '' }}
                  </option>
                </select>
              </label>
              <span class="canvas-diff__summary num">
                <em class="diff-stat--add">+{{ computedDiffStats.added }}</em>
                <em class="diff-stat--del">-{{ computedDiffStats.removed }}</em>
              </span>
            </div>

            <div class="diff-lines">
              <div
                v-for="(line, idx) in computedDiff"
                :key="idx"
                class="diff-line"
                :class="`diff-line--${line.type}`"
              >
                <span class="diff-line__sign num">
                  {{ line.type === 'add' ? '+' : line.type === 'del' ? '-' : ' ' }}
                </span>
                <span class="diff-line__text">{{ line.text || ' ' }}</span>
              </div>
            </div>
          </template>
        </div>
      </article>

      <p v-else class="artifacts-preview-empty">选择一个版本查看内容。</p>
    </div>

    <!-- Zen Fullscreen Artifact Canvas (Read / Edit / Diff) -->
    <Modal
      :open="zenOpen && Boolean(selectedArtifact)"
      :title="selectedArtifact ? `${selectedArtifact.title} · v${selectedArtifact.version}` : ''"
      width="920px"
      @close="zenOpen = false"
    >
      <div v-if="selectedArtifact" class="zen-canvas">
        <div class="zen-canvas__bar">
          <div class="canvas-seg" role="tablist" aria-label="全屏画布模式">
            <button
              type="button"
              class="canvas-seg__btn"
              :class="{ 'canvas-seg__btn--active': canvasMode === 'read' }"
              @click="setCanvasMode('read')"
            >
              阅读
            </button>
            <button
              type="button"
              class="canvas-seg__btn"
              :class="{ 'canvas-seg__btn--active': canvasMode === 'edit' }"
              @click="setCanvasMode('edit')"
            >
              编辑
            </button>
            <button
              type="button"
              class="canvas-seg__btn"
              :class="{ 'canvas-seg__btn--active': canvasMode === 'diff' }"
              @click="setCanvasMode('diff')"
            >
              对比 Diff
            </button>
          </div>

          <button
            type="button"
            class="btn btn--secondary btn--sm"
            @click="openRewriteDialog(canvasMode === 'edit' ? zenTextareaRef : null)"
          >
            <AppIcon name="wand" :size="13" />
            AI 局部改写
          </button>
        </div>

        <div v-if="canvasMode === 'read'" class="zen-reader">
          <MarkdownText :text="displayContent" />
        </div>

        <div v-else-if="canvasMode === 'edit'" class="canvas-editor canvas-editor--zen">
          <textarea
            ref="zenTextareaRef"
            v-model="editDraft"
            class="canvas-editor__textarea canvas-editor__textarea--zen"
            rows="20"
            placeholder="在此编辑成果 Markdown 内容…"
          />
          <div class="canvas-editor__foot">
            <span class="canvas-editor__count num">{{ editDraft.length }} 字</span>
            <div class="canvas-editor__btns">
              <button
                type="button"
                class="btn btn--ghost btn--sm"
                :disabled="savingVersion"
                @click="setCanvasMode('read')"
              >
                取消
              </button>
              <button
                type="button"
                class="btn btn--primary btn--sm"
                :disabled="savingVersion || !editDraft.trim()"
                @click="saveEditedVersion"
              >
                <span v-if="savingVersion" class="spinner spinner--sm" />
                保存为 v{{ nextVersionNumber }}
              </button>
            </div>
          </div>
        </div>

        <div v-else class="canvas-diff">
          <div v-if="versions.length < 2" class="canvas-diff__single">
            当前系列只有 1 个版本；保存编辑或 AI 局部改写后即可进行版本对比。
          </div>
          <template v-else>
            <div class="canvas-diff__controls">
              <label class="canvas-diff__select-wrap">
                <span>基准</span>
                <select v-model="diffBaseId" class="select select--compact">
                  <option v-for="v in versions" :key="v.id" :value="v.id">
                    v{{ v.version }}{{ selected?.current_artifact_id === v.id ? ' (当前)' : '' }}
                  </option>
                </select>
              </label>
              <span class="canvas-diff__arrow">→</span>
              <label class="canvas-diff__select-wrap">
                <span>对比</span>
                <select v-model="diffTargetId" class="select select--compact">
                  <option v-for="v in versions" :key="v.id" :value="v.id">
                    v{{ v.version }}{{ selected?.current_artifact_id === v.id ? ' (当前)' : '' }}
                  </option>
                </select>
              </label>
              <span class="canvas-diff__summary num">
                <em class="diff-stat--add">+{{ computedDiffStats.added }}</em>
                <em class="diff-stat--del">-{{ computedDiffStats.removed }}</em>
              </span>
            </div>

            <div class="diff-lines">
              <div
                v-for="(line, idx) in computedDiff"
                :key="idx"
                class="diff-line"
                :class="`diff-line--${line.type}`"
              >
                <span class="diff-line__sign num">
                  {{ line.type === 'add' ? '+' : line.type === 'del' ? '-' : ' ' }}
                </span>
                <span class="diff-line__text">{{ line.text || ' ' }}</span>
              </div>
            </div>
          </template>
        </div>
      </div>
      <template #footer>
        <button type="button" class="btn btn--secondary btn--sm" @click="downloadCurrent">
          <AppIcon name="download" :size="13" />
          下载 Markdown
        </button>
        <button
          type="button"
          class="btn btn--primary btn--sm"
          :disabled="exporting"
          @click="storeToLibrary"
        >
          <AppIcon name="library" :size="13" />
          {{ exporting ? '存入中…' : '存入资料库' }}
        </button>
      </template>
    </Modal>

    <!-- AI Partial Rewrite Modal -->
    <Modal
      :open="rewriteOpen"
      title="AI 局部改写"
      width="680px"
      :z-index="220"
      :dismissible="!rewriting && !applyingRewrite"
      @close="rewriteOpen = false"
    >
      <div class="rewrite-modal">
        <label class="field">
          <span class="field__label">待改写片段（来自 v{{ selectedArtifact?.version }} 原文）</span>
          <textarea
            v-model="rewriteSelectedText"
            class="rewrite-modal__textarea"
            rows="5"
            placeholder="粘贴或微调需要局部改写的原文段落…"
          />
        </label>

        <div class="rewrite-presets">
          <button
            v-for="preset in REWRITE_PRESETS"
            :key="preset"
            type="button"
            class="rewrite-preset"
            @click="rewriteInstruction = preset"
          >
            {{ preset }}
          </button>
        </div>

        <label class="field">
          <span class="field__label">改写要求</span>
          <input
            v-model="rewriteInstruction"
            type="text"
            class="input"
            placeholder="例如：补充量化指标并改写得更紧凑"
            @keydown.enter.prevent="runRewritePreview"
          />
        </label>

        <div v-if="rewriteError" class="panel panel--error">
          <AppIcon name="alert" :size="15" />
          <p class="panel--error__desc">{{ rewriteError }}</p>
        </div>

        <div v-if="rewritePreview" class="rewrite-preview">
          <div class="rewrite-preview__head">
            <span>改写差异预览</span>
            <span class="num">{{ rewritePreview.provider }} / {{ rewritePreview.model }}</span>
          </div>
          <div class="diff-lines">
            <div
              v-for="(line, idx) in rewriteDiff"
              :key="idx"
              class="diff-line"
              :class="`diff-line--${line.type}`"
            >
              <span class="diff-line__sign num">
                {{ line.type === 'add' ? '+' : line.type === 'del' ? '-' : ' ' }}
              </span>
              <span class="diff-line__text">{{ line.text || ' ' }}</span>
            </div>
          </div>
        </div>
      </div>

      <template #footer>
        <button
          type="button"
          class="btn btn--ghost"
          :disabled="rewriting || applyingRewrite"
          @click="rewriteOpen = false"
        >
          取消
        </button>
        <button
          type="button"
          class="btn btn--secondary"
          :disabled="rewriting || applyingRewrite || !rewriteSelectedText.trim() || !rewriteInstruction.trim()"
          @click="runRewritePreview"
        >
          <span v-if="rewriting" class="spinner spinner--sm" />
          {{ rewritePreview ? '重新生成' : '生成改写预览' }}
        </button>
        <button
          v-if="rewritePreview"
          type="button"
          class="btn btn--primary"
          :disabled="applyingRewrite"
          @click="applyRewriteAsNewVersion"
        >
          <span v-if="applyingRewrite" class="spinner spinner--sm" />
          采纳并保存为 v{{ nextVersionNumber }}
        </button>
      </template>
    </Modal>

    <Modal
      :open="Boolean(deleteTarget)"
      title="删除成果版本"
      width="420px"
      :dismissible="!deleting"
      @close="deleteTarget = null"
    >
      <p class="artifacts-delete-copy">
        删除「{{ deleteTarget?.title }} v{{ deleteTarget?.version }}」后不可恢复；
        同系列其他版本不受影响。
      </p>
      <template #footer>
        <button type="button" class="btn btn--ghost" :disabled="deleting" @click="deleteTarget = null">
          取消
        </button>
        <button type="button" class="btn btn--danger" :disabled="deleting" @click="confirmDeleteArtifact">
          删除
        </button>
      </template>
    </Modal>

    <Modal
      :open="renameOpen"
      title="重命名成果系列"
      width="460px"
      :dismissible="!renaming"
      @close="renameOpen = false"
    >
      <label class="field">
        <span class="field__label">系列标题</span>
        <input v-model="renameDraft" class="input" type="text" maxlength="300" />
      </label>
      <template #footer>
        <button type="button" class="btn btn--ghost" :disabled="renaming" @click="renameOpen = false">
          取消
        </button>
        <button type="button" class="btn btn--primary" :disabled="renaming" @click="submitRename">
          保存
        </button>
      </template>
    </Modal>
  </section>
</template>

<style scoped>
/* Precision Reading Register: predictable, calm, full-width inside narrow Inspector */

.artifacts-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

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
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 12px;
}

.artifacts-nav--single .artifacts-series__head {
  padding: 4px 8px;
  border-color: transparent;
  background: transparent;
  color: var(--text-secondary);
}

.artifacts-nav--single .artifacts-series__head--active {
  border-color: var(--tone-emerald-border);
  background: var(--tone-emerald-soft);
  color: var(--tone-emerald);
}

.artifacts-series-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.artifacts-series__head {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 100%;
  padding: 6px 10px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--bg-paper);
  color: var(--text-secondary);
  font-size: var(--text-xs);
  font-weight: 500;
  cursor: pointer;
  transition:
    border-color var(--dur-1) var(--ease-soft),
    background-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.artifacts-series__head:hover {
  border-color: var(--rule-strong);
  color: var(--text);
}

.artifacts-series__head--active {
  border-color: var(--tone-emerald-border);
  background: var(--tone-emerald-soft);
  color: var(--tone-emerald);
  font-weight: 600;
}

.artifacts-series__title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.artifacts-version-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.artifacts-version-bar__label {
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.artifacts-versions {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.artifacts-version {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 24px;
  padding: 0 8px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-pill);
  background: transparent;
  color: var(--text-muted);
  font-size: 11.5px;
  cursor: pointer;
  transition:
    border-color var(--dur-1) var(--ease-soft),
    background-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.artifacts-version:hover {
  border-color: var(--rule-strong);
  color: var(--text);
}

.artifacts-version--active {
  border-color: var(--accent-border);
  background: var(--accent-soft);
  color: var(--accent);
  font-weight: 600;
}

.artifacts-version__cur {
  font-family: var(--font-sans);
  font-size: 10.5px;
  opacity: 0.85;
}

.artifacts-preview {
  display: flex;
  flex-direction: column;
  border: 1px solid var(--rule);
  border-radius: var(--radius-lg);
  background: var(--bg-paper);
  box-shadow: var(--shadow-xs);
  overflow: hidden;
}

.artifacts-preview__head {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 14px 16px;
  border-bottom: 1px solid var(--rule);
  background: var(--bg-subtle);
}

.artifacts-preview__title-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}

.artifacts-preview__title {
  margin: 0;
  font-size: var(--text-md);
  font-weight: 600;
  line-height: 1.35;
  color: var(--text);
  overflow-wrap: anywhere;
}

.artifacts-preview__meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin: 0;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.artifacts-preview__ver {
  padding: 1px 6px;
  border-radius: var(--radius-xs);
  background: var(--tone-emerald-soft);
  color: var(--tone-emerald);
  font-weight: 600;
}

.artifacts-source-link {
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--accent);
  font-size: var(--text-xs);
  font-weight: 500;
  text-decoration: underline;
  text-underline-offset: 2px;
  cursor: pointer;
}

.artifacts-source-link:hover {
  color: var(--accent-hover);
}

.artifacts-preview__dot {
  color: var(--text-faint);
}

.canvas-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-top: 2px;
}

.canvas-seg {
  display: inline-flex;
  padding: 2px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--bg-paper);
}

.canvas-seg__btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 26px;
  padding: 0 9px;
  border: 0;
  border-radius: var(--radius-xs);
  background: transparent;
  color: var(--text-muted);
  font-size: var(--text-xs);
  font-weight: 500;
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.canvas-seg__btn:hover {
  color: var(--text);
}

.canvas-seg__btn--active {
  background: var(--accent-soft);
  color: var(--accent);
  font-weight: 600;
}

.canvas-rewrite-btn {
  margin-left: auto;
}

.artifacts-preview__actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  padding-top: 2px;
}

.artifacts-delete-btn {
  margin-left: auto;
  color: var(--text-muted);
}

.artifacts-delete-btn:hover {
  color: var(--danger);
  background: var(--danger-soft);
}

.history-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 14px;
  border-bottom: 1px solid var(--warning-border);
  background: var(--warning-soft);
  font-size: var(--text-xs);
  color: var(--text-secondary);
}

.artifacts-preview__body {
  padding: 18px 18px 22px;
}

.canvas-editor {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px;
}

.canvas-editor--zen {
  padding: 0;
}

.canvas-editor__textarea {
  width: 100%;
  min-height: 300px;
  padding: 12px 14px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-sm);
  background: var(--bg);
  color: var(--text);
  font-family: var(--font-mono);
  font-size: 13px;
  line-height: 1.65;
  resize: vertical;
}

.canvas-editor__textarea--zen {
  min-height: 440px;
}

.canvas-editor__textarea:focus {
  outline: none;
  border-color: var(--accent);
  box-shadow: 0 0 0 3px var(--accent-soft);
}

.canvas-editor__foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.canvas-editor__count {
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.canvas-editor__btns {
  display: flex;
  align-items: center;
  gap: 8px;
}

.canvas-diff {
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.canvas-diff__single {
  padding: 16px;
  border: 1px dashed var(--rule-strong);
  border-radius: var(--radius-sm);
  text-align: center;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.canvas-diff__controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.canvas-diff__select-wrap {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.canvas-diff__arrow {
  color: var(--text-faint);
  font-size: var(--text-xs);
}

.canvas-diff__summary {
  margin-left: auto;
  display: inline-flex;
  gap: 8px;
  font-size: var(--text-xs);
  font-weight: 600;
}

.diff-stat--add {
  font-style: normal;
  color: var(--tone-emerald);
}

.diff-stat--del {
  font-style: normal;
  color: var(--danger);
}

.diff-lines {
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--bg);
  overflow-x: auto;
  font-family: var(--font-mono);
  font-size: 12px;
  line-height: 1.6;
}

.diff-line {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 2px 10px;
  white-space: pre-wrap;
  word-break: break-word;
}

.diff-line--add {
  background: var(--tone-emerald-soft);
  color: var(--text);
}

.diff-line--del {
  background: var(--danger-soft);
  color: var(--text-secondary);
}

.diff-line__sign {
  flex-shrink: 0;
  width: 12px;
  color: var(--text-faint);
  user-select: none;
}

.diff-line--add .diff-line__sign {
  color: var(--tone-emerald);
  font-weight: 700;
}

.diff-line--del .diff-line__sign {
  color: var(--danger);
  font-weight: 700;
}

.diff-line__text {
  min-width: 0;
  flex: 1;
}

.artifacts-preview-empty {
  margin: 0;
  padding: 24px 0;
  text-align: center;
  font-size: var(--text-sm);
  color: var(--text-muted);
}

.zen-canvas {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.zen-canvas__bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.zen-reader {
  max-width: 72ch;
  margin: 0 auto;
  padding: 4px 0;
  width: 100%;
}

.rewrite-modal {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.rewrite-modal__textarea {
  width: 100%;
  padding: 10px 12px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-sm);
  background: var(--bg);
  color: var(--text);
  font-family: var(--font-mono);
  font-size: 12.5px;
  line-height: 1.55;
  resize: vertical;
}

.rewrite-presets {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.rewrite-preset {
  height: 26px;
  padding: 0 10px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-pill);
  background: var(--bg-subtle);
  color: var(--text-secondary);
  font-size: var(--text-xs);
  cursor: pointer;
  transition:
    border-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.rewrite-preset:hover {
  border-color: var(--accent-border);
  color: var(--accent);
}

.rewrite-preview {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.rewrite-preview__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.artifacts-delete-copy {
  margin: 0;
  font-size: var(--text-sm);
  line-height: 1.65;
  color: var(--text-secondary);
}

.field {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.field__label {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--text-secondary);
}
</style>
