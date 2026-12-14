<script setup lang="ts">
import { reactive, ref, watch } from 'vue'

import Modal from '@/components/Modal.vue'
import { createProject } from '@/api/endpoints'
import type { Project } from '@/api/types'
import { useAppStore } from '@/stores/app'
import { errorMessage } from '@/utils/errors'

const props = defineProps<{ open: boolean }>()

const emit = defineEmits<{ close: []; created: [project: Project] }>()

const app = useAppStore()

const form = reactive({ name: '', description: '' })
const submitting = ref(false)
const formError = ref<string | null>(null)

watch(
  () => props.open,
  (open) => {
    if (open) {
      form.name = ''
      form.description = ''
      formError.value = null
      submitting.value = false
    }
  },
)

async function submit(): Promise<void> {
  const name = form.name.trim()
  if (!name) {
    formError.value = '请填写项目名称'
    return
  }
  submitting.value = true
  formError.value = null
  try {
    const project = await createProject({
      workspace_id: app.currentWorkspace?.id,
      name,
      description: form.description.trim() ? form.description.trim() : null,
    })
    app.notify('success', `项目「${project.name}」已创建`)
    emit('created', project)
  } catch (error) {
    formError.value = errorMessage(error)
    app.notifyError(error)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <Modal :open="open" title="新建项目" width="520px" :dismissible="!submitting" @close="emit('close')">
    <form class="form" @submit.prevent="submit">
      <label class="field">
        <span class="field__label">项目名称</span>
        <input
          v-model="form.name"
          class="input"
          type="text"
          maxlength="200"
          placeholder="例如：Agent Learning"
          autofocus
        />
      </label>
      <label class="field">
        <span class="field__label">描述 <span class="field__hint">（可选）</span></span>
        <textarea
          v-model="form.description"
          class="textarea"
          rows="4"
          maxlength="4000"
          placeholder="这个项目要长期跟进什么？"
        />
      </label>
      <p v-if="formError" class="form-error">{{ formError }}</p>
    </form>

    <template #footer>
      <button type="button" class="btn btn--ghost" :disabled="submitting" @click="emit('close')">取消</button>
      <button type="button" class="btn btn--primary" :disabled="submitting" @click="submit">
        <span v-if="submitting" class="spinner spinner--sm" aria-hidden="true" />
        {{ submitting ? '创建中…' : '创建项目' }}
      </button>
    </template>
  </Modal>
</template>
<style scoped>
.form {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.field__label {
  display: inline-flex;
  align-items: baseline;
  gap: 6px;
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--text-secondary);
  transition: color var(--dur-1) var(--ease-soft);
}

.field__hint {
  font-size: var(--text-xs);
  font-weight: 400;
  color: var(--text-muted);
}

.field:focus-within .field__label {
  color: var(--accent);
}

.field .input {
  height: 40px;
}

.field .textarea {
  min-height: 96px;
  line-height: 1.65;
}

.form-error {
  margin: 0;
  padding: 9px 12px;
  border: 1px solid var(--danger-border);
  border-left: 3px solid var(--danger);
  border-radius: var(--radius-sm);
  background: var(--danger-soft);
  color: var(--danger);
  font-size: var(--text-xs);
  line-height: 1.6;
  overflow-wrap: anywhere;
}
</style>
