<script setup lang="ts">
import { ref, watch } from 'vue'

import AppIcon from '@/components/AppIcon.vue'
import Modal from '@/components/Modal.vue'
import { importUrlFile } from '@/api/endpoints'
import type { FileItem } from '@/api/types'
import { errorMessage } from '@/utils/errors'

const props = defineProps<{
  open: boolean
  taskId?: string
  projectId?: string
}>()

const emit = defineEmits<{
  close: []
  imported: [file: FileItem]
}>()

const url = ref('')
const title = ref('')
const busy = ref(false)
const error = ref<string | null>(null)

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      url.value = ''
      title.value = ''
      error.value = null
    }
  },
)

async function submit(): Promise<void> {
  const cleanedUrl = url.value.trim()
  if (!cleanedUrl || busy.value) return
  if (!/^https?:\/\//i.test(cleanedUrl)) {
    error.value = '请输入以 http:// 或 https:// 开头的网页链接'
    return
  }

  busy.value = true
  error.value = null
  try {
    const file = await importUrlFile({
      url: cleanedUrl,
      title: title.value.trim() || undefined,
      task_id: props.taskId,
      project_id: props.projectId,
    })
    emit('imported', file)
    emit('close')
  } catch (err) {
    error.value = errorMessage(err)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Modal
    :open="open"
    title="从网页导入资料"
    width="500px"
    :dismissible="!busy"
    @close="emit('close')"
  >
    <form class="url-form" @submit.prevent="submit">
      <p class="url-form__desc">
        抓取公开网页正文并清洗为干净 Markdown（自动保留来源链接与抓取时间），随后可直接用于对话或建立知识库索引。
      </p>

      <label class="field">
        <span class="field__label">网页链接</span>
        <input
          v-model="url"
          type="url"
          class="input"
          placeholder="https://example.com/article"
          autofocus
          required
          :disabled="busy"
        />
      </label>

      <label class="field">
        <span class="field__label">资料标题（可选）</span>
        <input
          v-model="title"
          type="text"
          class="input"
          maxlength="200"
          placeholder="留空则自动提取网页标题"
          :disabled="busy"
        />
      </label>

      <div v-if="error" class="panel panel--error">
        <AppIcon name="alert" :size="15" />
        <p class="panel--error__desc">{{ error }}</p>
      </div>
    </form>

    <template #footer>
      <button type="button" class="btn btn--ghost" :disabled="busy" @click="emit('close')">
        取消
      </button>
      <button
        type="button"
        class="btn btn--primary"
        :disabled="busy || !url.trim()"
        @click="submit"
      >
        <span v-if="busy" class="spinner spinner--sm" />
        {{ busy ? '正在抓取并清洗正文…' : '抓取并导入' }}
      </button>
    </template>
  </Modal>
</template>

<style scoped>
.url-form {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.url-form__desc {
  margin: 0;
  font-size: var(--text-sm);
  line-height: 1.6;
  color: var(--text-secondary);
}

.field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.field__label {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--text-secondary);
}
</style>
