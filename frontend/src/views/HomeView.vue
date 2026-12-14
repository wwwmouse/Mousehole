<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import AppIcon from '@/components/AppIcon.vue'
import LoadingState from '@/components/LoadingState.vue'
import NewProjectModal from '@/components/NewProjectModal.vue'
import StatsBarChart from '@/components/StatsBarChart.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import {
  createTask,
  getStatsOverview,
  listFiles,
  listProjects,
  listTasks,
} from '@/api/endpoints'
import type { FileItem, Project, StatsOverview, Task } from '@/api/types'
import { useAppStore } from '@/stores/app'
import { indexStatusLabel, useKnowledgeStore } from '@/stores/knowledge'
import { errorMessage } from '@/utils/errors'
import { formatDate, formatRelative, greeting } from '@/utils/format'

const router = useRouter()
const app = useAppStore()
const knowledge = useKnowledgeStore()

const now = new Date()
const greetingText = greeting(now)
const dateText = formatDate(now)

const projects = ref<Project[]>([])
const tasks = ref<Task[]>([])
const files = ref<FileItem[]>([])
const stats = ref<StatsOverview | null>(null)
const loading = ref(true)
const loadError = ref<string | null>(null)
const creating = ref(false)
const quickTaskTitle = ref('')
const newProjectOpen = ref(false)
const activeStatKey = ref<'conversations' | 'tokens'>('conversations')

const projectNames = computed(() => {
  const map = new Map<string, string>()
  for (const project of projects.value) map.set(project.id, project.name)
  return map
})

const activeTasksList = computed(() =>
  tasks.value
    .filter((t) => t.status !== 'archived')
    .sort((a, b) => (b.last_message_at || b.updated_at).localeCompare(a.last_message_at || a.updated_at)),
)

const continueTasks = computed(() => activeTasksList.value.slice(0, 3))
const activeProjects = computed(() =>
  projects.value.filter((p) => p.status !== 'archived').slice(0, 6),
)
const recentArtifacts = computed(() => (stats.value?.recent_artifacts ?? []).slice(0, 5))

const daily = computed(() => stats.value?.daily ?? [])
const dailyLabels = computed(() => daily.value.map((item) => item.date.slice(5)))

function formatNumber(value: number | undefined): string {
  return (value ?? 0).toLocaleString('zh-CN')
}

const activeStat = computed(() => {
  if (activeStatKey.value === 'tokens') {
    return {
      label: '近 7 天 Token',
      value: stats.value ? formatNumber(stats.value.tokens.total_tokens) : '—',
      series: daily.value.map((item) => item.total_tokens),
      format: (v: number) => `${formatNumber(v)} tokens`,
    }
  }
  return {
    label: '近 7 天对话轮数',
    value: stats.value ? formatNumber(stats.value.conversation_turns) : '—',
    series: daily.value.map((item) => item.conversation_turns),
    format: (v: number) => `${v} 轮`,
  }
})

function projectName(projectId: string | null): string {
  if (!projectId) return '全局任务'
  return projectNames.value.get(projectId) ?? '关联项目'
}

function trackSpotlight(event: PointerEvent): void {
  const el = event.currentTarget as HTMLElement | null
  if (!el) return
  const rect = el.getBoundingClientRect()
  el.style.setProperty('--mx', `${event.clientX - rect.left}px`)
  el.style.setProperty('--my', `${event.clientY - rect.top}px`)
}

async function load(): Promise<void> {
  loading.value = true
  loadError.value = null
  const [projectResult, taskResult, statsResult, filesResult] = await Promise.allSettled([
    listProjects({ limit: 200 }),
    listTasks({ limit: 200 }),
    getStatsOverview(7),
    listFiles({ limit: 200 }),
  ])
  projects.value = projectResult.status === 'fulfilled' ? projectResult.value : []
  tasks.value = taskResult.status === 'fulfilled' ? taskResult.value : []
  stats.value = statsResult.status === 'fulfilled' ? statsResult.value : null
  files.value = filesResult.status === 'fulfilled' ? filesResult.value : []

  if (projectResult.status === 'rejected' && taskResult.status === 'rejected') {
    loadError.value = errorMessage(projectResult.reason)
  }
  loading.value = false
}

