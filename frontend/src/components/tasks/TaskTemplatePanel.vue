<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import SectionCard from '@/components/common/SectionCard.vue'
import BaseDatePicker from '@/components/common/BaseDatePicker.vue'
import BaseSelect from '@/components/common/BaseSelect.vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import { canWriteF3 } from '@/config/api'
import { isOrderedFormDateRange, useFormSubmission, validateFormName } from '@/composables/useFormSubmission'
import { useVersionedWorkspace, useWorkspaceQuery, workspaceError } from '@/stores/versionedWorkspace'
import type { TemplateEdit, TemplateResource } from '@/types/recurrence'
import { isValidDateString, businessDate } from '@/utils/date'

const workspace = useVersionedWorkspace()
const props = defineProps<{ directlyOpen?: boolean }>()
const expanded = ref(Boolean(props.directlyOpen))
const id = ref('')
const catalog = useWorkspaceQuery(() => expanded.value ? 'catalog' : '', workspace.templates)
const template = useWorkspaceQuery(() => id.value, () => workspace.template(id.value))
const occurrences = useWorkspaceQuery(() => id.value, () => workspace.occurrences(id.value))
const rows = computed(() => occurrences.data.value?.filter(item => item.deleted_at == null))
const frequencyLabels = { daily: '每天', weekly: '每周', monthly: '每月', yearly: '每年' }
const stateLabels = { active: '运行中', paused: '已暂停', archived: '已归档' }
const { busy, run } = useFormSubmission(() => id.value)
const status = ref('')
const error = ref('')
const review = ref(false)
const expiredGeneration = ref(false)
const editing = ref<TemplateResource>()
const occurrence = ref('')
const draft = reactive({
  scope: 'future' as TemplateEdit['scope'], title: '', frequency: 'daily' as TemplateResource['frequency'],
  anchor: '', end: '', boundary: '',
})
const start = ref(businessDate())
const end = ref(businessDate())
watch(id, () => {
  editing.value = undefined
  status.value = ''
  error.value = ''
  review.value = false
  expiredGeneration.value = false
})

function beginEdit() {
  const row = template.data.value
  if (!canWriteF3 || !row) return
  editing.value = row
  review.value = false
  draft.scope = 'future'
  draft.boundary = ''
  draft.title = row.title
  draft.frequency = row.frequency
  draft.anchor = row.anchor_date
  draft.end = row.end_date ?? ''
}

function selectBoundary() {
  const item = rows.value?.find(row => row.task_id === draft.boundary)
  if (draft.scope === 'current' && item) draft.title = item.title
}

async function save(body: TemplateEdit) {
  if (!canWriteF3 || !id.value || busy.value || review.value) return
  await run(async (isCurrent) => {
    status.value = ''
    error.value = ''
    try {
      const result = await workspace.editTemplate(id.value, body)
      if (!isCurrent()) return
      if (result.kind === 'confirmed') {
        editing.value = undefined
        status.value = 'template' in result.value
          ? `已更新 ${result.value.modified_count} 条执行，保留 ${result.value.preserved_count} 条。`
          : `模板${stateLabels[result.value.state]}。`
      } else {
        error.value = workspaceError(result.error)
        if (result.kind === 'unconfirmed') {
          review.value = true
          status.value = '已保留输入，请核对当前模板与执行记录。'
        }
      }
    } catch (failure) { if (isCurrent()) error.value = workspaceError(failure) }
  })
}

function saveDraft() {
  const current = editing.value
  if (!current) return
  const invalidTitle = validateFormName(draft.title, '周期标题')
  if (invalidTitle) { error.value = invalidTitle; return }
  const selected = rows.value?.find(row => row.task_id === draft.boundary)
  if (draft.scope !== 'future' && !selected) { error.value = '请选择执行。'; return }
  if (draft.scope !== 'current' && !isValidDateString(draft.anchor)) { error.value = '请选择锚点日期。'; return }
  if (draft.scope === 'current' && selected) {
    void save({
      scope: draft.scope, expected_revision: current.revision, boundary_task_id: selected.task_id,
      expected_task_revision: selected.revision, title: draft.title,
    })
  } else {
    void save({
      scope: draft.scope, expected_revision: current.revision,
      ...(draft.scope === 'current_and_generated_unfinished' ? { boundary_task_id: selected?.task_id } : {}),
      title: draft.title, frequency: draft.frequency, anchor_date: draft.anchor, end_date: draft.end || null,
    })
  }
}

async function generate() {
  if (!canWriteF3 || busy.value || review.value || expiredGeneration.value || template.data.value?.state !== 'active') return
  if (!isOrderedFormDateRange(start.value, end.value)) {
    error.value = '请选择有效日期，且生成止日不能早于起日。'
    return
  }
  await run(async (isCurrent) => {
    status.value = ''
    error.value = ''
    try {
      const result = await workspace.generateOccurrences(id.value, { start_date: start.value, end_date: end.value })
      if (!isCurrent()) return
      if (result.kind === 'confirmed') status.value = `本次生成 ${result.value.created_task_ids.length} 条执行。`
      else {
        error.value = workspaceError(result.error)
        if (result.kind === 'unconfirmed') {
          expiredGeneration.value = Boolean(result.expired)
          status.value = '原提交尚未确认，已保留生成日期，请核对执行列表。'
        }
      }
    } catch (failure) { if (isCurrent()) error.value = workspaceError(failure) }
  })
}

