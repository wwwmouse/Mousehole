<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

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

const props = defineProps<{ taskId: string }>()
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
    app.notify('success', '成果已删除')
    await loadSeries()
  } catch (err) {
    app.notifyError(err)
  } finally {
    deleting.value = false
  }
}

const versions = computed(() => selected.value?.artifacts ?? [])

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
    // Open on the current version rather than the oldest one.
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

onMounted(() => {
  void loadSeries()
})
</script>

<template>
  <section class="artifacts-panel">
    <LoadingState v-if="loading" label="正在加载成果…" />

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
      icon="file"
      title="还没有成果"
      description="在该 Task 中执行 Skill 后，产出的 Markdown 成果会出现在这里。"
    />

    <div v-else class="artifacts-layout">
      <aside class="artifacts-sidebar">
        <div v-for="series in seriesList" :key="series.id" class="artifacts-series">
          <button
            type="button"
            class="artifacts-series__head"
            :class="{ 'artifacts-series__head--active': selected?.id === series.id }"
            data-glow
            @click="selectSeries(series.id)"
          >
            <AppIcon name="file" :size="14" />
            <span class="artifacts-series__title">{{ series.title }}</span>
          </button>
          <ul v-if="selected?.id === series.id" class="artifacts-versions">
            <li v-for="artifact in versions" :key="artifact.id">
              <button
                type="button"
                class="artifacts-version"
                :class="{ 'artifacts-version--active': selectedArtifact?.id === artifact.id }"
                data-glow
                @click="selectedArtifact = artifact"
              >
                v{{ artifact.version }}
                <span v-if="series.current_artifact_id === artifact.id" class="chip chip--muted">
                  当前
                </span>
              </button>
            </li>
          </ul>
        </div>
      </aside>

      <article v-if="selectedArtifact" class="artifacts-preview card" data-glow>
        <header class="artifacts-preview__head">
          <div>
            <h2 class="artifacts-preview__title">{{ selectedArtifact.title }}</h2>
            <p class="artifacts-preview__meta">
              v{{ selectedArtifact.version }}
              <button
                v-if="selectedArtifact.source_message_id"
                type="button"
                class="artifacts-source-link"
                @click="emit('open-source-message', selectedArtifact.source_message_id)"
              >
                查看来源消息
              </button>
              · {{ formatDateTime(selectedArtifact.created_at) }}
            </p>
          </div>
          <div class="artifacts-preview__actions">
            <button type="button" class="btn btn--ghost btn--sm" @click="openRename">
              重命名系列
            </button>
            <button type="button" class="btn btn--ghost btn--sm" @click="downloadCurrent">
              下载
            </button>
            <button
              type="button"
              class="btn btn--ghost btn--sm"
              :disabled="exporting"
              title="复制到 Global Library，之后可被任意 Project 或 Task 引用"
              @click="storeToLibrary"
            >
              {{ exporting ? '存入中…' : '存入 Library' }}
            </button>
            <button
              type="button"
              class="btn btn--ghost btn--sm"
              @click="deleteTarget = selectedArtifact"
            >
              删除
            </button>
          </div>
        </header>
        <MarkdownText :text="selectedArtifact.content ?? ''" />
      </article>

      <p v-else class="artifacts-preview-empty">选择一个版本查看内容。</p>
    </div>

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
        <button type="button" class="btn btn--primary" :disabled="deleting" @click="confirmDeleteArtifact">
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
/* TaskArtifacts — Aurora Glass
   series rail (left) + markdown preview (right). Cheap glass only: no
   backdrop-filter in lists. */

