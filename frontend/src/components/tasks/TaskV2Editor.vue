<script setup lang="ts">
import { nextTick, onMounted, reactive, ref } from 'vue'
import { Button } from 'ant-design-vue'
import BaseDatePicker from '@/components/common/BaseDatePicker.vue'
import BaseSelect from '@/components/common/BaseSelect.vue'
import { canWriteF3 } from '@/config/api'
import { useFormSubmission, validateFormName } from '@/composables/useFormSubmission'
import type { CategoryOption } from '@/types/planning'
import type { TaskEditV2, TaskResourceV2 } from '@/types/taskV2'
import { useTaskV2Store } from '@/stores/taskV2'
import { workspaceError } from '@/stores/versionedWorkspace'

const props = defineProps<{ task: TaskResourceV2; categories?: CategoryOption[] }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const store = useTaskV2Store()
const base = ref(props.task.revision)
const original = {
  title: props.task.title, priority: props.task.priority, description: props.task.description ?? '',
  note: props.task.note ?? '', due: props.task.due ?? '', scheduled_date: props.task.scheduled_date ?? '',
  category_id: props.task.category_id ?? '',
}
const draft = reactive({ ...original })
const error = ref('')
const latest = ref<TaskResourceV2>()
const blocked = ref(false)
const { busy, run } = useFormSubmission(() => props.task.id)
const titleField = ref<HTMLInputElement>()
onMounted(() => { void nextTick(() => titleField.value?.focus()) })

async function save() {
  if (!canWriteF3 || busy.value || blocked.value) return
  const invalidTitle = validateFormName(draft.title, '任务标题')
  if (invalidTitle) { error.value = invalidTitle; return }
  await run(async (isCurrent) => {
    error.value = ''
    try {
      const changes = Object.entries(draft).filter(([key, value]) => value !== original[key as keyof typeof original])
      if (!changes.length) { emit('close'); return }
      const body: TaskEditV2 = {
        ...Object.fromEntries(changes.map(([key, value]) => [key, value || null])),
        expected_revision: base.value,
      }
      const result = await store.edit(props.task.id, body)
      if (!isCurrent()) return
      if (result.kind === 'confirmed') { emit('saved'); emit('close'); return }
      error.value = workspaceError(result.error)
      if (result.kind === 'unconfirmed') {
        blocked.value = true
        latest.value = result.observed
        if (result.reason === 'conflict') error.value = '任务已被更新。草稿已保留，请核对最新版本。'
      }
    } catch (failure) { if (isCurrent()) error.value = workspaceError(failure) }
  })
}

async function review() {
  try { latest.value = await store.detail(props.task.id) }
  catch (failure) { error.value = workspaceError(failure) }
}

function confirmRevision() {
  if (!latest.value) return
  base.value = latest.value.revision
  blocked.value = false
  latest.value = undefined
  error.value = ''
}
</script>

<template>
  <form v-if="canWriteF3" class="editor" @submit.prevent="save">
    <label class="editor__wide">任务标题 <input ref="titleField" v-model="draft.title" class="form-input" required maxlength="40" /></label>
    <BaseDatePicker v-model="draft.scheduled_date" label="计划执行日" />
    <BaseDatePicker v-model="draft.due" label="截止日" />
    <BaseSelect show-label v-model="draft.priority" label="优先级" :options="[
      { value: 'low', label: '低' }, { value: 'medium', label: '中' }, { value: 'high', label: '高' },
    ]" />
    <BaseSelect show-label v-model="draft.category_id" label="分类" :disabled="!categories" :options="[
        { value: '', label: '无分类' },
        ...(draft.category_id && !categories?.some(item => item.id === draft.category_id) ? [{ value: draft.category_id, label: '原分类' }] : []),
        ...(categories ?? []).map(item => ({ value: item.id, label: item.name })),
      ]" />
    <label>描述 <textarea v-model="draft.description" class="form-input" rows="1" maxlength="60" /></label>
    <label>备注 <textarea v-model="draft.note" class="form-input" rows="1" maxlength="60" /></label>
    <p class="editor__wide editor__note">计划执行日与已存在的日程安排分别保存。</p>
    <p v-if="error" class="editor__wide editor__error" role="alert">{{ error }}</p>
    <template v-if="blocked">
      <dl v-if="latest" class="editor__wide">
        <dt>服务端标题</dt><dd>{{ latest.title }}</dd>
        <dt>优先级</dt><dd>{{ latest.priority }}</dd>
        <dt>描述</dt><dd>{{ latest.description ?? '—' }}</dd>
        <dt>备注</dt><dd>{{ latest.note ?? '—' }}</dd>
        <dt>计划执行日／截止日</dt><dd>{{ latest.scheduled_date ?? '—' }}／{{ latest.due ?? '—' }}</dd>
        <dt>分类</dt><dd>{{ categories?.find(item => item.id === latest?.category_id)?.name ?? (latest.category_id ? '原分类' : '无分类') }}</dd>
      </dl>
      <Button v-if="latest" class="editor__wide" @click="confirmRevision">用当前草稿继续编辑</Button>
      <Button v-else class="editor__wide" @click="review">读取最新版本</Button>
    </template>
    <div class="editor__wide editor__actions">
      <Button :disabled="busy" @click="emit('close')">取消编辑</Button>
      <Button html-type="submit" type="primary" :disabled="busy || blocked">保存任务</Button>
    </div>
  </form>
</template>

<style scoped>
.editor, label { display: grid; gap: .35rem; }
.editor { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.editor__wide { grid-column: 1 / -1; }
.editor__note { color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.editor__error { color: var(--color-danger-deep); }
.editor__actions { display: flex; justify-content: flex-end; gap: 8px; padding-top: 12px; border-top: 1px solid var(--color-line); }
input, textarea { width: 100%; min-width: 0; }
textarea { min-height: 40px; resize: vertical; }
@media (max-width: 500px) { .editor { grid-template-columns: minmax(0, 1fr); } }
</style>
