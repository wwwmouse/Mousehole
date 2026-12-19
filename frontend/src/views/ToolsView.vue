<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import LoadingState from '@/components/LoadingState.vue'
import McpServerModal from '@/components/mcp/McpServerModal.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiEmpty from '@/components/ui/UiEmpty.vue'
import {
  createMcpServer,
  deleteMcpServer,
  listMcpPresets,
  listMcpServers,
  testMcpServer,
  updateMcpServer,
  updateMcpToolPolicy,
} from '@/api/endpoints'
import type {
  McpDiscoveredTool,
  McpPreset,
  McpServer,
  McpServerCreatePayload,
  McpServerUpdatePayload,
  McpToolPolicy,
} from '@/api/types'
import { useAppStore } from '@/stores/app'
import { errorMessage } from '@/utils/errors'
import { formatDateTime } from '@/utils/format'

type PolicyFilter = 'all' | 'allow' | 'ask' | 'deny'

const app = useAppStore()

const servers = ref<McpServer[]>([])
const presets = ref<McpPreset[]>([])
const loading = ref(true)
const error = ref<string | null>(null)
const search = ref('')
const selectedId = ref<string | null>(null)
const policyFilter = ref<PolicyFilter>('all')

const modalOpen = ref(false)
const editing = ref<McpServer | null>(null)
const initialPreset = ref<McpPreset | null>(null)
const saving = ref(false)

const testingId = ref<string | null>(null)
const togglingId = ref<string | null>(null)
const policyBusyKey = ref<string | null>(null)

const deleteTarget = ref<McpServer | null>(null)
const deleting = ref(false)

const visibleServers = computed(() => {
  const q = search.value.trim().toLowerCase()
  if (!q) return servers.value
  return servers.value.filter(
    (s) =>
      s.name.toLowerCase().includes(q) ||
      s.description.toLowerCase().includes(q) ||
      (s.url ?? '').toLowerCase().includes(q) ||
      (s.command ?? '').toLowerCase().includes(q),
  )
})

const selectedServer = computed(
  () => servers.value.find((s) => s.id === selectedId.value) ?? visibleServers.value[0] ?? null,
)

const filteredTools = computed(() => {
  const list = selectedServer.value?.tools ?? []
  if (policyFilter.value === 'all') return list
  return list.filter((tool) => tool.effective_policy === policyFilter.value)
})

function policyCount(filter: PolicyFilter): number {
  const list = selectedServer.value?.tools ?? []
  if (filter === 'all') return list.length
  return list.filter((tool) => tool.effective_policy === filter).length
}

function endpointLabel(server: McpServer): string {
  if (server.transport === 'streamable_http') return server.url || '（未配置 URL）'
  return [server.command ?? '', ...server.args].filter(Boolean).join(' ') || '（未配置命令）'
}

function riskMeta(tool: McpDiscoveredTool): {
  label: string
  tone: 'success' | 'warning' | 'danger' | 'neutral'
} {
  if (tool.risk_level === 'read_only') return { label: '只读', tone: 'success' }
  if (tool.risk_level === 'destructive') return { label: '破坏性', tone: 'danger' }
  if (tool.risk_level === 'write') return { label: '写操作', tone: 'warning' }
  return { label: '未标注', tone: 'neutral' }
}

function schemaSummary(tool: McpDiscoveredTool): string {
  return JSON.stringify(tool.input_schema ?? {}, null, 2)
}

function replaceServer(updated: McpServer): void {
  const idx = servers.value.findIndex((item) => item.id === updated.id)
  if (idx === -1) {
    servers.value = [...servers.value, updated]
  } else {
    servers.value = servers.value.map((item, i) => (i === idx ? updated : item))
  }
}

async function load(): Promise<void> {
  loading.value = true
  error.value = null
  try {
    const [serverList, presetList] = await Promise.all([
      listMcpServers(),
      listMcpPresets().catch(() => [] as McpPreset[]),
    ])
    servers.value = serverList
    presets.value = presetList
    if (serverList.length > 0 && !serverList.some((s) => s.id === selectedId.value)) {
      selectedId.value = serverList[0]?.id ?? null
    }
  } catch (err) {
    error.value = errorMessage(err)
  } finally {
    loading.value = false
  }
}

