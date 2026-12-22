<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import AppIcon from '@/components/AppIcon.vue'
import LoadingState from '@/components/LoadingState.vue'
import MarkdownText from '@/components/MarkdownText.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiEmpty from '@/components/ui/UiEmpty.vue'
import UiTable, { type UiTableColumn } from '@/components/ui/UiTable.vue'
import {
  artifactDownloadUrl,
  artifactExportUrl,
  exportArtifactToLibrary,
  getArtifact,
  listAllArtifacts,
} from '@/api/endpoints'
import FilePreviewModal from '@/components/FilePreviewModal.vue'
import type { Artifact, ArtifactIndexItem, CitationSelection } from '@/api/types'
import { useAppStore } from '@/stores/app'
import { errorMessage } from '@/utils/errors'
import { formatDateTime, formatRelative } from '@/utils/format'
import { stripDuplicateHeading } from '@/utils/markdown'
import { sortRows, type SortDirection } from '@/utils/ui'

const router = useRouter()
const app = useAppStore()

const items = ref<ArtifactIndexItem[]>([])
const loading = ref(true)
const error = ref<string | null>(null)
const search = ref('')
const sourceFilter = ref<'all' | 'chat' | 'manual'>('all')
const activeCitation = ref<CitationSelection | null>(null)
const sortKey = ref<string>('created_at')
const sortDir = ref<SortDirection>('desc')

const selectedMeta = ref<ArtifactIndexItem | null>(null)
const selectedDetail = ref<Artifact | null>(null)
const detailLoading = ref(false)
const exporting = ref(false)

const columns = computed<UiTableColumn[]>(() => {
  if (selectedMeta.value) {
    return [
      { key: 'title', label: '成果标题', sortable: true },
      { key: 'task_title', label: '所属任务', width: '160px', sortable: true },
      { key: 'version', label: '版本', width: '68px', align: 'right', sortable: true, mono: true },
      { key: 'created_at', label: '生成时间', width: '96px', align: 'right', sortable: true, mono: true },
    ]
  }
  return [
    { key: 'title', label: '成果标题', sortable: true },
    { key: 'project_name', label: '项目', width: '160px', sortable: true },
    { key: 'task_title', label: '所属任务', width: '190px', sortable: true },
    { key: 'version', label: '版本', width: '72px', align: 'right', sortable: true, mono: true },
    { key: 'source_type', label: '来源', width: '88px' },
    { key: 'created_at', label: '生成时间', width: '112px', align: 'right', sortable: true, mono: true },
  ]
})

const drawerBodyContent = computed(() => {
  if (!selectedDetail.value?.content) return ''
  return stripDuplicateHeading(selectedDetail.value.content, selectedMeta.value?.title ?? selectedDetail.value.title)
})

function sourceLabel(kind: string): string {
  if (kind === 'chat') return '对话'
  return '手动'
}

function printArtifact(): void {
  window.print()
}

const visibleItems = computed(() => {
  const q = search.value.trim().toLowerCase()
  const filtered = items.value.filter((item) => {
    if (sourceFilter.value !== 'all' && item.source_type !== sourceFilter.value) return false
    if (!q) return true
    return (
      item.title.toLowerCase().includes(q) ||
      item.series_title.toLowerCase().includes(q) ||
      item.task_title.toLowerCase().includes(q) ||
      (item.project_name ?? '').toLowerCase().includes(q)
    )
  })
  return sortRows(filtered, sortKey.value, sortDir.value)
})

function onSort(payload: { key: string; dir: SortDirection }): void {
  sortKey.value = payload.key
  sortDir.value = payload.dir
}

async function load(): Promise<void> {
  loading.value = true
  error.value = null
  try {
    items.value = await listAllArtifacts({ limit: 300 })
  } catch (err) {
    error.value = errorMessage(err)
    items.value = []
  } finally {
    loading.value = false
  }
}

async function openPreview(item: ArtifactIndexItem): Promise<void> {
  selectedMeta.value = item
  selectedDetail.value = null
  detailLoading.value = true
  try {
    selectedDetail.value = await getArtifact(item.id)
  } catch (err) {
    app.notifyError(err)
  } finally {
    detailLoading.value = false
  }
}

async function exportSelected(): Promise<void> {
  if (!selectedDetail.value || exporting.value) return
  exporting.value = true
  try {
    const file = await exportArtifactToLibrary(selectedDetail.value.id)
    app.notify('success', `已导出到资料库：「${file.filename}」`)
  } catch (err) {
    app.notifyError(err)
  } finally {
    exporting.value = false
  }
}

onMounted(() => void load())
</script>