async function acknowledgeExpiry() {
  if (!expiredGeneration.value) return
  await run(async (isCurrent) => {
    try {
      if (!await workspace.acknowledgeOccurrenceExpiry(id.value) || !isCurrent()) return
      expiredGeneration.value = false
      status.value = ''
      error.value = ''
    } catch (failure) { if (isCurrent()) error.value = workspaceError(failure) }
  })
}
</script>

<template>
  <SectionCard title="周期任务">
    <button v-if="!expanded" type="button" @click="expanded = true">查看周期模板</button>
    <DataLoadNotice v-else-if="!catalog.data.value" :error="catalog.error.value" loading-text="正在读取周期模板"
      @retry="catalog.retry()" />
    <p v-else-if="!catalog.data.value.length">暂无周期模板。</p>
    <BaseSelect v-else show-label v-model="id" label="周期模板" :disabled="busy" :options="[
        { value: '', label: '请选择模板' }, ...catalog.data.value.map(row => ({ value: row.id, label: row.title })),
      ]" />
    <template v-if="id">
      <DataLoadNotice v-if="!template.data.value" :error="template.error.value" loading-text="正在读取模板详情"
        @retry="template.retry()" />
      <template v-else>
        <p>{{ stateLabels[template.data.value.state] }} · {{ frequencyLabels[template.data.value.frequency] }} · 锚点 {{ template.data.value.anchor_date }}</p>
        <div v-if="canWriteF3 && template.data.value.state !== 'archived'" class="template-controls">
          <button type="button" :disabled="busy || review" @click="beginEdit">编辑周期规则</button>
          <button type="button" :disabled="busy || review" @click="save({
            scope: 'future', expected_revision: template.data.value.revision,
            state: template.data.value.state === 'active' ? 'paused' : 'active',
          })">{{ template.data.value.state === 'active' ? '暂停模板' : '恢复模板' }}</button>
        </div>
        <form v-if="canWriteF3 && editing" class="template-form" @submit.prevent="saveDraft">
          <BaseSelect show-label v-model="draft.scope" label="修改范围" :options="[
              { value: 'future', label: '仅影响未来' },
              { value: 'current_and_generated_unfinished', label: '从指定执行起同步可编辑的未来执行' },
              { value: 'current', label: '只修改这一次' },
            ]" @update:model-value="draft.title = editing.title; selectBoundary()" />
          <BaseSelect v-if="draft.scope !== 'future'" show-label v-model="draft.boundary" label="指定执行" required :options="[
              { value: '', label: '请选择执行' },
              ...(rows ?? []).map(item => ({ value: item.task_id, label: `${item.scheduled_date ?? '未排日期'} · ${item.title}` })),
            ]" @update:model-value="selectBoundary" />
          <label>周期标题 <input v-model="draft.title" required maxlength="40" /></label>
          <template v-if="draft.scope !== 'current'">
            <BaseSelect show-label v-model="draft.frequency" label="频率" :options="Object.entries(frequencyLabels).map(([value, label]) => ({ value, label }))" />
            <BaseDatePicker v-model="draft.anchor" label="锚点日期" required />
            <BaseDatePicker v-model="draft.end" label="截止生成日" />
          </template>
          <button type="submit" :disabled="busy || review">保存周期规则</button>
          <button type="button" :disabled="busy" @click="editing = undefined">取消编辑</button>
        </form>
        <button v-if="review && template.data.value" type="button" @click="
          review = false; if (editing) editing = template.data.value
        ">核对后使用最新版本</button>
        <form v-if="canWriteF3 && template.data.value.state === 'active'" class="template-controls" @submit.prevent="generate">
          <BaseDatePicker v-model="start" label="生成起日" required />
          <BaseDatePicker v-model="end" label="生成止日" required :min="start" />
          <button type="submit" :disabled="busy || review || expiredGeneration">生成该模板的执行</button>
          <button v-if="expiredGeneration" type="button" :disabled="busy" @click="acknowledgeExpiry">已核对，结束原提交</button>
        </form>
      </template>
      <DataLoadNotice v-if="!rows" :error="occurrences.error.value" loading-text="正在读取周期执行"
        @retry="occurrences.retry()" />
      <p v-else-if="!rows.length">暂无周期执行。</p>
      <ul v-else aria-label="周期执行">
        <li v-for="item in rows" :key="item.task_id" :data-slot="item.slot_key">
          <RouterLink :to="{ name: 'task-detail', params: { id: item.task_id } }">{{ item.title }}</RouterLink>
          · {{ item.scheduled_date ?? '未排日期' }}
          <span v-if="item.outcome === 'completed'"> · 已完成</span>
          <span v-if="item.instance_overridden"> · 已单独修改</span>
        </li>
      </ul>
    </template>
    <p v-if="status" role="status">{{ status }}</p>
    <p v-if="error" role="alert">{{ error }}</p>
  </SectionCard>
</template>

<style scoped>
.template-controls { display: flex; flex-wrap: wrap; gap: .5rem; margin-block: .75rem; align-items: end; }
.template-form, label { display: grid; gap: .35rem; }
input { min-width: 0; max-width: 100%; }
li { overflow-wrap: anywhere; }
</style>