async function createNewTask(customTitle?: string): Promise<void> {
  if (creating.value) return
  creating.value = true
  try {
    const title = customTitle?.trim() || '未命名任务'
    const task = await createTask({ title })
    quickTaskTitle.value = ''
    app.notify('success', '任务已创建')
    void router.push({ name: 'task', params: { id: task.id } })
  } catch (error) {
    app.notifyError(error)
  } finally {
    creating.value = false
  }
}

function onQuickSubmit(): void {
  void createNewTask(quickTaskTitle.value)
}

function onProjectCreated(project: Project): void {
  newProjectOpen.value = false
  void router.push(`/projects/${project.id}`)
}

onMounted(() => {
  void load()
})
</script>

<template>
  <section class="today">
    <!-- Open Editorial Welcome Stage: zero enclosing boxes, pure 2-voice typography -->
    <header class="welcome-stage">
      <div class="welcome-stage__top">
        <p class="welcome-date">
          <span class="welcome-date__dot" aria-hidden="true" />
          <span>{{ dateText }}</span>
        </p>

        <div class="welcome-actions">
          <UiButton variant="ghost" size="sm" @click="newProjectOpen = true">
            <AppIcon name="folder" :size="14" />
            新建项目
          </UiButton>
          <UiButton variant="primary" size="sm" :loading="creating" @click="createNewTask()">
            <AppIcon v-if="!creating" name="plus" :size="14" />
            新建任务
          </UiButton>
        </div>
      </div>

      <h1 class="welcome-greeting font-display">{{ greetingText }}</h1>

      <form class="quick-launch" @submit.prevent="onQuickSubmit">
        <AppIcon name="wand" :size="16" class="quick-launch__icon" />
        <input
          v-model="quickTaskTitle"
          type="text"
          class="quick-launch__input"
          placeholder="写下一个研究主题或任务标题，按 Enter 立即进入工作台…"
          aria-label="快速新建任务"
          :disabled="creating"
        />
        <button type="submit" class="quick-launch__go" :disabled="creating">
          <span>开始</span>
          <AppIcon name="arrow-up-right" :size="14" />
        </button>
      </form>

      <!-- Open typographic telemetry strip (hairline separated, zero card boxes) -->
      <div class="hero__metrics telemetry-strip">
        <RouterLink to="/tasks" class="hero__metric telemetry-item">
          <span class="telemetry-item__dot telemetry-item__dot--accent" aria-hidden="true" />
          <strong class="telemetry-item__val">{{ activeTasksList.length }}</strong>
          <span class="telemetry-item__label">进行中任务</span>
          <AppIcon name="arrow-up-right" :size="13" class="telemetry-item__arrow" />
        </RouterLink>

        <RouterLink to="/projects" class="hero__metric telemetry-item">
          <span class="telemetry-item__dot telemetry-item__dot--violet" aria-hidden="true" />
          <strong class="telemetry-item__val">{{ activeProjects.length }}</strong>
          <span class="telemetry-item__label">活跃项目</span>
          <AppIcon name="arrow-up-right" :size="13" class="telemetry-item__arrow" />
        </RouterLink>

        <RouterLink to="/library" class="hero__metric telemetry-item">
          <span class="telemetry-item__dot telemetry-item__dot--teal" aria-hidden="true" />
          <strong class="telemetry-item__val">{{ files.length }}</strong>
          <span class="telemetry-item__label">资料文档</span>
          <AppIcon name="arrow-up-right" :size="13" class="telemetry-item__arrow" />
        </RouterLink>

        <div class="hero__metric telemetry-item telemetry-item--static">
          <span class="telemetry-item__dot telemetry-item__dot--emerald" aria-hidden="true" />
          <strong class="telemetry-item__val">
            {{ stats ? formatNumber(stats.conversation_turns) : '0' }}
          </strong>
          <span class="telemetry-item__label">近 7 天对话轮数</span>
        </div>
      </div>
    </header>

    <LoadingState v-if="loading" label="正在准备工作台…" />

    <div v-else-if="loadError" class="panel panel--error">
      <AppIcon name="alert" :size="16" />
      <div>
        <p class="panel--error__title">数据加载失败</p>
        <p class="panel--error__desc">{{ loadError }}</p>
      </div>
      <UiButton variant="ghost" size="sm" @click="load">重试</UiButton>
    </div>

    <template v-else>
      <!-- Live Background Indexing Strip (only shown when local compute is active) -->
      <section v-if="knowledge.hasActive" class="live-strip">
        <span class="live-strip__dot" aria-hidden="true" />
        <span class="live-strip__label">后台正在索引 {{ knowledge.activeCount }} 份资料</span>
        <div class="live-strip__jobs">
          <span v-for="job in knowledge.jobs" :key="job.id" class="live-strip__job num">
            {{ job.file_id.slice(0, 8) }} · {{ indexStatusLabel(job) }}
          </span>
        </div>
      </section>

      <!-- Focal Point: Continue Working (the intentional hero cards on the page) -->
      <section class="desk-section">
        <header class="sec-head">
          <h2 class="sec-head__title">继续上次工作</h2>
          <RouterLink to="/tasks" class="sec-head__link">
            <span>查看全部任务</span>
            <AppIcon name="chevron-right" :size="14" />
          </RouterLink>
        </header>

        <div v-if="continueTasks.length === 0" class="quiet-empty">
          <p class="quiet-empty__text">还没有进行中的任务，在上方输入主题或点击新建即可开始。</p>
          <UiButton variant="secondary" size="sm" @click="createNewTask()">新建任务</UiButton>
        </div>

        <div v-else v-stagger class="continue-grid">
          <RouterLink
            v-for="task in continueTasks"
            :key="task.id"
            :to="`/tasks/${task.id}`"
            class="continue-card spotlight-surface"
            @pointermove="trackSpotlight"
          >
            <div class="continue-card__top">
              <span class="continue-card__project">
                <AppIcon name="folder" :size="13" />
                {{ projectName(task.project_id) }}
              </span>
              <StatusBadge :status="task.status" kind="task" />
            </div>

            <h3 class="continue-card__title">{{ task.title }}</h3>

            <div class="continue-card__foot">
              <span class="continue-card__model">{{ task.model_name || '默认模型' }}</span>
              <span class="continue-card__time">
                {{ formatRelative(task.last_message_at || task.updated_at) }}
              </span>
              <AppIcon name="arrow-up-right" :size="14" class="continue-card__go" />
            </div>
          </RouterLink>
        </div>
      </section>

      <!-- Open Two-Column Studio Ledger: zero white boxes, crisp hairline rhythm -->
      <div class="studio-ledger">
        <div class="studio-ledger__left">
          <!-- Recent Artifacts -->
          <section class="desk-section">
            <header class="sec-head">
              <div class="sec-head__left">
                <h2 class="sec-head__title">最近成果</h2>
                <span v-if="recentArtifacts.length" class="sec-head__count">
                  {{ recentArtifacts.length }}
                </span>
              </div>
              <RouterLink to="/artifacts" class="sec-head__link">
                <span>全部成果</span>
                <AppIcon name="chevron-right" :size="14" />
              </RouterLink>
            </header>

            <p v-if="recentArtifacts.length === 0" class="quiet-line">
              暂无沉淀成果。在任务工作台中生成的报告或总结会按版本归档在这里。
            </p>

            <ul v-else class="clean-list">
              <li v-for="art in recentArtifacts" :key="art.artifact_id">
                <button
                  type="button"
                  class="clean-row"
                  @click="
                    router.push({
                      name: 'task',
                      params: { id: art.task_id },
                      query: { tab: 'artifacts' },
                    })
                  "
                >
                  <span class="clean-row__title">{{ art.title }}</span>
                  <span class="clean-row__meta">{{ art.task_title }}</span>
                  <UiBadge tone="success" mono>v{{ art.version }}</UiBadge>
                  <span class="clean-row__time">{{ formatRelative(art.created_at) }}</span>
                </button>
              </li>
            </ul>
          </section>

          <!-- Compact Project Links (streamlined, zero heavy sidebar box) -->
          <section class="desk-section">
            <header class="sec-head">
              <h2 class="sec-head__title">项目档案</h2>
              <RouterLink to="/projects" class="sec-head__link">
                <span>全部项目</span>
                <AppIcon name="chevron-right" :size="14" />
              </RouterLink>
            </header>

            <p v-if="activeProjects.length === 0" class="quiet-line">
              还没有活跃项目，可随时点击右上角新建项目来集中管理资料。
            </p>

            <div v-else class="project-strip">
              <RouterLink
                v-for="project in activeProjects"
                :key="project.id"
                :to="`/projects/${project.id}`"
                class="project-link"
              >
                <AppIcon name="folder" :size="14" class="project-link__icon" />
                <span class="project-link__name">{{ project.name }}</span>
                <span class="project-link__meta">
                  {{ project.task_count }} 任务 · {{ project.file_count }} 资料
                </span>
              </RouterLink>
            </div>
          </section>
        </div>

        <!-- Right Open Column: 7-day Pulse (elevated from bottom, borderless rhythm) -->
        <aside class="overview-card studio-ledger__pulse">
          <header class="pulse-head">
            <div>
              <h2 class="sec-head__title">{{ activeStat.label }}</h2>
              <p class="pulse-total">{{ activeStat.value }}</p>
            </div>

            <div class="chart-tabs" role="tablist" aria-label="统计维度">
              <button
                type="button"
                role="tab"
                class="chart-tab"
                :class="{ 'chart-tab--active': activeStatKey === 'conversations' }"
                :aria-selected="activeStatKey === 'conversations'"
                @click="activeStatKey = 'conversations'"
              >
                对话轮数
              </button>
              <button
                type="button"
                role="tab"
                class="chart-tab"
                :class="{ 'chart-tab--active': activeStatKey === 'tokens' }"
                :aria-selected="activeStatKey === 'tokens'"
                @click="activeStatKey = 'tokens'"
              >
                Token
              </button>
            </div>
          </header>

          <StatsBarChart
            :values="activeStat.series"
            :labels="dailyLabels"
            :format="activeStat.format"
          />
        </aside>
      </div>
    </template>

    <NewProjectModal
      :open="newProjectOpen"
      @close="newProjectOpen = false"
      @created="onProjectCreated"
    />
  </section>