function openCreate(preset: McpPreset | null = null): void {
  editing.value = null
  initialPreset.value = preset
  modalOpen.value = true
}

function openEdit(server: McpServer): void {
  editing.value = server
  initialPreset.value = null
  modalOpen.value = true
}

async function runTest(serverId: string): Promise<void> {
  testingId.value = serverId
  try {
    const res = await testMcpServer(serverId)
    replaceServer(res.server)
    if (res.ok) {
      app.notify('success', res.message)
    } else {
      app.notify('error', res.message)
    }
  } catch (err) {
    app.notifyError(err)
  } finally {
    testingId.value = null
  }
}

async function handleCreate(payload: McpServerCreatePayload, autoTest: boolean): Promise<void> {
  saving.value = true
  try {
    const created = await createMcpServer(payload)
    replaceServer(created)
    selectedId.value = created.id
    policyFilter.value = 'all'
    modalOpen.value = false
    app.notify('success', `已添加连接器「${created.name}」`)
    if (autoTest) {
      await runTest(created.id)
    }
  } catch (err) {
    app.notifyError(err)
  } finally {
    saving.value = false
  }
}

async function handleUpdate(
  serverId: string,
  payload: McpServerUpdatePayload,
  autoTest: boolean,
): Promise<void> {
  saving.value = true
  try {
    const updated = await updateMcpServer(serverId, payload)
    replaceServer(updated)
    modalOpen.value = false
    app.notify('success', `已更新连接器「${updated.name}」`)
    if (autoTest) {
      await runTest(updated.id)
    }
  } catch (err) {
    app.notifyError(err)
  } finally {
    saving.value = false
  }
}

async function toggleEnabled(server: McpServer): Promise<void> {
  togglingId.value = server.id
  try {
    const updated = await updateMcpServer(server.id, { enabled: !server.enabled })
    replaceServer(updated)
    app.notify('info', updated.enabled ? `已启用「${updated.name}」` : `已停用「${updated.name}」`)
  } catch (err) {
    app.notifyError(err)
  } finally {
    togglingId.value = null
  }
}

async function setToolPolicy(
  server: McpServer,
  tool: McpDiscoveredTool,
  policy: McpToolPolicy | null,
): Promise<void> {
  const key = `${server.id}::${tool.name}`
  policyBusyKey.value = key
  try {
    const updated = await updateMcpToolPolicy(server.id, tool.name, policy)
    replaceServer(updated)
  } catch (err) {
    app.notifyError(err)
  } finally {
    policyBusyKey.value = null
  }
}

async function confirmDelete(): Promise<void> {
  const target = deleteTarget.value
  if (!target) return
  deleting.value = true
  try {
    await deleteMcpServer(target.id)
    servers.value = servers.value.filter((item) => item.id !== target.id)
    if (selectedId.value === target.id) {
      selectedId.value = servers.value[0]?.id ?? null
    }
    deleteTarget.value = null
    app.notify('success', `已删除连接器「${target.name}」`)
  } catch (err) {
    app.notifyError(err)
  } finally {
    deleting.value = false
  }
}

onMounted(() => void load())
</script>

