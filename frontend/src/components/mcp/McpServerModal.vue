<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import Modal from '@/components/Modal.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiField from '@/components/ui/UiField.vue'
import UiSelect, { type UiSelectOption } from '@/components/ui/UiSelect.vue'
import type {
  McpPreset,
  McpServer,
  McpServerCreatePayload,
  McpServerUpdatePayload,
  McpTransport,
} from '@/api/types'

interface KvRow {
  key: string
  value: string
  masked?: string
  isExisting?: boolean
  cleared?: boolean
}

const props = defineProps<{
  open: boolean
  editing: McpServer | null
  presets: McpPreset[]
  initialPreset?: McpPreset | null
  busy?: boolean
}>()

const emit = defineEmits<{
  close: []
  'save-create': [payload: McpServerCreatePayload, autoTest: boolean]
  'save-update': [serverId: string, payload: McpServerUpdatePayload, autoTest: boolean]
}>()

const name = ref('')
const description = ref('')
const transportOptions: UiSelectOption[] = [
  { value: 'streamable_http', label: 'Streamable HTTP（推荐）' },
  { value: 'stdio', label: '本地命令（stdio）' },
]

const transport = ref<McpTransport>('streamable_http')
const url = ref('')
const command = ref('')
const argsText = ref('')
const timeoutSeconds = ref(30)
const headers = ref<KvRow[]>([])
const envRows = ref<KvRow[]>([])
const activeHint = ref('')
const formError = ref<string | null>(null)

const isEditing = computed(() => Boolean(props.editing))

function applyPreset(preset: McpPreset): void {
  name.value = preset.id.startsWith('custom_') ? '' : preset.name
  description.value = preset.description
  transport.value = preset.transport
  url.value = preset.url ?? ''
  command.value = preset.command ?? ''
  argsText.value = preset.args.join(' ')
  timeoutSeconds.value = 30
  headers.value = preset.headers_template.map((k) => ({ key: k, value: '' }))
  envRows.value = preset.env_template.map((k) => ({ key: k, value: '' }))
  activeHint.value = preset.hint
  formError.value = null
}

function resetFromProps(): void {
  formError.value = null
  if (props.editing) {
    name.value = props.editing.name
    description.value = props.editing.description
    transport.value = props.editing.transport
    url.value = props.editing.url ?? ''
    command.value = props.editing.command ?? ''
    argsText.value = props.editing.args.join(' ')
    timeoutSeconds.value = props.editing.timeout_seconds
    headers.value = Object.entries(props.editing.headers_masked).map(([k, masked]) => ({
      key: k,
      value: '',
      masked,
      isExisting: true,
    }))
    envRows.value = Object.entries(props.editing.env_masked).map(([k, masked]) => ({
      key: k,
      value: '',
      masked,
      isExisting: true,
    }))
    activeHint.value = ''
    return
  }
  if (props.initialPreset) {
    applyPreset(props.initialPreset)
    return
  }
  name.value = ''
  description.value = ''
  transport.value = 'streamable_http'
  url.value = 'http://127.0.0.1:8080/mcp'
  command.value = ''
  argsText.value = ''
  timeoutSeconds.value = 30
  headers.value = []
  envRows.value = []
  activeHint.value = ''
}

watch(
  () => [props.open, props.editing?.id, props.initialPreset?.id],
  ([open]) => {
    if (open) resetFromProps()
  },
  { immediate: true },
)

function parseArgs(raw: string): string[] {
  const result: string[] = []
  const re = /"([^"]*)"|'([^']*)'|(\S+)/g
  let match: RegExpExecArray | null
  while ((match = re.exec(raw)) !== null) {
    result.push(match[1] ?? match[2] ?? match[3] ?? '')
  }
  return result.filter((item) => item.length > 0)
}

function addHeaderRow(): void {
  headers.value.push({ key: '', value: '' })
}

function removeHeaderRow(index: number): void {
  const row = headers.value[index]
  if (!row) return
  if (row.isExisting) {
    row.cleared = !row.cleared
    row.value = ''
  } else {
    headers.value.splice(index, 1)
  }
}

function addEnvRow(): void {
  envRows.value.push({ key: '', value: '' })
}

function removeEnvRow(index: number): void {
  const row = envRows.value[index]
  if (!row) return
  if (row.isExisting) {
    row.cleared = !row.cleared
    row.value = ''
  } else {
    envRows.value.splice(index, 1)
  }
}

function buildKvMaps(rows: KvRow[]): { incoming: Record<string, string>; clear: string[] } {
  const incoming: Record<string, string> = {}
  const clear: string[] = []
  for (const row of rows) {
    const key = row.key.trim()
    if (!key) continue
    if (row.cleared) {
      clear.push(key)
      continue
    }
    const val = row.value.trim()
    if (val) incoming[key] = val
  }
  return { incoming, clear }
}

