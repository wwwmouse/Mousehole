<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import type { ChatToolApproval } from '@/composables/useChatStream'

const props = defineProps<{
  approval: ChatToolApproval
  busy?: boolean
}>()

const emit = defineEmits<{
  decide: [approvalId: string, approved: boolean]
}>()

const now = ref(Date.now())
let ticker: ReturnType<typeof setInterval> | null = null

const remainingSeconds = computed(() => {
  const elapsed = Math.floor((now.value - props.approval.receivedAt) / 1000)
  return Math.max(0, props.approval.expires_in - elapsed)
})

const riskBadge = computed<{ label: string; tone: 'warning' | 'danger' | 'neutral' | 'success' }>(() => {
  if (props.approval.risk_level === 'destructive') {
    return { label: '破坏性操作', tone: 'danger' }
  }
  if (props.approval.risk_level === 'write') {
    return { label: '写操作', tone: 'warning' }
  }
  if (props.approval.risk_level === 'read_only') {
    return { label: '只读', tone: 'success' }
  }
  return { label: '未标注风险', tone: 'warning' }
})

const argumentEntries = computed(() =>
  Object.entries(props.approval.arguments ?? {}).map(([key, value]) => ({
    key,
    display: typeof value === 'string' ? value : JSON.stringify(value, null, 2),
  })),
)

const formattedJson = computed(() =>
  JSON.stringify(props.approval.arguments ?? {}, null, 2),
)

const statusText = computed(() => {
  if (props.approval.status === 'approved') return '已批准，正在执行'
  if (props.approval.status === 'timeout') return '审批已超时，未执行'
  return props.approval.reason ? `已拒绝：${props.approval.reason}` : '已拒绝，未执行'
})

onMounted(() => {
  ticker = setInterval(() => {
    now.value = Date.now()
    if (props.approval.status !== 'pending' && ticker) {
      clearInterval(ticker)
      ticker = null
    }
  }, 1000)
})

onBeforeUnmount(() => {
  if (ticker) {
    clearInterval(ticker)
    ticker = null
  }
})
</script>

<template>
  <div
    class="approval-card"
    :class="`approval-card--${approval.status}`"
    role="region"
    aria-label="外部工具调用审批"
  >
    <div class="approval-card__head">
      <div class="approval-card__title-wrap">
        <AppIcon
          :name="approval.status === 'approved' ? 'shield-check' : 'shield-alert'"
          :size="15"
          class="approval-card__icon"
        />
        <span class="approval-card__title">
          {{ approval.status === 'pending' ? '请求执行外部工具' : statusText }}
        </span>
        <UiBadge :tone="riskBadge.tone">{{ riskBadge.label }}</UiBadge>
      </div>
      <span v-if="approval.status === 'pending'" class="approval-card__timer num">
        剩余 {{ remainingSeconds }}s
      </span>
    </div>

    <div class="approval-card__meta">
      <span v-if="approval.server_name" class="approval-card__server">
        {{ approval.server_name }}
      </span>
      <code class="approval-card__tool num">{{ approval.raw_tool_name || approval.display_name }}</code>
    </div>

    <template v-if="approval.status === 'pending'">
      <div v-if="argumentEntries.length" class="approval-args">
        <div v-for="item in argumentEntries" :key="item.key" class="approval-args__row">
          <span class="approval-args__key num">{{ item.key }}</span>
          <pre class="approval-args__val num">{{ item.display }}</pre>
        </div>
        <details class="approval-raw">
          <summary>查看原始 JSON 参数</summary>
          <pre class="approval-raw__pre num">{{ formattedJson }}</pre>
        </details>
      </div>
      <p v-else class="approval-empty">无参数调用</p>

      <div class="approval-card__actions">
        <UiButton
          variant="primary"
          size="sm"
          :loading="busy"
          :disabled="busy"
          @click="emit('decide', approval.approval_id, true)"
        >
          <AppIcon name="shield-check" :size="13" />
          批准执行
        </UiButton>
        <UiButton
          variant="ghost"
          size="sm"
          :disabled="busy"
          @click="emit('decide', approval.approval_id, false)"
        >
          拒绝
        </UiButton>
      </div>
    </template>
  </div>
</template>

<style scoped>
.approval-card {
  margin: 10px 0 12px;
  padding: 12px 14px;
  border: 1px solid var(--warning-border);
  border-left: 3px solid var(--warning);
  border-radius: var(--radius);
  background: var(--warning-soft);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.approval-card--approved {
  border-color: var(--success-border);
  border-left-color: var(--success);
  background: var(--success-soft);
}

.approval-card--rejected,
.approval-card--timeout {
  border-color: var(--rule-strong);
  border-left-color: var(--text-faint);
  background: var(--bg-subtle);
}

.approval-card__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.approval-card__title-wrap {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
}

.approval-card__icon {
  color: var(--warning);
  flex-shrink: 0;
}

.approval-card--approved .approval-card__icon {
  color: var(--success);
}

.approval-card--rejected .approval-card__icon,
.approval-card--timeout .approval-card__icon {
  color: var(--text-muted);
}

.approval-card__title {
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--text);
}

.approval-card__timer {
  font-size: var(--text-xs);
  color: var(--text-muted);
  white-space: nowrap;
}

.approval-card__meta {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font-size: var(--text-xs);
}

.approval-card__server {
  color: var(--text-secondary);
  font-weight: 500;
}

.approval-card__tool {
  padding: 1px 6px;
  border-radius: var(--radius-xs);
  background: var(--bg-paper);
  border: 1px solid var(--rule);
  color: var(--text);
  font-size: 11.5px;
}

.approval-args {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 8px 10px;
  border-radius: var(--radius-sm);
  background: var(--bg-paper);
  border: 1px solid var(--rule);
}

.approval-args__row {
  display: grid;
  grid-template-columns: minmax(90px, 140px) minmax(0, 1fr);
  gap: 8px;
  align-items: start;
  font-size: 12px;
}

.approval-args__key {
  color: var(--text-muted);
  word-break: break-word;
}

.approval-args__val {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  color: var(--text);
  font-size: 12px;
  line-height: 1.45;
  max-height: 140px;
  overflow-y: auto;
}

.approval-raw summary {
  cursor: pointer;
  font-size: 11.5px;
  color: var(--text-muted);
}

.approval-raw__pre {
  margin: 6px 0 0;
  padding: 8px;
  border-radius: var(--radius-xs);
  background: var(--code-bg);
  color: var(--text-secondary);
  font-size: 11.5px;
  overflow-x: auto;
  max-height: 180px;
}

.approval-empty {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.approval-card__actions {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 2px;
}
</style>