<template>
  <section class="tools-page">
    <header class="index-head">
      <div>
        <h1 class="index-head__title font-display">工具库</h1>
        <p class="index-head__desc">
          接入标准 MCP 外部连接器，并逐工具指定信任策略：只读可直通，写操作与未标注工具默认需人工审批。
        </p>
      </div>
      <div class="index-head__actions">
        <UiButton variant="primary" size="sm" @click="openCreate(null)">
          <AppIcon name="plus" :size="14" />
          添加连接器
        </UiButton>
      </div>
    </header>

    <LoadingState v-if="loading" label="正在加载外部工具库…" />

    <div v-else-if="error" class="panel panel--error">
      <AppIcon name="alert" :size="16" />
      <div>
        <p class="panel--error__title">工具库加载失败</p>
        <p class="panel--error__desc">{{ error }}</p>
      </div>
      <UiButton variant="ghost" size="sm" @click="load">重试</UiButton>
    </div>

    <div v-else-if="servers.length === 0" class="tools-empty-wrap">
      <UiEmpty
        icon="plug"
        title="还没有接入外部连接器"
        description="添加支持 Streamable HTTP 或本地 stdio 的 MCP Server，发现工具后按信任边界放行。"
      >
        <template #actions>
          <UiButton variant="primary" size="sm" @click="openCreate(null)">
            <AppIcon name="plus" :size="14" />
            添加连接器
          </UiButton>
        </template>
      </UiEmpty>

      <div v-if="presets.length" class="empty-presets">
        <p class="empty-presets__title">从常用模板快速开始</p>
        <div class="empty-presets__grid">
          <button
            v-for="preset in presets"
            :key="preset.id"
            type="button"
            class="empty-preset-card"
            @click="openCreate(preset)"
          >
            <div class="empty-preset-card__head">
              <strong>{{ preset.name }}</strong>
              <UiBadge tone="neutral" mono>
                {{ preset.transport === 'stdio' ? 'STDIO' : 'HTTP' }}
              </UiBadge>
            </div>
            <p>{{ preset.description }}</p>
          </button>
        </div>
      </div>
    </div>

    <div v-else class="tools-layout">
      <div class="tools-list-col">
        <div class="index-search">
          <AppIcon name="search" :size="14" class="index-search__icon" />
          <input
            v-model="search"
            type="search"
            class="index-search__input"
            placeholder="筛选连接器…"
            aria-label="筛选连接器"
          />
        </div>

        <ul class="server-rows">
          <li v-for="server in visibleServers" :key="server.id">
            <button
              type="button"
              class="server-row"
              :class="{
                'server-row--active': selectedServer?.id === server.id,
                'server-row--disabled': !server.enabled,
              }"
              @click="
                selectedId = server.id;
                policyFilter = 'all'
              "
            >
              <div class="server-row__head">
                <span class="server-row__name">
                  <span
                    class="status-dot"
                    :class="
                      !server.enabled
                        ? 'status-dot--off'
                        : server.last_error
                          ? 'status-dot--err'
                          : server.last_checked_at
                            ? 'status-dot--ok'
                            : 'status-dot--idle'
                    "
                  />
                  {{ server.name }}
                </span>
                <UiBadge tone="neutral" mono>
                  {{ server.transport === 'stdio' ? 'STDIO' : 'HTTP' }}
                </UiBadge>
              </div>
              <div class="server-row__meta">
                <span>{{ server.enabled ? '已启用' : '已停用' }}</span>
                <span class="num">{{ server.enabled_tool_count }}/{{ server.tool_count }} 工具</span>
              </div>
            </button>
          </li>
        </ul>
      </div>

      <div v-if="selectedServer" class="tools-detail-col">
        <header class="detail-head">
          <div class="detail-head__info">
            <div class="detail-head__title-row">
              <h2 class="detail-head__title">{{ selectedServer.name }}</h2>
              <UiBadge :tone="selectedServer.enabled ? 'success' : 'neutral'" dot>
                {{ selectedServer.enabled ? '已启用' : '已停用' }}
              </UiBadge>
              <UiBadge tone="teal" mono>
                {{ selectedServer.transport === 'stdio' ? 'STDIO' : 'STREAMABLE HTTP' }}
              </UiBadge>
            </div>
            <p v-if="selectedServer.description" class="detail-head__desc">
              {{ selectedServer.description }}
            </p>
            <div class="detail-head__meta">
              <code class="endpoint-code num">{{ endpointLabel(selectedServer) }}</code>
              <span v-if="selectedServer.last_checked_at" class="detail-checked">
                最近探测：{{ formatDateTime(selectedServer.last_checked_at) }}
              </span>
            </div>
          </div>

          <div class="detail-head__actions">
            <UiButton
              variant="primary"
              size="sm"
              :loading="testingId === selectedServer.id"
              :disabled="testingId === selectedServer.id"
              @click="runTest(selectedServer.id)"
            >
              <AppIcon name="refresh" :size="13" />
              测试并发现
            </UiButton>
            <UiButton
              variant="secondary"
              size="sm"
              :disabled="togglingId === selectedServer.id"
              @click="toggleEnabled(selectedServer)"
            >
              {{ selectedServer.enabled ? '停用' : '启用' }}
            </UiButton>
            <UiButton variant="ghost" size="sm" @click="openEdit(selectedServer)">
              编辑
            </UiButton>
            <UiButton
              variant="ghost"
              size="sm"
              class="btn-danger-text"
              @click="deleteTarget = selectedServer"
            >
              删除
            </UiButton>
          </div>
        </header>

        <div v-if="selectedServer.last_error" class="server-error-banner">
          <AppIcon name="alert" :size="15" />
          <div>
            <strong>最近连接失败</strong>
            <p>{{ selectedServer.last_error }}</p>
          </div>
        </div>

        <div class="tools-section">
          <div class="tools-section__head">
            <div class="policy-filters" role="tablist" aria-label="按信任策略筛选工具">
              <button
                v-for="tab in (['all', 'allow', 'ask', 'deny'] as PolicyFilter[])"
                :key="tab"
                type="button"
                class="policy-filter"
                :class="{ 'policy-filter--active': policyFilter === tab }"
                @click="policyFilter = tab"
              >
                {{ tab === 'all' ? '全部' : tab === 'allow' ? '直通' : tab === 'ask' ? '审批' : '禁用' }}
                <span class="num">{{ policyCount(tab) }}</span>
              </button>
            </div>
            <span class="policy-legend">默认规则：显式只读直通，其余每次审批</span>
          </div>

          <div v-if="selectedServer.tools.length === 0" class="tools-empty-inline">
            <AppIcon name="plug" :size="18" />
            <span>尚未发现工具，请点击右上角「测试并发现」拉取此连接器提供的工具清单。</span>
          </div>

          <div v-else-if="filteredTools.length === 0" class="tools-empty-inline">
            <span>当前策略分类下没有工具。</span>
          </div>

          <ul v-else class="tool-list">
            <li v-for="tool in filteredTools" :key="tool.name" class="tool-item">
              <div class="tool-item__main">
                <div class="tool-item__head">
                  <code class="tool-item__name num">{{ tool.name }}</code>
                  <UiBadge :tone="riskMeta(tool).tone">{{ riskMeta(tool).label }}</UiBadge>
                  <button
                    v-if="tool.override_policy !== null"
                    type="button"
                    class="tool-reset"
                    :disabled="policyBusyKey === `${selectedServer.id}::${tool.name}`"
                    @click="setToolPolicy(selectedServer, tool, null)"
                  >
                    恢复默认
                  </button>
                </div>
                <p class="tool-item__desc">
                  {{ tool.description || '该工具未提供描述信息。' }}
                </p>
                <details class="tool-schema">
                  <summary>参数定义（Schema）</summary>
                  <pre class="tool-schema__pre num">{{ schemaSummary(tool) }}</pre>
                </details>
              </div>

              <div class="policy-switch" role="group" :aria-label="`${tool.name} 信任策略`">
                <button
                  type="button"
                  class="policy-switch__btn"
                  :class="{ 'policy-switch__btn--allow': tool.effective_policy === 'allow' }"
                  :disabled="policyBusyKey === `${selectedServer.id}::${tool.name}`"
                  @click="setToolPolicy(selectedServer, tool, 'allow')"
                >
                  直通
                </button>
                <button
                  type="button"
                  class="policy-switch__btn"
                  :class="{ 'policy-switch__btn--ask': tool.effective_policy === 'ask' }"
                  :disabled="policyBusyKey === `${selectedServer.id}::${tool.name}`"
                  @click="setToolPolicy(selectedServer, tool, 'ask')"
                >
                  审批
                </button>
                <button
                  type="button"
                  class="policy-switch__btn"
                  :class="{ 'policy-switch__btn--deny': tool.effective_policy === 'deny' }"
                  :disabled="policyBusyKey === `${selectedServer.id}::${tool.name}`"
                  @click="setToolPolicy(selectedServer, tool, 'deny')"
                >
                  禁用
                </button>
              </div>
            </li>
          </ul>
        </div>
      </div>
    </div>

    <McpServerModal
      :open="modalOpen"
      :editing="editing"
      :presets="presets"
      :initial-preset="initialPreset"
      :busy="saving"
      @close="modalOpen = false"
      @save-create="handleCreate"
      @save-update="handleUpdate"
    />

    <ConfirmDialog
      :open="Boolean(deleteTarget)"
      title="删除 MCP 连接器"
      :message="deleteTarget ? `确认删除连接器「${deleteTarget.name}」？其已保存的凭证和工具策略也会一并移除。` : ''"
      confirm-label="删除"
      danger
      :busy="deleting"
      @confirm="confirmDelete"
      @close="deleteTarget = null"
    />
  </section>