</template>

<style scoped>
.today {
  display: flex;
  flex-direction: column;
  gap: 38px;
  padding-top: 6px;
}

/* --------------------- Open Editorial Welcome Stage ---------------------- */

.welcome-stage {
  display: flex;
  flex-direction: column;
  gap: 20px;
  animation: rise 400ms var(--ease-out) both;
}

.welcome-stage__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.welcome-date {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  margin: 0;
  font-family: var(--font-sans);
  font-size: 14px;
  font-weight: 500;
  color: var(--text-secondary);
  letter-spacing: 0.01em;
}

.welcome-date__dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--success);
  box-shadow: 0 0 0 4px var(--success-soft);
  animation: pulse-soft 2.4s ease-in-out infinite;
}

.welcome-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.welcome-greeting {
  margin: 0;
  font-size: clamp(42px, 4.4vw, 54px);
  line-height: 1.06;
  color: var(--text);
}

.quick-launch {
  display: flex;
  align-items: center;
  gap: 12px;
  max-width: 680px;
  padding: 7px 7px 7px 16px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-xl);
  background: var(--bg-paper);
  box-shadow: var(--shadow-sm), var(--surface-edge);
  transition:
    border-color var(--dur-2) var(--ease-soft),
    box-shadow var(--dur-2) var(--ease-out),
    transform var(--dur-2) var(--ease-spring);
}

