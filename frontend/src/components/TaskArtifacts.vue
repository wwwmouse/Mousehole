<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import EmptyState from '@/components/EmptyState.vue'
import LoadingState from '@/components/LoadingState.vue'
import MarkdownText from '@/components/MarkdownText.vue'
import Modal from '@/components/Modal.vue'
import {
  artifactDownloadUrl,
  deleteArtifact,
  exportArtifactToLibrary,
  getArtifactSeries,
  listArtifactSeries,
  renameArtifactSeries,
} from '@/api/endpoints'
import type { Artifact, ArtifactSeries, ArtifactSeriesDetail } from '@/api/types'
import { useAppStore } from '@/stores/app'
import { errorMessage } from '@/utils/errors'
import { formatDateTime } from '@/utils/format'

const props = defineProps<{ taskId: string; refreshKey?: number }>()
const emit = defineEmits<{ 'open-source-message': [messageId: string] }>()

const app = useAppStore()

const seriesList = ref<ArtifactSeries[]>([])
const selected = ref<ArtifactSeriesDetail | null>(null)
const selectedArtifact = ref<Artifact | null>(null)
const loading = ref(true)
const error = ref<string | null>(null)

const renameOpen = ref(false)
const renameDraft = ref('')
const renaming = ref(false)

const deleteTarget = ref<Artifact | null>(null)
const deleting = ref(false)
const exporting = ref(false)
const zenOpen = ref(false)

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
    app.notify('success', `已存入 Library：${file.filename}`)
  } catch (err) {
    app.notifyError(err)
  } finally {
    exporting.value = false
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

const versions = computed(() => selected.value?.artifacts ?? [])

const displayContent = computed(() => {
  const artifact = selectedArtifact.value
  const raw = artifact?.content ?? ''
  if (!artifact || !raw) return ''
  const trimmedTitle = artifact.title.trim()
  if (!trimmedTitle) return raw
  const lines = raw.replace(/\r\n?/g, '\n').split('\n')
  const firstIdx = lines.findIndex((line) => line.trim() !== '')
  if (firstIdx === -1) return raw
  const headingMatch = /^#\s+(.+?)\s*$/.exec(lines[firstIdx])
  if (headingMatch && headingMatch[1].trim() === trimmedTitle) {
    return lines.slice(firstIdx + 1).join('\n').replace(/^\n+/, '')
  }
  return raw
})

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

async function selectSeries(seriesId: string): Promise<void> {
  try {
    const detail = await getArtifactSeries(seriesId)
    selected.value = detail
    const current = detail.artifacts.find((item) => item.id === detail.current_artifact_id)
    selectedArtifact.value =
      current ?? detail.artifacts[detail.artifacts.length - 1] ?? null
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
      description="在该任务中让 AI 总结、撰写或执行 Skill 后，版本化 Markdown 成果会独立沉淀在这里。"
      compact
    />

    <!-- Precision Reading Layout: vertical stacked selector + full-width editorial sheet -->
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
              @click="selectedArtifact = artifact"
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
              title="全屏沉浸阅读"
              aria-label="全屏沉浸阅读"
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

          <div class="artifacts-preview__actions">
            <button type="button" class="btn btn--secondary btn--sm" @click="downloadCurrent">
              <AppIcon name="download" :size="13" />
              下载
            </button>
            <button
              type="button"
              class="btn btn--secondary btn--sm"
              :disabled="exporting"
              title="复制到 Global Library，之后可被任意 Project 或 Task 引用"
              @click="storeToLibrary"
            >
              <AppIcon name="library" :size="13" />
              {{ exporting ? '存入中…' : '存入 Library' }}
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

        <div class="artifacts-preview__body">
          <MarkdownText :text="displayContent" />
        </div>
      </article>

      <p v-else class="artifacts-preview-empty">选择一个版本查看内容。</p>
    </div>

    <!-- Zen Fullscreen Artifact Reader (precision, calm, wide reading measure) -->
    <Modal
      :open="zenOpen && Boolean(selectedArtifact)"
      :title="selectedArtifact ? `${selectedArtifact.title} · v${selectedArtifact.version}` : ''"
      width="860px"
      @close="zenOpen = false"
    >
      <div class="zen-reader">
        <MarkdownText v-if="selectedArtifact" :text="displayContent" />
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

.artifacts-preview__actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  padding-top: 4px;
}

.artifacts-delete-btn {
  margin-left: auto;
  color: var(--text-muted);
}

.artifacts-delete-btn:hover {
  color: var(--danger);
  background: var(--danger-soft);
}

.artifacts-preview__body {
  padding: 18px 18px 22px;
}

.artifacts-preview-empty {
  margin: 0;
  padding: 24px 0;
  text-align: center;
  font-size: var(--text-sm);
  color: var(--text-muted);
}

.zen-reader {
  max-width: 72ch;
  margin: 0 auto;
  padding: 4px 0;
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