.artifacts-panel {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.artifacts-layout {
  display: grid;
  grid-template-columns: 244px minmax(0, 1fr);
  gap: 14px;
  align-items: start;
}

/* --------------------------------- rail ---------------------------------- */

.artifacts-sidebar {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px;
  border: 1px solid var(--glass-border);
  border-radius: var(--radius-lg);
  background: var(--glass-solid);
  box-shadow: var(--glass-depth);
}

.artifacts-series {
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.artifacts-series__head {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 8px 9px;
  border: 1px solid transparent;
  border-radius: 10px;
  background: transparent;
  color: var(--text-secondary);
  font-size: 12.5px;
  font-weight: 500;
  text-align: left;
  cursor: pointer;
  transition:
    background var(--dur-1) var(--ease-soft),
    border-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft),
    box-shadow var(--dur-2) var(--ease-soft);
}

.artifacts-series__head svg {
  flex-shrink: 0;
  color: var(--text-faint);
  transition: color var(--dur-1) var(--ease-soft);
}

.artifacts-series__head:hover {
  border-color: rgba(255, 255, 255, 0.07);
  background: rgba(255, 255, 255, 0.035);
  color: var(--text);
}

.artifacts-series__head:hover svg {
  color: var(--text-muted);
}

.artifacts-series__head--active {
  border-color: rgba(122, 162, 255, 0.3);
  background: linear-gradient(100deg, rgba(79, 124, 255, 0.26), rgba(34, 211, 238, 0.1));
  color: var(--text);
  box-shadow:
    inset 2px 0 0 var(--accent),
    0 8px 24px -18px rgba(79, 124, 255, 0.9);
}

.artifacts-series__head--active svg {
  color: var(--accent-hover);
}

.artifacts-series__title {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* ------------------------------ version rail ----------------------------- */

.artifacts-versions {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin: 1px 0 4px 16px;
  padding: 2px 0 2px 9px;
  border-left: 1px solid rgba(255, 255, 255, 0.065);
  list-style: none;
}

.artifacts-version {
  display: flex;
  align-items: center;
  gap: 7px;
  width: 100%;
  padding: 5px 8px;
  border: 1px solid transparent;
  border-radius: 7px;
  background: transparent;
  color: var(--text-muted);
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 500;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  text-align: left;
  cursor: pointer;
  transition:
    background var(--dur-1) var(--ease-soft),
    border-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft),
    box-shadow var(--dur-2) var(--ease-soft);
}

.artifacts-version:hover {
  border-color: rgba(255, 255, 255, 0.06);
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-secondary);
}

.artifacts-version--active {
  border-color: var(--accent-border);
  background: rgba(122, 162, 255, 0.13);
  color: var(--accent-hover);
  box-shadow:
    inset 2px 0 0 var(--accent),
    0 0 20px -8px rgba(122, 162, 255, 0.9);
}

/* "当前" marker: the current version of the series glows aqua */
.artifacts-version .chip {
  height: 16px;
  margin-left: auto;
  padding: 0 6px;
  border-color: rgba(110, 231, 255, 0.4);
  border-radius: 999px;
  background: rgba(34, 211, 238, 0.12);
  color: var(--aqua);
  font-family: var(--font-mono);
  font-size: 8.5px;
  font-weight: 500;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  box-shadow: 0 0 14px -4px rgba(34, 211, 238, 0.95);
}

/* ------------------------------- preview --------------------------------- */

.artifacts-preview {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 0;
  min-height: 420px;
  padding: 0;
  border: 1px solid rgba(255, 255, 255, 0.075);
  border-radius: var(--radius-lg);
  background: var(--glass-solid);
  box-shadow: var(--glass-depth);
  overflow: hidden;
}

.artifacts-preview::before {
  content: '';
  position: absolute;
  inset: 0 0 auto;
  height: 1px;
  background: linear-gradient(
    90deg,
    transparent,
    rgba(122, 162, 255, 0.55),
    rgba(34, 211, 238, 0.4),
    transparent
  );
  opacity: 0.8;
  pointer-events: none;
}

.artifacts-preview__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  padding: 14px 18px 12px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}

.artifacts-preview__title {
  margin: 0;
  font-size: 15px;
  font-weight: 640;
  letter-spacing: -0.025em;
  line-height: 1.35;
  color: var(--text);
  overflow-wrap: anywhere;
}

.artifacts-preview__meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin: 7px 0 0;
  font-family: var(--font-mono);
  font-size: 9px;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--text-faint);
}