function submit(autoTest: boolean): void {
  formError.value = null
  const trimmedName = name.value.trim()
  if (!trimmedName) {
    formError.value = '请填写连接器名称'
    return
  }
  if (transport.value === 'streamable_http') {
    const cleanedUrl = url.value.trim()
    if (!cleanedUrl || !/^https?:\/\/\S+$/i.test(cleanedUrl)) {
      formError.value = '请填写合法的 http:// 或 https:// 端点 URL'
      return
    }
  } else if (!command.value.trim()) {
    formError.value = '请填写 stdio 启动命令（如 uvx / npx / python）'
    return
  }
  const timeout = Math.min(300, Math.max(3, Number(timeoutSeconds.value) || 30))

  if (props.editing) {
    const h = buildKvMaps(headers.value)
    const e = buildKvMaps(envRows.value)
    const payload: McpServerUpdatePayload = {
      name: trimmedName,
      description: description.value.trim(),
      transport: transport.value,
      timeout_seconds: timeout,
      ...(transport.value === 'streamable_http'
        ? {
            url: url.value.trim(),
            headers: h.incoming,
            clear_headers: h.clear,
          }
        : {
            command: command.value.trim(),
            args: parseArgs(argsText.value),
            env: e.incoming,
            clear_env: e.clear,
          }),
    }
    emit('save-update', props.editing.id, payload, autoTest)
    return
  }

  const h = buildKvMaps(headers.value)
  const e = buildKvMaps(envRows.value)
  const payload: McpServerCreatePayload = {
    name: trimmedName,
    description: description.value.trim(),
    transport: transport.value,
    enabled: true,
    timeout_seconds: timeout,
    ...(transport.value === 'streamable_http'
      ? { url: url.value.trim(), headers: h.incoming }
      : { command: command.value.trim(), args: parseArgs(argsText.value), env: e.incoming }),
  }
  emit('save-create', payload, autoTest)
}
</script>

