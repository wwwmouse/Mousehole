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
  <Modal :open="open" title="新建 Project" width="520px" :dismissible="!submitting" @close="emit('close')">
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
  font-family: var(--font-mono);
  font-size: 10.5px;
  font-weight: 500;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: var(--text-secondary);
  transition: color var(--dur-2) var(--ease-soft);
}

.field__hint {
  font-size: 10.5px;
  font-weight: 400;
  letter-spacing: 0.04em;
  text-transform: none;
  color: var(--text-faint);
}

.field:hover .field__label {
  color: var(--text);
}

.field:focus-within .field__label {
  color: var(--accent-hover);
}

/* stay on top of the global .input / .textarea primitives */
.field .input,
.field .textarea {
  border-color: var(--glass-border);
  border-radius: 10px;
  background: rgba(0, 0, 0, 0.32);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.03);
}

.field .input {
  height: 40px;
}

.field .textarea {
  min-height: 96px;
  line-height: 1.65;
}

.field .input:hover,
.field .textarea:hover {
  border-color: var(--border-strong);
}

.field .input:focus,
.field .textarea:focus {
  border-color: var(--accent-border);
  background: rgba(122, 162, 255, 0.06);
  box-shadow:
    0 0 0 3px rgba(79, 124, 255, 0.16),
    0 0 22px -6px rgba(34, 211, 238, 0.5);
}

.form-error {
  margin: 0;
  padding: 9px 12px;
  border: 1px solid rgba(251, 113, 133, 0.3);
  border-left: 2px solid var(--danger);
  border-radius: 10px;
  background: var(--danger-soft);
  color: var(--danger);
  font-size: 12px;
  line-height: 1.6;
  overflow-wrap: anywhere;
}

@media (prefers-reduced-motion: reduce) {
  .field__label {
    transition: none;
  }
}
</style>
