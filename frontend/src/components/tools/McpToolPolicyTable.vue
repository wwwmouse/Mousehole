<script setup lang="ts">
import AppIcon from '@/components/AppIcon.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import type { McpDiscoveredTool, McpServer, McpToolPolicy } from '@/api/types'

export type PolicyFilter = 'all' | 'allow' | 'ask' | 'deny'

const props = defineProps<{
  server: McpServer
  tools: McpDiscoveredTool[]
  policyFilter: PolicyFilter
  policyBusyKey: string | null
}>()

const emit = defineEmits<{
  'update:policyFilter': [filter: PolicyFilter]
  'set-policy': [tool: McpDiscoveredTool, policy: McpToolPolicy | null]
}>()

function policyCount(filter: PolicyFilter): number {
  const list = props.server.tools ?? []
  if (filter === 'all') return list.length
  return list.filter((tool) => tool.effective_policy === filter).length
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
</script>

<template>
  <div class="tools-section">
    <div class="tools-section__head">
      <div class="policy-filters" role="tablist" aria-label="按信任策略筛选工具">
        <button
          v-for="tab in (['all', 'allow', 'ask', 'deny'] as PolicyFilter[])"
          :key="tab"
          type="button"
          class="policy-filter"
          :class="{ 'policy-filter--active': policyFilter === tab }"
          @click="emit('update:policyFilter', tab)"
        >
          {{ tab === 'all' ? '全部' : tab === 'allow' ? '直通' : tab === 'ask' ? '审批' : '禁用' }}
          <span class="num">{{ policyCount(tab) }}</span>
        </button>
      </div>
      <span class="policy-legend">默认规则：仅本机非开放网络的显式只读直通；开放网络/远程服务默认需审批（防上下文外发）</span>
    </div>

    <div v-if="server.tools.length === 0" class="tools-empty-inline">
      <AppIcon name="plug" :size="18" />
      <span>尚未发现工具，请点击右上角「测试并发现」拉取此连接器提供的工具清单。</span>
    </div>

    <div v-else-if="tools.length === 0" class="tools-empty-inline">
      <span>当前策略分类下没有工具。</span>
    </div>

    <ul v-else class="tool-list">
      <li v-for="tool in tools" :key="tool.name" class="tool-item">
        <div class="tool-item__main">
          <div class="tool-item__head">
            <code class="tool-item__name num">{{ tool.name }}</code>
            <UiBadge :tone="riskMeta(tool).tone">{{ riskMeta(tool).label }}</UiBadge>
            <UiBadge v-if="tool.annotations.open_world === true" tone="warning">开放网络</UiBadge>
            <button
              v-if="tool.override_policy !== null"
              type="button"
              class="tool-reset"
              :disabled="policyBusyKey === `${server.id}::${tool.name}`"
              @click="emit('set-policy', tool, null)"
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
            :disabled="policyBusyKey === `${server.id}::${tool.name}`"
            @click="emit('set-policy', tool, 'allow')"
          >
            直通
          </button>
          <button
            type="button"
            class="policy-switch__btn"
            :class="{ 'policy-switch__btn--ask': tool.effective_policy === 'ask' }"
            :disabled="policyBusyKey === `${server.id}::${tool.name}`"
            @click="emit('set-policy', tool, 'ask')"
          >
            审批
          </button>
          <button
            type="button"
            class="policy-switch__btn"
            :class="{ 'policy-switch__btn--deny': tool.effective_policy === 'deny' }"
            :disabled="policyBusyKey === `${server.id}::${tool.name}`"
            @click="emit('set-policy', tool, 'deny')"
          >
            禁用
          </button>
        </div>
      </li>
    </ul>
  </div>
</template>

<style scoped>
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
}

.policy-filter {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px;
  border: 1px solid var(--rule);
  border-radius: var(--radius);
  background: var(--bg-paper);
  color: var(--text-muted);
  font-size: var(--text-xs);
  cursor: pointer;
}

.policy-filter--active {
  border-color: var(--accent-border);
  background: var(--accent-soft);
  color: var(--text);
}

.policy-legend {
  font-size: var(--text-xs);
  color: var(--text-faint);
}

.tools-empty-inline {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 20px;
  border: 1px dashed var(--rule-strong);
  border-radius: var(--radius);
  color: var(--text-muted);
  font-size: var(--text-sm);
}

.tool-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.tool-item {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 14px;
  border: 1px solid var(--rule);
  border-radius: var(--radius);
  background: var(--bg-paper);
}

.tool-item__main {
  flex: 1;
  min-width: 0;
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
  font-weight: 600;
  font-size: var(--text-sm);
}

.tool-item__desc {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--text-muted);
}

.tool-reset {
  border: 0;
  background: transparent;
  color: var(--accent);
  font-size: var(--text-xs);
  cursor: pointer;
}

.tool-schema summary {
  font-size: var(--text-xs);
  color: var(--text-faint);
  cursor: pointer;
}

.tool-schema__pre {
  margin: 6px 0 0;
  padding: 10px;
  border-radius: var(--radius);
  background: var(--bg-subtle);
  font-size: 11px;
  overflow: auto;
  max-height: 220px;
}

.policy-switch {
  display: inline-flex;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius);
  overflow: hidden;
  flex-shrink: 0;
}

.policy-switch__btn {
  padding: 5px 10px;
  border: 0;
  background: var(--bg-paper);
  color: var(--text-muted);
  font-size: var(--text-xs);
  cursor: pointer;
}

.policy-switch__btn + .policy-switch__btn {
  border-left: 1px solid var(--rule);
}

.policy-switch__btn--allow {
  background: var(--tone-green-soft);
  color: var(--tone-green);
  font-weight: 600;
}

.policy-switch__btn--ask {
  background: var(--accent-soft);
  color: var(--accent);
  font-weight: 600;
}

.policy-switch__btn--deny {
  background: var(--tone-red-soft);
  color: var(--tone-red);
  font-weight: 600;
}
</style>