.quick-launch:focus-within {
  border-color: var(--accent);
  box-shadow:
    0 0 0 4px var(--accent-soft),
    var(--shadow-md);
  transform: translateY(-1px);
}

.quick-launch__icon {
  color: var(--accent);
  flex-shrink: 0;
}

.quick-launch__input {
  flex: 1;
  min-width: 0;
  height: 38px;
  border: 0;
  background: transparent;
  color: var(--text);
  font-size: 15px;
  outline: none;
}

.quick-launch__input::placeholder {
  color: var(--text-muted);
}

.quick-launch__go {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 38px;
  padding: 0 18px;
  border: 0;
  border-radius: var(--radius-lg);
  background: var(--accent);
  color: var(--accent-ink);
  font-size: var(--text-sm);
  font-weight: 600;
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease-soft),
    transform var(--dur-2) var(--ease-spring),
    box-shadow var(--dur-2) var(--ease-out);
}

.quick-launch__go:hover:not(:disabled) {
  background: var(--accent-hover);
  box-shadow: 0 6px 18px -6px rgba(var(--accent-rgb), 0.55);
}

.quick-launch__go:active:not(:disabled) {
  transform: scale(0.96);
}

/* --------------------- Open Telemetry Strip (No Boxes) ------------------- */

.telemetry-strip {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  margin-top: 6px;
  padding: 16px 0;
  border-top: 1px solid var(--rule);
  border-bottom: 1px solid var(--rule);
}

