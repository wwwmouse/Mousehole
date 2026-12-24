<script setup lang="ts">
import AppIcon from '@/components/AppIcon.vue'
import ChatPanel from '@/components/ChatPanel.vue'
import EntityMenu from '@/components/EntityMenu.vue'
import FilePickerModal from '@/components/FilePickerModal.vue'
import FilePreviewModal from '@/components/FilePreviewModal.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import TaskInspectorPane from '@/components/task/TaskInspectorPane.vue'
import TaskSourcesPane from '@/components/task/TaskSourcesPane.vue'
import UrlImportModal from '@/components/UrlImportModal.vue'
import UiEmpty from '@/components/ui/UiEmpty.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import UiSplitPane from '@/components/ui/UiSplitPane.vue'
import UiTooltip from '@/components/ui/UiTooltip.vue'
import { useTaskWorkspace } from '@/composables/useTaskWorkspace'

const {
  app,
  task,
  project,
  loading,
  loadError,
  notFound,
  sourcesOpen,
  inspectorOpen,
  inspectorWidth,
  inspectorTab,
  artifactsRefreshKey,
  highlightMessageId,
  statusDraft,
  statusUpdating,
  statusOptions,
  pickerOpen,
  urlImportOpen,
  previewFile,
  activeCitation,
  fileActionBusy,
  addingFiles,
  models,
  navGlobalTasks,
  navProjectGroups,
  modelSaving,
  selectedModel,
  temperatureDraft,
  maxTokensDraft,
  paramsSaving,
  allProjects,
  bindingProjectId,
  binding,
  projectFiles,
  extraFiles,
  excludedFiles,
  totalAvailable,
  pickerExcludedIds,
  fileFilter,
  visibleFileRows,
  fileContextError,
  modelLabel,
  load,
  loadFileContext,
  changeStatus,
  handleFileAction,
  addExtraFiles,
  renameTask,
  toggleTaskArchive,
  removeTask,
  bindProject,
  changeModel,
  saveModelParams,
  onUsageUpdated,
  openCitation,
  onUrlImported,
  openArtifactsInspector,
  onArtifactsCreated,
  openSourceMessage,
} = useTaskWorkspace()
</script>