</template>

<style scoped>
.tools-page {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

.index-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--space-4);
  padding-bottom: var(--space-4);
  border-bottom: 1px solid var(--rule);
}

.index-head__title {
  margin: 0;
  font-size: var(--text-xl);
}

.index-head__desc {
  margin: 4px 0 0;
  font-size: var(--text-sm);
  color: var(--text-muted);
}

.tools-empty-wrap {
  display: flex;
  flex-direction: column;
  gap: var(--space-6);
}

.empty-presets {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding-top: var(--space-4);
  border-top: 1px solid var(--rule);
}

.empty-presets__title {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--text-muted);
}

.empty-presets__grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 12px;
}

.empty-preset-card {
  padding: 14px;
  border: 1px solid var(--rule);
  border-radius: var(--radius);
  background: var(--bg-paper);
  text-align: left;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 6px;
  transition:
    border-color var(--dur-1) var(--ease-soft),
    transform var(--dur-2) var(--ease-spring),
    box-shadow var(--dur-1) var(--ease-soft);
}

.empty-preset-card:hover {
  border-color: var(--accent-border);
  transform: translateY(-1px);
  box-shadow: var(--shadow-sm);
}

.empty-preset-card__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: var(--text-sm);
  color: var(--text);
}

.empty-preset-card p {
  margin: 0;
  font-size: 12px;
  color: var(--text-muted);
  line-height: 1.5;
}