.telemetry-item {
  display: flex;
  align-items: baseline;
  gap: 9px;
  padding: 4px 18px;
  border-right: 1px solid var(--rule);
  transition: color var(--dur-1) var(--ease-soft);
}

.telemetry-item:first-child {
  padding-left: 2px;
}

.telemetry-item:last-child {
  border-right: 0;
}

.telemetry-item__dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  align-self: center;
  flex-shrink: 0;
}

.telemetry-item__dot--accent {
  background: var(--accent);
}

.telemetry-item__dot--violet {
  background: var(--tone-violet);
}

.telemetry-item__dot--teal {
  background: var(--tone-teal);
}

.telemetry-item__dot--emerald {
  background: var(--tone-emerald);
}

.telemetry-item__val {
  font-size: 24px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  line-height: 1;
  color: var(--text);
  transition: transform var(--dur-2) var(--ease-spring), color var(--dur-1) var(--ease-soft);
}

a.telemetry-item:hover .telemetry-item__val {
  color: var(--accent);
  transform: translateY(-1px);
}

.telemetry-item__label {
  font-size: var(--text-sm);
  color: var(--text-muted);
  white-space: nowrap;
}

.telemetry-item__arrow {
  margin-left: auto;
  align-self: center;
  color: var(--accent);
  opacity: 0;
  transform: translate(-3px, 3px);
  transition:
    opacity var(--dur-2) var(--ease-out),
    transform var(--dur-2) var(--ease-spring);
}

a.telemetry-item:hover .telemetry-item__arrow {
  opacity: 1;
  transform: translate(0, 0);
}

/* --------------------- Live Background Strip ----------------------------- */

.live-strip {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  padding: 10px 14px;
  border-left: 3px solid var(--accent);
  background: var(--accent-soft);
  border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
  font-size: var(--text-xs);
}

.live-strip__dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--accent);
  animation: pulse-soft 1.4s ease-in-out infinite;
}

.live-strip__label {
  font-weight: 600;
  color: var(--text);
}

.live-strip__jobs {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-left: auto;
  color: var(--accent);
}

/* --------------------- Sections & Focal Continue Cards ------------------- */

.desk-section {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.sec-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.sec-head__left {
  display: flex;
  align-items: center;
  gap: 8px;
}

.sec-head__title {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: var(--text);
}

.sec-head__count {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--tone-emerald);
}

.sec-head__link {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  font-size: var(--text-xs);
  font-weight: 500;
  color: var(--text-muted);
  transition: color var(--dur-1) var(--ease-soft);
}

.sec-head__link:hover {
  color: var(--accent);
}

.quiet-empty {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 18px 0;
  border-bottom: 1px solid var(--rule);
}

.quiet-empty__text {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--text-muted);
}

.quiet-line {
  margin: 0;
  padding: 10px 0 4px;
  font-size: var(--text-sm);
  line-height: 1.6;
  color: var(--text-muted);
}

