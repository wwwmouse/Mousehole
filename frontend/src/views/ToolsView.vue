<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import LoadingState from '@/components/LoadingState.vue'
import McpServerModal from '@/components/mcp/McpServerModal.vue'
import McpServerCardList from '@/components/tools/McpServerCardList.vue'
import McpToolPolicyTable, { type PolicyFilter } from '@/components/tools/McpToolPolicyTable.vue'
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
  return policyFilter.value === 'all'
    ? list
    : list.filter((tool) => tool.effective_policy === policyFilter.value)
})

function endpointLabel(server: McpServer): string {
  if (server.transport === 'streamable_http') return server.url || '（未配置 URL）'
  return [server.command ?? '', ...server.args].filter(Boolean).join(' ') || '（未配置命令）'
}

function replaceServer(updated: McpServer): void {
  const idx = servers.value.findIndex((item) => item.id === updated.id)
  servers.value =
    idx === -1
      ? [...servers.value, updated]
      : servers.value.map((item, i) => (i === idx ? updated : item))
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
    app.notify(res.ok ? 'success' : 'error', res.message)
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
    if (autoTest) await runTest(created.id)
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
    if (autoTest) await runTest(updated.id)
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
  policyBusyKey.value = `${server.id}::${tool.name}`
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
    if (selectedId.value === target.id) selectedId.value = servers.value[0]?.id ?? null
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
          接入标准 MCP 外部连接器，并逐工具指定信任策略：仅本机非联网的显式只读工具默认直通；开放网络、远程服务、写操作与未标注工具默认需人工审批（开启直通后模型可能将当前上下文作为参数发送至外部服务）。
        </p>
      </div>
      <div class="index-head__actions">
        <UiButton variant="primary" size="sm" @click="openCreate(null)">
          <AppIcon name="plus" :size="14" /> 添加连接器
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
            <AppIcon name="plus" :size="14" /> 添加连接器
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
              <UiBadge tone="neutral" mono>{{ preset.transport === 'stdio' ? 'STDIO' : 'HTTP' }}</UiBadge>
            </div>
            <p>{{ preset.description }}</p>
          </button>
        </div>
      </div>
    </div>

    <div v-else class="tools-layout">
      <McpServerCardList
        :servers="visibleServers"
        :selected-id="selectedServer?.id ?? null"
        :search="search"
        @update:search="search = $event"
        @select="(id) => { selectedId = id; policyFilter = 'all' }"
      />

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
            <p v-if="selectedServer.description" class="detail-head__desc">{{ selectedServer.description }}</p>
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
              <AppIcon name="refresh" :size="13" /> 测试并发现
            </UiButton>
            <UiButton variant="secondary" size="sm" :disabled="togglingId === selectedServer.id" @click="toggleEnabled(selectedServer)">
              {{ selectedServer.enabled ? '停用' : '启用' }}
            </UiButton>
            <UiButton variant="ghost" size="sm" @click="openEdit(selectedServer)">编辑</UiButton>
            <UiButton variant="ghost" size="sm" class="btn-danger-text" @click="deleteTarget = selectedServer">删除</UiButton>
          </div>
        </header>

        <div v-if="selectedServer.last_error" class="server-error-banner">
          <AppIcon name="alert" :size="15" />
          <div>
            <strong>最近连接失败</strong>
            <p>{{ selectedServer.last_error }}</p>
          </div>
        </div>

        <McpToolPolicyTable
          :server="selectedServer"
          :tools="filteredTools"
          :policy-filter="policyFilter"
          :policy-busy-key="policyBusyKey"
          @update:policy-filter="policyFilter = $event"
          @set-policy="(tool, policy) => setToolPolicy(selectedServer!, tool, policy)"
        />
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
.tools-empty-wrap,
.empty-presets {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}
.empty-presets {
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
}
.empty-preset-card__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.tools-layout {
  display: grid;
  grid-template-columns: 280px minmax(0, 1fr);
  gap: 20px;
}
.tools-detail-col {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}
.detail-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  flex-wrap: wrap;
  padding-bottom: 14px;
  border-bottom: 1px solid var(--rule);
}
.detail-head__info {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}
.detail-head__title-row,
.detail-head__meta,
.detail-head__actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.detail-head__title {
  margin: 0;
  font-size: var(--text-lg);
}
.detail-head__desc,
.detail-checked {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--text-muted);
}
.endpoint-code {
  padding: 2px 6px;
  border-radius: 4px;
  background: var(--bg-subtle);
  font-size: 11px;
}
.server-error-banner {
  display: flex;
  gap: 10px;
  padding: 12px 14px;
  border: 1px solid var(--tone-red-border);
  border-radius: var(--radius);
  background: var(--tone-red-soft);
  color: var(--tone-red);
  font-size: var(--text-sm);
}
.server-error-banner p {
  margin: 2px 0 0;
}
.btn-danger-text {
  color: var(--tone-red);
}
</style>