.tools-layout {
  display: grid;
  grid-template-columns: 280px minmax(0, 1fr);
  gap: var(--space-6);
  align-items: start;
}

.tools-list-col {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding-right: var(--space-4);
  border-right: 1px solid var(--rule);
}

.index-search {
  position: relative;
}

.index-search__icon {
  position: absolute;
  left: 10px;
  top: 50%;
  transform: translateY(-50%);
  color: var(--text-faint);
  pointer-events: none;
}

.index-search__input {
  width: 100%;
  padding: 7px 10px 7px 32px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-sm);
  background: var(--bg-paper);
  color: var(--text);
  font-size: var(--text-sm);
}

.server-rows {
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.server-row {
  width: 100%;
  padding: 10px 12px;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  background: transparent;
  text-align: left;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 6px;
  transition: background-color var(--dur-1) var(--ease-soft), border-color var(--dur-1) var(--ease-soft);
}

.server-row:hover {
  background: var(--bg-hover);
}

.server-row--active {
  background: var(--accent-soft);
  border-color: var(--accent-border);
}

.server-row--disabled {
  opacity: 0.65;
}

.server-row__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.server-row__name {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--text);
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  flex-shrink: 0;
}

.status-dot--ok {
  background: var(--success);
}

.status-dot--err {
  background: var(--danger);
}

.status-dot--idle {
  background: var(--tone-teal);
}

.status-dot--off {
  background: var(--text-faint);
}

.server-row__meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
  color: var(--text-muted);
}

.tools-detail-col {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  min-width: 0;
}