<template>
  <Modal
    :open="open"
    :title="isEditing ? '编辑 MCP 连接器' : '添加 MCP 连接器'"
    :dismissible="!busy"
    width="620px"
    @close="emit('close')"
  >
    <div class="mcp-form">
      <div v-if="!isEditing && presets.length" class="preset-strip">
        <span class="preset-strip__label">快速模板</span>
        <div class="preset-strip__list">
          <button
            v-for="preset in presets"
            :key="preset.id"
            type="button"
            class="preset-chip"
            @click="applyPreset(preset)"
          >
            {{ preset.name }}
          </button>
        </div>
      </div>

      <p v-if="activeHint" class="mcp-hint">
        <AppIcon name="info" :size="14" />
        <span>{{ activeHint }}</span>
      </p>

      <div class="mcp-grid">
        <UiField label="连接器名称">
          <input
            v-model="name"
            type="text"
            class="input"
            placeholder="例如：Tavily 搜索 / 本地 SQLite"
            maxlength="80"
          />
        </UiField>

        <UiField label="传输协议">
          <UiSelect
            :model-value="transport"
            :options="transportOptions"
            aria-label="传输协议"
            @update:model-value="transport = $event as McpTransport"
          />
        </UiField>
      </div>

      <UiField label="说明（可选）">
        <input
          v-model="description"
          type="text"
          class="input"
          placeholder="简单描述此连接器提供什么能力"
          maxlength="300"
        />
      </UiField>

      <template v-if="transport === 'streamable_http'">
        <UiField
          label="服务 URL"
          hint="支持 http/https；Docker 部署访问宿主机服务请用 http://host.docker.internal:<端口>/mcp"
        >
          <input
            v-model="url"
            type="text"
            class="input num"
            placeholder="http://127.0.0.1:8080/mcp"
          />
        </UiField>

        <div class="kv-section">
          <div class="kv-section__head">
            <span class="kv-section__label">请求头（Headers）</span>
            <button type="button" class="btn btn--ghost btn--sm" @click="addHeaderRow">
              <AppIcon name="plus" :size="12" />
              添加
            </button>
          </div>
          <p v-if="!headers.length" class="kv-empty">无自定义请求头；如需 Bearer Token 请点击添加。</p>
          <div v-else class="kv-list">
            <div
              v-for="(row, idx) in headers"
              :key="`h-${idx}`"
              class="kv-row"
              :class="{ 'kv-row--cleared': row.cleared }"
            >
              <input
                v-model="row.key"
                type="text"
                class="input num"
                placeholder="Authorization"
                :disabled="row.isExisting"
              />
              <input
                v-model="row.value"
                type="password"
                class="input num"
                :placeholder="row.cleared ? '保存时将清除' : row.masked ? `已存：${row.masked}（留空保持）` : '值…'"
                :disabled="row.cleared"
                autocomplete="off"
              />
              <button
                type="button"
                class="btn btn--ghost btn--sm kv-row__del"
                :title="row.cleared ? '撤销清除' : row.isExisting ? '标记清除' : '移除'"
                @click="removeHeaderRow(idx)"
              >
                <AppIcon :name="row.cleared ? 'rotate-ccw' : 'trash'" :size="13" />
              </button>
            </div>
          </div>
        </div>
      </template>

      <template v-else>
        <p class="mcp-hint mcp-hint--warn">
          <AppIcon name="alert" :size="14" />
          <span>stdio 模式将在运行 backend 的环境中启动子进程。如使用 Docker 精简镜像，建议改用 Streamable HTTP 接入宿主机服务。</span>
        </p>
        <div class="mcp-grid">
          <UiField label="启动命令">
            <input v-model="command" type="text" class="input num" placeholder="uvx 或 npx 或 python" />
          </UiField>
          <UiField label="参数（空格分隔）">
            <input v-model="argsText" type="text" class="input num" placeholder="mcp-server-fetch" />
          </UiField>
        </div>

        <div class="kv-section">
          <div class="kv-section__head">
            <span class="kv-section__label">环境变量（Env）</span>
            <button type="button" class="btn btn--ghost btn--sm" @click="addEnvRow">
              <AppIcon name="plus" :size="12" />
              添加
            </button>
          </div>
          <p v-if="!envRows.length" class="kv-empty">可选：注入子进程所需的 API Key 等环境变量，仅存本机。</p>
          <div v-else class="kv-list">
            <div
              v-for="(row, idx) in envRows"
              :key="`e-${idx}`"
              class="kv-row"
              :class="{ 'kv-row--cleared': row.cleared }"
            >
              <input
                v-model="row.key"
                type="text"
                class="input num"
                placeholder="API_KEY"
                :disabled="row.isExisting"
              />
              <input
                v-model="row.value"
                type="password"
                class="input num"
                :placeholder="row.cleared ? '保存时将清除' : row.masked ? `已存：${row.masked}（留空保持）` : '值…'"
                :disabled="row.cleared"
                autocomplete="off"
              />
              <button
                type="button"
                class="btn btn--ghost btn--sm kv-row__del"
                :title="row.cleared ? '撤销清除' : row.isExisting ? '标记清除' : '移除'"
                @click="removeEnvRow(idx)"
              >
                <AppIcon :name="row.cleared ? 'rotate-ccw' : 'trash'" :size="13" />
              </button>
            </div>
          </div>
        </div>
      </template>

      <UiField label="单次工具调用超时（秒）" hint="范围 3 ~ 300，默认 30 秒">
        <input
          v-model.number="timeoutSeconds"
          type="number"
          min="3"
          max="300"
          class="input num timeout-input"
        />
      </UiField>

      <p v-if="formError" class="mcp-error">{{ formError }}</p>
    </div>

    <template #footer>
      <UiButton variant="ghost" size="sm" :disabled="busy" @click="emit('close')">取消</UiButton>
      <UiButton variant="secondary" size="sm" :disabled="busy" @click="submit(false)">
        仅保存
      </UiButton>
      <UiButton variant="primary" size="sm" :loading="busy" :disabled="busy" @click="submit(true)">
        保存并测试连接
      </UiButton>
    </template>
  </Modal>
</template>

<style scoped>
.mcp-form {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.preset-strip {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.preset-strip__label {
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.preset-strip__list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.preset-chip {
  padding: 4px 10px;
  border: 1px solid var(--rule-strong);
  border-radius: var(--radius-pill);
  background: var(--bg-subtle);
  color: var(--text-secondary);
  font-size: 12px;
  cursor: pointer;
  transition: border-color var(--dur-1) var(--ease-soft), background-color var(--dur-1) var(--ease-soft);
}

.preset-chip:hover {
  border-color: var(--accent-border);
  background: var(--accent-soft);
  color: var(--accent);
}

.mcp-hint {
  margin: 0;
  padding: 8px 10px;
  display: flex;
  align-items: flex-start;
  gap: 8px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--rule);
  background: var(--bg-subtle);
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1.5;
}

.mcp-hint--warn {
  border-color: var(--warning-border);
  background: var(--warning-soft);
  color: var(--text);
}

.mcp-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.kv-section {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px 12px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--bg-subtle);
}

.kv-section__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.kv-section__label {
  font-size: var(--text-xs);
  font-weight: 500;
  color: var(--text-secondary);
}

.kv-empty {
  margin: 0;
  font-size: 12px;
  color: var(--text-faint);
}

.kv-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.kv-row {
  display: grid;
  grid-template-columns: 160px minmax(0, 1fr) auto;
  gap: 8px;
  align-items: center;
}

.kv-row--cleared {
  opacity: 0.55;
}

.kv-row__del {
  padding: 6px;
}

.timeout-input {
  max-width: 140px;
}

.mcp-error {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--danger);
}
</style>