<template>
  <div class="bench">
    <div v-if="loading" class="bench-state">
      <div class="bench-skeleton">
        <UiSkeleton variant="line" :rows="5" />
      </div>
    </div>

    <div v-else-if="notFound" class="bench-state">
      <UiEmpty icon="flag" title="任务不存在" description="该任务可能已被删除，或链接无效。">
        <template #actions>
          <RouterLink to="/" class="btn btn--secondary btn--sm">返回今日</RouterLink>
        </template>
      </UiEmpty>
    </div>

    <div v-else-if="loadError" class="bench-state">
      <div class="panel panel--error">
        <AppIcon name="alert" :size="16" />
        <div>
          <p class="panel--error__title">任务加载失败</p>
          <p class="panel--error__desc">{{ loadError }}</p>
        </div>
        <button type="button" class="btn btn--ghost btn--sm" @click="load">重试</button>
      </div>
    </div>

    <template v-else-if="task">
      <header class="bench-bar">
        <div class="bench-bar__left">
          <RouterLink
            :to="project ? `/projects/${project.id}` : '/tasks'"
            class="bench-back"
            :title="project ? `返回项目：${project.name}` : '返回全部任务'"
          >
            <AppIcon name="arrow-left" :size="14" />
            <span>{{ project ? project.name : '全局任务' }}</span>
          </RouterLink>
          <span class="bench-bar__sep" aria-hidden="true">/</span>
          <h1 class="bench-bar__title" :title="task.title">{{ task.title }}</h1>
          <StatusBadge :status="task.status" kind="task" />
          <span class="bench-bar__model num">{{ modelLabel }}</span>
        </div>

        <div class="bench-bar__right">
          <UiTooltip :content="sourcesOpen ? '收起资料栏' : '展开资料栏'">
            <button
              type="button"
              class="bench-toggle"
              :class="{ 'bench-toggle--active': sourcesOpen }"
              :aria-label="sourcesOpen ? '收起资料栏' : '展开资料栏'"
              @click="sourcesOpen = !sourcesOpen"
            >
              <AppIcon name="panel" :size="14" />
              <span>资料</span>
              <span class="num">{{ totalAvailable }}</span>
            </button>
          </UiTooltip>

          <UiTooltip :content="inspectorOpen ? '收起检查器' : '展开检查器'">
            <button
              type="button"
              class="bench-toggle"
              :class="{ 'bench-toggle--active': inspectorOpen }"
              :aria-label="inspectorOpen ? '收起检查器' : '展开检查器'"
              @click="inspectorOpen = !inspectorOpen"
            >
              <AppIcon name="panel-right" :size="14" />
              <span>检查器</span>
            </button>
          </UiTooltip>

          <UiSelect
            v-model="statusDraft"
            :options="statusOptions"
            compact
            :disabled="statusUpdating"
            aria-label="修改任务状态"
            @change="changeStatus"
          />

          <UiTooltip content="打开命令面板 (Ctrl+K)">
            <button
              type="button"
              class="bench-theme"
              aria-label="打开命令面板"
              @click="app.openCommandPalette()"
            >
              <AppIcon name="search" :size="14" />
            </button>
          </UiTooltip>

          <UiTooltip :content="app.theme === 'light' ? '切换到暗色主题' : '切换到浅色主题'">
            <button
              type="button"
              class="bench-theme"
              :aria-label="app.theme === 'light' ? '切换到暗色主题' : '切换到浅色主题'"
              @click="app.toggleTheme()"
            >
              <AppIcon :name="app.theme === 'light' ? 'moon' : 'sun'" :size="14" />
            </button>
          </UiTooltip>

          <EntityMenu
            :name="task.title"
            kind="task"
            :archived="task.status === 'archived'"
            @rename="renameTask"
            @toggle-archive="toggleTaskArchive"
            @remove="removeTask"
          />
        </div>
      </header>

      <div class="bench-body">
        <TaskSourcesPane
          v-if="sourcesOpen"
          :task="task"
          :project="project"
          :total-available="totalAvailable"
          :project-count="projectFiles.length"
          :extra-count="extraFiles.length"
          :excluded-count="excludedFiles.length"
          :file-filter="fileFilter"
          :visible-file-rows="visibleFileRows"
          :file-context-error="fileContextError"
          :file-action-busy="fileActionBusy"
          :adding-files="addingFiles"
          :nav-global-tasks="navGlobalTasks"
          :nav-project-groups="navProjectGroups"
          @update:file-filter="fileFilter = $event"
          @open-picker="pickerOpen = true"
          @open-url-import="urlImportOpen = true"
          @retry-files="loadFileContext"
          @preview-file="previewFile = $event"
          @file-action="handleFileAction"
        />

        <div class="bench-split">
          <UiSplitPane
            v-model="inspectorWidth"
            side="right"
            :min="300"
            :max="560"
            :collapsed="!inspectorOpen"
          >
            <template #primary>
              <div class="bench-chat">
                <ChatPanel
                  :task-id="task.id"
                  :has-model="models.length > 0"
                  :task="task"
                  :models="models"
                  :highlight-message-id="highlightMessageId"
                  @usage-updated="onUsageUpdated"
                  @task-updated="task = $event"
                  @open-artifacts="openArtifactsInspector"
                  @artifacts-created="onArtifactsCreated"
                  @open-citation="openCitation"
                />
              </div>
            </template>

            <template #secondary>
              <TaskInspectorPane
                v-model:active-tab="inspectorTab"
                v-model:binding-project-id="bindingProjectId"
                v-model:selected-model="selectedModel"
                v-model:temperature-draft="temperatureDraft"
                v-model:max-tokens-draft="maxTokensDraft"
                :task="task"
                :project="project"
                :all-projects="allProjects"
                :binding="binding"
                :models="models"
                :model-saving="modelSaving"
                :params-saving="paramsSaving"
                :artifacts-refresh-key="artifactsRefreshKey"
                @bind-project="bindProject"
                @change-model="changeModel"
                @save-params="saveModelParams"
                @open-source-message="openSourceMessage"
                @open-citation="openCitation"
              />
            </template>
          </UiSplitPane>
        </div>
      </div>

      <FilePreviewModal
        :file-id="previewFile?.id ?? null"
        @close="previewFile = null"
      />

      <FilePreviewModal
        :file-id="activeCitation?.citation.file_id ?? null"
        :page="activeCitation?.citation.page_no"
        :chunk-id="activeCitation?.citation.chunk_id ?? null"
        :heading-path="activeCitation?.citation.heading_path ?? null"
        :source-id="activeCitation?.citation.source_id ?? null"
        :quote="activeCitation?.quote ?? null"
        @close="activeCitation = null"
      />

      <FilePickerModal
        :open="pickerOpen"
        :exclude-ids="pickerExcludedIds"
        title="添加额外引用文件"
        description="从资料库选择文件加入当前任务的可用上下文。"
        confirm-label="添加引用"
        @close="pickerOpen = false"
        @selected="addExtraFiles"
      />

      <UrlImportModal
        :open="urlImportOpen"
        :task-id="task.id"
        @close="urlImportOpen = false"
        @imported="onUrlImported"
      />
    </template>
  </div>