.detail-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-4);
  padding-bottom: var(--space-4);
  border-bottom: 1px solid var(--rule);
  flex-wrap: wrap;
}

.detail-head__info {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
  flex: 1;
}

.detail-head__title-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.detail-head__title {
  margin: 0;
  font-size: var(--text-lg);
}

.detail-head__desc {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--text-secondary);
}

.detail-head__meta {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.endpoint-code {
  padding: 2px 7px;
  border-radius: var(--radius-xs);
  background: var(--code-bg);
  color: var(--text-secondary);
  font-size: 12px;
  word-break: break-all;
}

.detail-checked {
  font-size: 12px;
  color: var(--text-faint);
}

.detail-head__actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.btn-danger-text {
  color: var(--danger);
}

.server-error-banner {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid var(--danger-border);
  border-radius: var(--radius-sm);
  background: var(--danger-soft);
  color: var(--danger);
  font-size: 12.5px;
}

.server-error-banner p {
  margin: 2px 0 0;
  color: var(--text-secondary);
}

.tools-section {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.tools-section__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.policy-filters {
  display: inline-flex;
  gap: 4px;
  padding: 3px;
  border-radius: var(--radius-sm);
  background: var(--bg-subtle);
  border: 1px solid var(--rule);
}

.policy-filter {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 10px;
  border: 0;
  border-radius: var(--radius-xs);
  background: transparent;
  color: var(--text-muted);
  font-size: 12px;
  cursor: pointer;
}

.policy-filter--active {
  background: var(--bg-paper);
  color: var(--text);
  box-shadow: var(--shadow-xs);
  font-weight: 500;
}

.policy-legend {
  font-size: 12px;
  color: var(--text-faint);
}

.tools-empty-inline {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 20px;
  border: 1px dashed var(--rule-strong);
  border-radius: var(--radius);
  color: var(--text-muted);
  font-size: var(--text-sm);
}

.tool-list {
  margin: 0;
  padding: 0;
  list-style: none;
  border-top: 1px solid var(--rule);
}

.tool-item {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 14px 0;
  border-bottom: 1px solid var(--rule);
}

.tool-item__main {
  min-width: 0;
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.tool-item__head {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.tool-item__name {
  font-size: 13px;
  font-weight: 600;
  color: var(--text);
}

.tool-reset {
  border: 0;
  background: transparent;
  color: var(--accent);
  font-size: 12px;
  cursor: pointer;
  padding: 0;
}

.tool-reset:hover {
  text-decoration: underline;
}

.tool-item__desc {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--text-secondary);
  line-height: 1.5;
}

.tool-schema summary {
  cursor: pointer;
  font-size: 12px;
  color: var(--text-muted);
}

.tool-schema__pre {
  margin: 6px 0 0;
  padding: 8px 10px;
  border-radius: var(--radius-xs);
  background: var(--code-bg);
  color: var(--text-secondary);
  font-size: 11.5px;
  overflow-x: auto;
  max-height: 180px;
}

.policy-switch {
  display: inline-flex;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-sm);
  overflow: hidden;
  background: var(--bg-subtle);
  flex-shrink: 0;
}

.policy-switch__btn {
  padding: 5px 10px;
  border: 0;
  border-right: 1px solid var(--rule);
  background: transparent;
  color: var(--text-muted);
  font-size: 12px;
  cursor: pointer;
  transition: background-color var(--dur-1) var(--ease-soft), color var(--dur-1) var(--ease-soft);
}

.policy-switch__btn:last-child {
  border-right: 0;
}

.policy-switch__btn:hover:not(:disabled) {
  color: var(--text);
  background: var(--bg-hover);
}

.policy-switch__btn--allow {
  background: var(--success-soft);
  color: var(--success);
  font-weight: 600;
}

.policy-switch__btn--ask {
  background: var(--warning-soft);
  color: var(--warning);
  font-weight: 600;
}

.policy-switch__btn--deny {
  background: var(--danger-soft);
  color: var(--danger);
  font-weight: 600;
}
</style>