.continue-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
}

.continue-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 18px 20px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-lg);
  background: var(--bg-paper);
  box-shadow: var(--shadow-xs), var(--surface-edge);
  transition:
    border-color var(--dur-2) var(--ease-out),
    box-shadow var(--dur-2) var(--ease-out),
    transform var(--dur-2) var(--ease-spring);
}

.continue-card:hover {
  border-color: var(--accent-border);
  box-shadow: var(--shadow-md), var(--surface-edge);
  transform: translateY(-3px);
}

.continue-card__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.continue-card__project {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: var(--text-xs);
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.continue-card__title {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.continue-card__foot {
  display: flex;
  align-items: center;
  gap: 10px;
  padding-top: 10px;
  border-top: 1px solid var(--rule);
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.continue-card__model {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.continue-card__time {
  margin-left: auto;
  color: var(--text-faint);
  white-space: nowrap;
}

.continue-card__go {
  color: var(--accent);
  opacity: 0;
  transform: translate(-3px, 3px);
  transition:
    opacity var(--dur-2) var(--ease-out),
    transform var(--dur-2) var(--ease-spring);
}

.continue-card:hover .continue-card__go {
  opacity: 1;
  transform: translate(0, 0);
}

/* --------------------- Open Two-Column Studio Ledger --------------------- */

.studio-ledger {
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(300px, 1fr);
  gap: 44px;
  padding-top: 10px;
  border-top: 1px solid var(--rule);
  align-items: start;
}

.studio-ledger__left {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 32px;
}

.clean-list {
  list-style: none;
  margin: 0;
  padding: 0;
  border-top: 1px solid var(--rule);
}

.clean-row {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  padding: 11px 6px;
  border: 0;
  border-bottom: 1px solid var(--rule);
  background: transparent;
  text-align: left;
  cursor: pointer;
  transition:
    background-color var(--dur-1) var(--ease-soft),
    padding-left var(--dur-2) var(--ease-out);
}

.clean-row:hover {
  background: var(--bg-hover);
  padding-left: 10px;
}

.clean-row__title {
  flex: 1;
  min-width: 0;
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.clean-row__meta {
  max-width: 160px;
  font-size: var(--text-xs);
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.clean-row__time {
  font-size: var(--text-xs);
  color: var(--text-faint);
  white-space: nowrap;
}

.project-strip {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
  gap: 8px 18px;
}

.project-link {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 9px 8px;
  border-bottom: 1px solid var(--rule);
  transition:
    border-color var(--dur-1) var(--ease-soft),
    transform var(--dur-2) var(--ease-spring);
}

.project-link:hover {
  border-bottom-color: var(--accent);
  transform: translateX(3px);
}

.project-link__icon {
  color: var(--tone-violet);
  flex-shrink: 0;
}

.project-link__name {
  flex: 1;
  min-width: 0;
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.project-link__meta {
  font-size: var(--text-xs);
  color: var(--text-muted);
  white-space: nowrap;
}

/* --------------------- Right Open Pulse Column --------------------------- */

.studio-ledger__pulse {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding-left: 32px;
  border-left: 1px solid var(--rule);
}

.pulse-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.pulse-total {
  margin: 4px 0 0;
  font-size: 26px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  line-height: 1.1;
  color: var(--text);
}

.chart-tabs {
  display: inline-flex;
  padding: 2px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--bg-sunken);
}

.chart-tab {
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

.chart-tab--active {
  background: var(--bg-paper);
  color: var(--accent);
  font-weight: 600;
  box-shadow: var(--shadow-xs);
}

@media (max-width: 1080px) {
  .telemetry-strip {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 14px 0;
  }
  .telemetry-item:nth-child(2) {
    border-right: 0;
  }
  .continue-grid {
    grid-template-columns: 1fr;
  }
  .studio-ledger {
    grid-template-columns: 1fr;
    gap: 32px;
  }
  .studio-ledger__pulse {
    padding-left: 0;
    padding-top: 24px;
    border-left: 0;
    border-top: 1px solid var(--rule);
  }
}
</style>