<template>
  <section class="artifacts-page">
    <header class="index-head">
      <div>
        <h1 class="index-head__title font-display">成果馆</h1>
        <p class="index-head__desc">全工作空间沉淀下来的独立版本化成果，可专注阅读、下载或导出回资料库复用。</p>
      </div>
      <div class="index-head__actions">
        <UiButton variant="ghost" size="sm" icon-only title="刷新" @click="load">
          <AppIcon name="refresh" :size="15" />
        </UiButton>
      </div>
    </header>

    <div class="index-bar">
      <div class="index-search">
        <AppIcon name="search" :size="14" class="index-search__icon" />
        <input
          v-model="search"
          type="search"
          class="index-search__input"
          placeholder="搜索成果标题、系列、任务或项目…"
          aria-label="搜索成果"
        />
      </div>

      <div class="index-seg" role="group" aria-label="按来源筛选">
        <button
          v-for="opt in [
            { id: 'all', label: '全部' },
            { id: 'chat', label: '对话' },
            { id: 'manual', label: '手动' },
          ]"
          :key="opt.id"
          type="button"
          class="index-seg__btn"
          :class="{ 'index-seg__btn--active': sourceFilter === opt.id }"
          @click="sourceFilter = opt.id as typeof sourceFilter"
        >
          {{ opt.label }}
        </button>
      </div>

      <span class="index-bar__count num">{{ visibleItems.length }} / {{ items.length }}</span>
    </div>

    <LoadingState v-if="loading" label="正在加载成果索引…" />

    <div v-else-if="error" class="panel panel--error">
      <AppIcon name="alert" :size="16" />
      <div>
        <p class="panel--error__title">成果加载失败</p>
        <p class="panel--error__desc">{{ error }}</p>
      </div>
      <UiButton variant="ghost" size="sm" @click="load">重试</UiButton>
    </div>

    <UiEmpty
      v-else-if="items.length === 0"
      icon="layers"
      title="还没有沉淀任何成果"
      description="在任务工作台中让 AI 生成并保存报告、总结或方案，成果会独立于对话持久保存在这里。"
    >
      <template #actions>
        <RouterLink to="/tasks" class="btn btn--primary btn--sm">前往任务</RouterLink>
      </template>
    </UiEmpty>

    <div v-else class="artifacts-layout" :class="{ 'artifacts-layout--preview': Boolean(selectedMeta) }">
      <div class="artifacts-table">
        <UiTable
          :columns="columns"
          :rows="visibleItems"
          :sort-key="sortKey"
          :sort-dir="sortDir"
          :selected-key="selectedMeta?.id ?? null"
          clickable
          empty-text="没有匹配的成果"
          @sort="onSort"
          @row-click="openPreview"
        >
          <template #cell-title="{ row }">
            <div class="cell-primary">
              <span class="cell-primary__title">{{ row.title }}</span>
              <span v-if="row.series_title !== row.title" class="cell-primary__sub">
                {{ row.series_title }}
              </span>
            </div>
          </template>

          <template #cell-project_name="{ row }">
            <span class="cell-muted" :title="row.project_name ?? '全局'">{{ row.project_name ?? '全局' }}</span>
          </template>

          <template #cell-task_title="{ row }">
            <span class="cell-muted" :title="row.task_title">{{ row.task_title }}</span>
          </template>

          <template #cell-version="{ row }">
            <UiBadge tone="success" mono>v{{ row.version }}</UiBadge>
          </template>

          <template #cell-source_type="{ row }">
            <UiBadge>{{ sourceLabel(row.source_type) }}</UiBadge>
          </template>

          <template #cell-created_at="{ row }">
            <span class="cell-muted">{{ formatRelative(row.created_at) }}</span>
          </template>
        </UiTable>
      </div>

      <Transition name="drawer">
        <aside v-if="selectedMeta" class="artifact-drawer" aria-label="成果预览">
          <header class="drawer-head">
            <div class="drawer-head__main">
              <div class="drawer-head__row">
                <UiBadge tone="success" mono>v{{ selectedMeta.version }}</UiBadge>
                <span class="drawer-head__time num">{{ formatDateTime(selectedMeta.created_at) }}</span>
              </div>
              <h2 class="drawer-head__title">{{ selectedMeta.title }}</h2>
              <p class="drawer-head__meta">
                {{ selectedMeta.project_name ?? '全局任务' }} · {{ selectedMeta.task_title }}
              </p>
            </div>
            <UiButton variant="ghost" size="sm" icon-only title="关闭预览" @click="selectedMeta = null">
              <AppIcon name="close" :size="14" />
            </UiButton>
          </header>

          <div class="drawer-actions no-print">
            <a
              :href="artifactDownloadUrl(selectedMeta.id)"
              class="btn btn--secondary btn--sm"
              download
            >
              <AppIcon name="download" :size="13" />
              下载 Markdown
            </a>
            <a
              :href="artifactExportUrl(selectedMeta.id, 'docx')"
              class="btn btn--secondary btn--sm"
              download
            >
              <AppIcon name="file" :size="13" />
              导出 DOCX
            </a>
            <UiButton variant="secondary" size="sm" @click="printArtifact">
              打印 / PDF
            </UiButton>
            <UiButton
              variant="secondary"
              size="sm"
              :loading="exporting"
              :disabled="!selectedDetail?.content"
              @click="exportSelected"
            >
              <AppIcon v-if="!exporting" name="library" :size="13" />
              导出到资料库
            </UiButton>
            <UiButton
              variant="ghost"
              size="sm"
              @click="
                router.push({
                  name: 'task',
                  params: { id: selectedMeta.task_id },
                  query: { tab: 'artifacts' },
                })
              "
            >
              打开所属任务
              <AppIcon name="external" :size="12" />
            </UiButton>
          </div>

          <div class="drawer-body print-surface">
            <LoadingState v-if="detailLoading" compact label="正在加载正文…" />
            <MarkdownText
              v-else-if="drawerBodyContent"
              :text="drawerBodyContent"
              :citations="selectedDetail?.citations ?? undefined"
              @open-citation="activeCitation = $event"
            />
            <p v-else class="drawer-empty">该成果没有 Markdown 正文。</p>
            <div v-if="selectedDetail?.citations?.length" class="message-citations">
              <span class="message-citations__label">参考来源</span>
              <button
                v-for="(cite, idx) in selectedDetail.citations"
                :key="`${cite.file_id}-${cite.page_no}-${idx}`"
                type="button"
                class="chip chip--citation"
                @click="activeCitation = { citation: cite }"
              >
                {{ cite.source_id ? `[${cite.source_id}] ` : '' }}{{ cite.filename }} p.{{ cite.page_no }}
              </button>
            </div>
          </div>
        </aside>
      </Transition>
    </div>
    <FilePreviewModal
      v-if="activeCitation"
      :file-id="activeCitation.citation.file_id"
      :page="activeCitation.citation.page_no"
      :chunk-id="activeCitation.citation.chunk_id ?? null"
      :quote="activeCitation.quote ?? null"
      @close="activeCitation = null"
    />
  </section>
