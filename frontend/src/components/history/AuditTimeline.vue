<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import SectionCard from '@/components/common/SectionCard.vue'
import BaseDatePicker from '@/components/common/BaseDatePicker.vue'
import BaseSelect from '@/components/common/BaseSelect.vue'
import { useFormFieldFeedback } from '@/composables/useFormFieldFeedback'
import { useAuthStore } from '@/stores/auth'
import { useLiveHistoryStore } from '@/stores/liveHistory'
import { useWorkspaceQuery } from '@/stores/versionedWorkspace'
import type { HistoryEventResource } from '@/types/historyV14'
import { addDays, formatBusinessTimestamp, isValidDateString, businessDate } from '@/utils/date'

const emit = defineEmits<{ progress: [kind: 'goals' | 'plans', id: string] }>()
const auth = useAuthStore()
const history = useLiveHistoryStore()
const initial = () => ({ start: addDays(businessDate(), -6), end: businessDate(), subject: '', event: '' })
const draft = reactive(initial())
const applied = ref(initial())
const cursors = ref<(string | undefined)[]>([undefined])
const feedback = useFormFieldFeedback<'start' | 'end'>()
const { id, errors } = feedback
const errorId = id('start') + '-error'
const dateError = '请选择有效日期，且起日不晚于止日。'
const key = computed(() => JSON.stringify([applied.value, cursors.value.at(-1)]))
const page = useWorkspaceQuery(() => key.value, () => {
  const { start, end, subject, event } = applied.value
  return history.events(start, end, { subject_kind: subject || undefined, event_type: event || undefined,
    cursor: cursors.value.at(-1), limit: 25 })
})
const events = computed(() => page.data.value?.items.filter((item, index, rows) =>
  rows.findIndex(row => row.event_id === item.event_id) === index))
const subjects: Record<string, string> = {
  task: '任务', goal: '目标', project_plan: '长期计划', phase: '阶段', milestone: '里程碑',
  habit: '习惯', legacy_plan: '每日独立日程', arrangement: '安排', relation: '关联', task_template: '周期模板',
}
const verbs: Record<string, string> = {
  create: '创建', edit: '修改', update: '修改', confirm: '确认完成', complete: '完成', reopen: '重开',
  link: '建立关联', unlink: '解除关联', start: '开始', hold: '暂停', pause: '暂停', skip: '跳过',
  'restore-skip': '恢复跳过', resume: '继续', archive: '归档', 'soft-delete': '移入回收站',
  delete: '移入回收站', restore: '从回收站恢复', 'restore-from-trash': '从回收站恢复',
  purge: '最终回收', baseline: '迁移基线', observe: '迁移观察', evaluate: '评估完成条件',
  snooze: '稍后提醒', decline: '暂不完成', checkin: '打卡', cancel: '取消打卡',
}
const fields: Record<string, string> = {
  title: '标题', name: '名称', life: '生命周期', outcome: '结果', confirmation: '确认状态',
  status: '状态', scheduled_date: '计划执行日', arrangement_date: '安排日', due: '截止日',
  plan_date: '旧日程日', time: '时刻', task_id: '任务 ID', plan_id: '计划 ID', phase_id: '阶段 ID',
  goal_id: '目标 ID', habit_id: '习惯 ID', plan_name: '计划名称', phase_name: '阶段名称',
}
const actor = { system: '系统', user: '用户', migration: '迁移' }

function description(row: HistoryEventResource) {
  if (row.event_type === 'relation.update') return '调整关联'
  return verbs[row.event_type.split('.').at(-1) ?? ''] ?? row.event_type
}
function context(data: Record<string, unknown> | null) {
  if (!data) return []
  return Object.entries(fields).flatMap(([field, label]) => {
    const value = data[field]
    if (typeof value === 'string') return [{ label, value }]
    if (value === null) return [{ label, value: '未记录' }]
    return []
  })
}

function apply() {
  const invalidStart = feedback.isInputInvalid('start') || !isValidDateString(draft.start)
  const invalidEnd = feedback.isInputInvalid('end') || !isValidDateString(draft.end) || (!invalidStart && draft.start > draft.end)
  if (invalidStart || invalidEnd) {
    feedback.show({ ...(invalidStart && { start: dateError }), ...(invalidEnd && { end: dateError }) })
    return
  }
  feedback.reset()
  applied.value = { ...draft }
  cursors.value = [undefined]
}
watch(() => auth.sessionId, () => {
  Object.assign(draft, initial())
  applied.value = initial()
  cursors.value = [undefined]
  feedback.reset()
}, { flush: 'sync' })
</script>

