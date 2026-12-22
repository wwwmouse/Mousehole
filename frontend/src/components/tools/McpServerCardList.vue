<script setup lang="ts">
import AppIcon from '@/components/AppIcon.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import type { McpServer } from '@/api/types'

defineProps<{
  servers: McpServer[]
  selectedId: string | null
  search: string
}>()

const emit = defineEmits<{
  'update:search': [val: string]
  select: [serverId: string]
}>()
</script>

<template>
  <div class="tools-list-col">
    <div class="index-search">
      <AppIcon name="search" :size="14" class="index-search__icon" />
      <input
        :value="search"
        type="search"
        class="index-search__input"
        placeholder="筛选连接器…"
        aria-label="筛选连接器"
        @input="emit('update:search', ($event.target as HTMLInputElement).value)"
      />
    </div>

    <ul class="server-rows">
      <li v-for="server in servers" :key="server.id">
        <button
          type="button"
          class="server-row"
          :class="{
            'server-row--active': selectedId === server.id,
            'server-row--disabled': !server.enabled,
          }"
          @click="emit('select', server.id)"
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
</template>

<style scoped>
.tools-list-col {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.index-search {
  position: relative;
  display: flex;
  align-items: center;
}

.index-search__icon {
  position: absolute;
  left: 10px;
  color: var(--text-faint);
  pointer-events: none;
}

.index-search__input {
  width: 100%;
  height: 34px;
  padding: 0 10px 0 30px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius);
  background: var(--bg-paper);
  color: var(--text);
  font-size: var(--text-sm);
}

.server-rows {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.server-row {
  width: 100%;
  padding: 10px 12px;
  border: 1px solid var(--rule);
  border-radius: var(--radius);
  background: var(--bg-paper);
  text-align: left;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.server-row--active {
  border-color: var(--accent-border);
  background: var(--accent-soft);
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
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-weight: 600;
  font-size: var(--text-sm);
}

.server-row__meta {
  display: flex;
  justify-content: space-between;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}

.status-dot--ok {
  background: var(--tone-green);
}

.status-dot--err {
  background: var(--tone-red);
}

.status-dot--off {
  background: var(--text-faint);
}

.status-dot--idle {
  background: var(--accent);
}
</style>