/* source message label as a mono chip */
.artifacts-source-link {
  display: inline-flex;
  align-items: center;
  padding: 1px 8px;
  border: 1px solid rgba(110, 231, 255, 0.3);
  border-radius: 999px;
  background: rgba(34, 211, 238, 0.08);
  color: var(--aqua);
  font-family: var(--font-mono);
  font-size: 9px;
  letter-spacing: 0.08em;
  text-transform: none;
  cursor: pointer;
  transition:
    border-color var(--dur-1) var(--ease-soft),
    box-shadow var(--dur-2) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.artifacts-source-link:hover {
  border-color: rgba(110, 231, 255, 0.6);
  color: var(--aqua);
  box-shadow: 0 0 16px -5px rgba(34, 211, 238, 0.75);
}

.artifacts-preview__actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

/* markdown body inside the preview card: fills the card and carries a faint
   dot canvas so short documents still read as a deliberate workspace */
.artifacts-layout .artifacts-preview :deep(.md-content) {
  flex: 1;
  padding: 18px 20px 24px;
  background-image: radial-gradient(
    circle at 1px 1px,
    rgba(255, 255, 255, 0.045) 1px,
    transparent 0
  );
  background-size: 20px 20px;
  background-position: -1px -1px;
  font-size: 13px;
  line-height: 1.78;
  color: var(--text-secondary);
}

.artifacts-layout .artifacts-preview :deep(.md-content > :first-child) {
  margin-top: 0;
}

.artifacts-layout .artifacts-preview :deep(.md-content h1) {
  font-size: 19px;
  font-weight: 660;
  letter-spacing: -0.025em;
  line-height: 1.3;
}

.artifacts-layout .artifacts-preview :deep(.md-content h2) {
  margin: 20px 0 8px;
  padding-bottom: 6px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
  font-size: 14.5px;
  font-weight: 640;
  letter-spacing: -0.015em;
}

.artifacts-layout .artifacts-preview :deep(.md-content h3) {
  font-size: 13.5px;
  font-weight: 620;
}

.artifacts-layout .artifacts-preview :deep(.md-content blockquote) {
  margin: 0 0 14px;
  padding: 9px 14px;
  border-left: 2px solid rgba(110, 231, 255, 0.45);
  border-radius: 0 8px 8px 0;
  background: rgba(34, 211, 238, 0.05);
  color: var(--text-muted);
}

.artifacts-layout .artifacts-preview :deep(.md-content code) {
  padding: 1px 5px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 5px;
  background: rgba(0, 0, 0, 0.35);
  color: var(--aqua);
  font-size: 11.5px;
}

.artifacts-layout .artifacts-preview :deep(.md-content pre.md-code) {
  margin: 0 0 14px;
  padding: 12px 14px;
  overflow-x: auto;
  border: 1px solid rgba(255, 255, 255, 0.06);
  border-radius: 10px;
  background: rgba(0, 0, 0, 0.32);
  line-height: 1.65;
}

.artifacts-layout .artifacts-preview :deep(.md-content pre.md-code code) {
  padding: 0;
  border: 0;
  background: none;
  color: var(--text-secondary);
}

.artifacts-preview-empty {
  margin: 0;
  padding: 30px 20px;
  border: 1px dashed rgba(255, 255, 255, 0.09);
  border-radius: var(--radius-lg);
  background: rgba(255, 255, 255, 0.015);
  font-family: var(--font-mono);
  font-size: 10px;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--text-faint);
}

/* ------------------------------- modals ---------------------------------- */

.artifacts-delete-copy {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.72;
  color: var(--text-secondary);
  overflow-wrap: anywhere;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.field__label {
  font-family: var(--font-mono);
  font-size: 9px;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: var(--text-faint);
}

/* ------------------------------- focus ----------------------------------- */

.artifacts-series__head:focus-visible,
.artifacts-version:focus-visible,
.artifacts-source-link:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 1px;
}

@media (max-width: 900px) {
  .artifacts-layout {
    grid-template-columns: minmax(0, 1fr);
  }

  .artifacts-preview__head {
    flex-direction: column;
    align-items: stretch;
  }

  .artifacts-preview__actions {
    justify-content: flex-start;
  }
}

@media (prefers-reduced-motion: reduce) {
  .artifacts-series__head,
  .artifacts-version,
  .artifacts-source-link {
    transition: none;
  }
}
</style>