<template>
  <SectionCard title="审计时间线" class="audit">
    <p class="audit__intro">仅显示已记录的事件。迁移观察不能还原当时的操作。</p>
    <form class="filters" @submit.prevent="apply">
      <BaseDatePicker :id="id('start')" v-model="draft.start" label="审计起日" required :invalid="Boolean(errors.start)"
        :described-by="errors.start ? errorId : undefined" @input-validity="feedback.inputValidity('start', $event)" />
      <BaseDatePicker :id="id('end')" v-model="draft.end" label="审计止日" required :invalid="Boolean(errors.end)"
        :described-by="errors.end ? errorId : undefined" @input-validity="feedback.inputValidity('end', $event)" />
      <BaseSelect show-label v-model="draft.subject" label="实体类型" :options="[
        { value: '', label: '全部实体' }, ...Object.entries(subjects).map(([value, label]) => ({ value, label })),
      ]" />
      <BaseSelect show-label v-model="draft.event" label="事件类型" :options="[
        { value: '', label: '全部事件' }, { value: 'entity.purge', label: '最终回收' }, { value: 'task.complete', label: '任务完成' },
        { value: 'relation.link', label: '建立关联' }, { value: 'relation.unlink', label: '解除关联' }, { value: 'migration.baseline', label: '迁移基线' },
      ]" />
      <button type="submit" class="audit__query">查询审计事件</button>
    </form>
    <p v-if="errors.start || errors.end" :id="errorId" role="alert">{{ dateError }}</p>
    <DataLoadNotice v-if="!events" :error="page.error.value" loading-text="正在读取审计事件" @retry="page.retry()" />
    <p v-else-if="!events.length" class="audit__empty">该区间未找到已记录事件。</p>
    <ol v-else class="audit__list" aria-label="审计事件">
      <li v-for="row in events" :key="row.event_id" :data-event-id="row.event_id">
        <strong>{{ subjects[row.subject_kind] ?? row.subject_kind }} · {{ description(row) }}</strong>
        <p>{{ formatBusinessTimestamp(row.recorded_at) }} · 业务日 {{ row.business_date }} · {{ actor[row.actor_kind] }}</p>
        <p>实体 ID {{ row.subject_key }}</p>
        <p v-if="row.knowledge !== 'recorded'">{{ row.knowledge === 'observed' ? '只能确认观察到的状态' : '原始操作未知' }}</p>
        <details v-if="context(row.before).length || context(row.after).length">
          <summary>事件上下文</summary>
          <p v-if="context(row.before).length">变更前：{{ context(row.before).map(item => item.label + ' ' + item.value).join(' · ') }}</p>
          <p v-if="context(row.after).length">变更后：{{ context(row.after).map(item => item.label + ' ' + item.value).join(' · ') }}</p>
        </details>
        <button v-if="row.subject_kind === 'goal' || row.subject_kind === 'project_plan'" type="button"
          @click="emit('progress', row.subject_kind === 'goal' ? 'goals' : 'plans', row.subject_key)">查看冻结进度</button>
      </li>
    </ol>
    <div class="filters audit__pager">
      <button type="button" :disabled="cursors.length === 1" @click="cursors.pop()">上一页事件</button>
      <button type="button" :disabled="!page.data.value?.next_cursor" @click="cursors.push(page.data.value?.next_cursor ?? undefined)">下一页事件</button>
    </div>
  </SectionCard>
</template>

<style scoped>
.filters { display: flex; flex-wrap: wrap; align-items: end; gap: .6rem; }
label { display: grid; gap: .25rem; }
li { overflow-wrap: anywhere; margin-block: .8rem; }
p { margin-block: .35rem; }

/* 精修：筛选区底卡、时间线竖轨、胶囊按钮 */
.audit { border-radius: var(--radius-lg); border-color: var(--color-line); box-shadow: var(--shadow-sm); }
.audit__intro { color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.audit .filters { margin-top: 14px; padding: 14px; background: var(--color-surface-2);
  border: 1px solid var(--color-line-soft); border-radius: var(--radius-md); }
.audit button { min-height: 36px; padding: 6px 16px; border: 0; border-radius: 12px; cursor: pointer;
  background: var(--color-surface-3); color: var(--color-text); transition: background-color var(--motion-fast) ease, color var(--motion-fast) ease; }
.audit button:hover:not(:disabled) { background: var(--color-primary-soft); color: var(--color-primary-deep); }
.audit button:disabled { opacity: .45; cursor: default; }
.audit__query { background: var(--color-primary-deep); color: var(--color-on-primary); font-weight: var(--font-weight-semibold); }
.audit__query:hover:not(:disabled) { background: var(--color-primary); color: var(--color-on-primary); }
.audit__empty { margin-top: 16px; padding: 22px; text-align: center; color: var(--color-text-secondary);
  background: var(--color-surface-2); border: 1px dashed var(--color-line); border-radius: var(--radius-md); }
.audit__list { position: relative; margin: 18px 0 0; padding: 0 0 0 22px; list-style: none; }
.audit__list::before { content: ''; position: absolute; inset: 8px auto 8px 5px; width: 2px;
  border-radius: 2px; background: var(--color-line); }
.audit__list li { position: relative; margin: 0; padding: 12px 14px; border-radius: var(--radius-md);
  transition: background-color var(--motion-fast) ease; }
.audit__list li:hover { background: var(--color-surface-2); }
.audit__list li::before { content: ''; position: absolute; left: -21px; top: 19px; width: 8px; height: 8px;
  border-radius: 50%; background: var(--color-surface); border: 2px solid var(--color-primary); }
.audit__list li p { color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.audit__list details { margin-top: 6px; font-size: var(--font-size-sm); }
.audit__list summary { cursor: pointer; color: var(--color-primary-deep); }
.audit__list li button { margin-top: 8px; min-height: 32px; }
.audit__pager { justify-content: flex-end; background: transparent; border: 0; padding-inline: 0; }

</style>