</template>

<style scoped>
.artifacts-page {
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

.index-head__actions {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.index-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-3);
}

.index-search {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1 1 260px;
  max-width: 360px;
  height: 36px;
  padding: 0 12px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-sm);
  background: var(--bg-paper);
  box-shadow: var(--shadow-xs);
}

.index-search:focus-within {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px var(--accent-soft);
}

.index-search__icon {
  color: var(--text-muted);
  flex-shrink: 0;
}

.index-search__input {
  flex: 1;
  min-width: 0;
  border: 0;
  background: transparent;
  color: var(--text);
  font-size: var(--text-sm);
  outline: none;
}

.index-search__input::placeholder {
  color: var(--text-faint);
}

.index-seg {
  display: inline-flex;
  padding: 2px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--bg-sunken);
}

.index-seg__btn {
  padding: 5px 11px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--text-muted);
  font-size: var(--text-xs);
  font-weight: 500;
  cursor: pointer;
}

.index-seg__btn--active {
  background: var(--bg-paper);
  color: var(--text);
  font-weight: 600;
  box-shadow: var(--shadow-xs);
}

.index-bar__count {
  margin-left: auto;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.artifacts-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-6);
  align-items: start;
}

.artifacts-layout--preview {
  grid-template-columns: minmax(0, 1fr) 480px;
}

.artifacts-table {
  min-width: 0;
}

.cell-primary {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.cell-primary__title {
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cell-primary__sub {
  font-size: var(--text-xs);
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cell-muted {
  display: block;
  max-width: 190px;
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.artifact-drawer {
  position: sticky;
  top: calc(var(--topbar-height) + var(--space-4));
  max-height: calc(100vh - var(--topbar-height) - 48px);
  display: flex;
  flex-direction: column;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-lg);
  background: var(--bg-paper);
  box-shadow: var(--shadow-md), var(--surface-edge);
  overflow: hidden;
}

.drawer-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  padding: 14px 14px 10px;
  border-bottom: 1px solid var(--rule);
}

.drawer-head__main {
  min-width: 0;
}

.drawer-head__row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}

.drawer-head__time {
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.drawer-head__title {
  margin: 0;
  font-size: var(--text-md);
  line-height: 1.35;
}

.drawer-head__meta {
  margin: 4px 0 0;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.drawer-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 10px 14px;
  border-bottom: 1px solid var(--rule);
  background: var(--bg-subtle);
}

.drawer-body {
  flex: 1;
  min-height: 180px;
  overflow-y: auto;
  padding: 14px 16px;
}

.drawer-empty {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--text-muted);
}
</style>