</template>

<style scoped>
.bench {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  overflow: hidden;
}

.bench-state {
  flex: 1;
  display: grid;
  place-items: center;
  padding: var(--space-8);
}

.bench-skeleton {
  width: min(560px, 90%);
}

.bench-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  height: var(--topbar-height);
  padding: 0 var(--space-4);
  flex-shrink: 0;
  border-bottom: 1px solid var(--rule);
  background: var(--bg-paper);
}

.bench-bar__left,
.bench-bar__right {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
}

.bench-back {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 8px;
  margin-left: -4px;
  border-radius: var(--radius-xs);
  color: var(--text-muted);
  font-size: var(--text-sm);
  white-space: nowrap;
  transition:
    background-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.bench-back:hover {
  background: var(--bg-hover);
  color: var(--text);
}

.bench-bar__sep {
  color: var(--text-faint);
}

.bench-bar__title {
  margin: 0;
  font-size: var(--text-md);
  font-weight: 600;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.bench-bar__model {
  padding: 3px 9px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-pill);
  background: var(--bg-subtle);
  font-size: var(--text-xs);
  color: var(--text-muted);
  white-space: nowrap;
}

.bench-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 31px;
  padding: 0 10px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--text-muted);
  font-size: var(--text-xs);
  font-weight: 500;
  cursor: pointer;
  transition:
    border-color var(--dur-1) var(--ease-soft),
    background-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.bench-toggle:hover {
  border-color: var(--rule-strong);
  background: var(--bg-hover);
  color: var(--text);
}

.bench-toggle--active {
  border-color: var(--accent-border);
  background: var(--accent-soft);
  color: var(--accent);
}

.bench-theme {
  display: grid;
  place-items: center;
  width: 31px;
  height: 31px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--text-muted);
  cursor: pointer;
  transition:
    border-color var(--dur-1) var(--ease-soft),
    background-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft);
}

.bench-theme:hover {
  border-color: var(--rule-strong);
  background: var(--bg-hover);
  color: var(--accent);
}

.bench-body {
  flex: 1;
  min-height: 0;
  display: flex;
  overflow: hidden;
}

.bench-split {
  flex: 1;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
  display: flex;
}

.bench-chat {
  flex: 1;
  min-height: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  background: var(--bg);
}
</style>
