<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Button } from 'ant-design-vue'
import BaseModal from '@/components/common/BaseModal.vue'
import BaseDatePicker from '@/components/common/BaseDatePicker.vue'
import BaseSelect from '@/components/common/BaseSelect.vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import { useHabitRead } from '@/composables/useHabitRead'
import { useFormFieldFeedback } from '@/composables/useFormFieldFeedback'
import { useWriteFeedback } from '@/composables/useWriteFeedback'
import { useHabitsStore } from '@/stores/habits'
import type { HabitDefinition, HabitRule } from '@/types'
import type { ManualCheckinReceipt } from '@/types/taskV2'
import { canWriteF3 } from '@/config/api'
import { addDays, isValidDateString, businessDate } from '@/utils/date'
import { habitFrequency, habitStatuses } from '@/utils/habitLabels'

const props = defineProps<{ id: string; open: boolean; receipt?: ManualCheckinReceipt }>()
const sourceLabels = { manual: '手动打卡', task: '任务完成', legacy: '旧记录，原始来源未知' }
const emit = defineEmits<{ close: []; 'after-close': []; edit: [habit: HabitDefinition, rule?: HabitRule] }>()
const store = useHabitsStore()
const { data: management, error, reload } = useHabitRead(() => props.id, store.loadManagement)
const { data: catalog, error: planError, reload: reloadPlans } = useHabitRead(() => 'plans', () => store.loadPlanCatalog())
const plansById = computed(() => new Map(catalog.value?.map((plan) => [plan.id, plan])))
const query = ref('')
const chosenPlan = ref('')
const matchesQuery = (plan: { date: string; title: string }) => {
  const q = query.value.trim().toLocaleLowerCase()
  return !q || `${plan.date} ${plan.title}`.toLocaleLowerCase().includes(q)
}
/* 筛选同时作用于已关联列表与可添加下拉，所见即所筛。 */
const visibleLinks = computed(() => (management.value?.links ?? [])
  .filter((id) => { const plan = plansById.value.get(id); return !plan || matchesQuery(plan) }))
const candidates = computed(() => catalog.value?.filter((plan) => !management.value?.links.includes(plan.id)
  && matchesQuery(plan)) ?? [])
const action = ref<'archive' | 'restore'>()
const effective = ref('')
const locked = computed(() => store.writing || Boolean(store.writeRecovery))
const { actionError, runAction } = useWriteFeedback(locked)
const minDate = () => addDays(businessDate(), 1)
const feedback = useFormFieldFeedback<'effective'>()
const { id: fieldId, errors } = feedback
const dateErrorId = fieldId('effective') + '-error'
watch(action, feedback.reset)

function confirmTransition() {
  if (!action.value) return
  const transition = action.value
  const day = effective.value || undefined
  if (locked.value) return
  if (feedback.isInputInvalid('effective') || (day && (!isValidDateString(day) || day < minDate()))) {
    feedback.show({ effective: '请选择北京时间次日或更晚的日期' })
    return
  }
  feedback.reset()
  void runAction(() => store.transitionHabit(props.id, transition, day),
    () => { action.value = undefined; effective.value = '' })
}

function changeLink(id: string, linked: boolean) {
  void runAction(() => store.linkPlan(props.id, id, linked), () => { chosenPlan.value = '' })
}
</script>

<template>
  <BaseModal :open="open" title="习惯管理" :width="640" :keyboard="!store.writing" :closable="!store.writing"
    :mask-closable="!store.writing" @update:open="!$event && emit('close')" @after-close="emit('after-close')">
    <DataLoadNotice v-if="!management" :error="error" loading-text="正在加载习惯详情…" @retry="reload" />
    <div v-else class="habit-management">
      <section v-if="canWriteF3">
        <h4>打卡来源</h4>
        <p v-if="receipt">最近一次操作收据 · {{ receipt.business_date }}</p>
        <ul v-if="receipt?.sources.length">
          <li v-for="source in receipt.sources" :key="source.source_event_id">{{ sourceLabels[source.kind] }}</li>
        </ul>
        <p v-if="receipt?.released_source_ids.length">该次操作解除 {{ receipt.released_source_ids.length }} 个来源。</p>
        <p>当日完整的实时来源未知。</p>
      </section>
      <section>
        <h4>当前规则 · {{ management.habit.name }}</h4>
        <p v-if="management.habit.current_rule">
          {{ habitFrequency(management.habit.current_rule) }} · {{ habitStatuses[management.habit.current_rule.status] }} ·
          自 {{ management.habit.current_rule.effective_from }} 生效
        </p>
        <p v-else>尚未到首条规则的生效日期。</p>
        <p v-if="management.habit.current_rule?.note">{{ management.habit.current_rule.note }}</p>
        <div class="habit-management__actions">
          <Button v-if="management.habit.current_rule && management.habit.status !== 'archived'" :disabled="locked"
            @click="emit('edit', management.habit)">预约修改</Button>
          <Button v-if="management.habit.current_rule && management.habit.status !== 'archived'" :disabled="locked"
            @click="action = 'archive'; effective = ''">归档习惯</Button>
          <Button v-if="management.habit.status === 'archived' || management.rules.some(rule => rule.status === 'archived' && rule.effective_from > businessDate())"
            :disabled="locked" @click="action = 'restore'; effective = ''">恢复习惯</Button>
        </div>
      </section>

      <form v-if="action" class="habit-management__confirm" @submit.prevent="confirmTransition">
        <p v-if="action === 'archive'">归档生效后不再产生新的执行义务。历史打卡和统计会保留，之后可以恢复。</p>
        <p v-else>恢复从指定日期生效，归档期间的历史记录不会改变。</p>
        <BaseDatePicker :id="fieldId('effective')" v-model="effective" label="生效日期（默认北京时间次日）"
          :min="minDate()" :disabled="locked" :invalid="Boolean(errors.effective)"
          :described-by="errors.effective ? dateErrorId : undefined" @input-validity="feedback.inputValidity('effective', $event)" />
        <p v-if="errors.effective" :id="dateErrorId" role="alert">{{ errors.effective }}</p>
        <div class="habit-management__actions">
          <Button html-type="submit" type="primary" :disabled="locked">{{ action === 'archive' ? '确认归档' : '确认恢复' }}</Button>
          <Button :disabled="locked" @click="action = undefined">取消</Button>
        </div>
      </form>

      <section>
        <h4>规则历史与预约</h4>
        <ul class="habit-management__list">
          <li v-for="rule in management.rules" :key="rule.effective_from">
            <strong>{{ rule.effective_from }} · {{ rule.effective_from > businessDate() ? '预约' : '已生效' }}</strong>
            <p>{{ rule.name }} · {{ habitFrequency(rule) }} · {{ habitStatuses[rule.status] }}</p>
            <p v-if="rule.note">{{ rule.note }}</p>
            <Button v-if="rule.effective_from > businessDate()" size="small" :disabled="locked"
              @click="emit('edit', management.habit, rule)">修改预约规则</Button>
          </li>
        </ul>
      </section>

      <section class="habit-management__links">
        <h4>已关联计划</h4>
        <p v-if="!management.links.length">尚未关联计划，不关联也完全没关系。</p>
        <p v-else-if="!visibleLinks.length">没有符合筛选的计划，换个词试试。</p>
        <ul v-else class="habit-management__list">
          <li v-for="id in visibleLinks" :key="id" class="habit-management__link-row">
            <details v-if="plansById.get(id)" class="habit-management__link-detail">
              <summary>{{ plansById.get(id)?.title }} · 查看计划详情</summary>
              <p>{{ plansById.get(id)?.date }} · {{ plansById.get(id)?.time ?? '未安排时间' }} · {{ plansById.get(id)?.done ? '已完成' : '未完成' }}</p>
            </details>
            <p v-else class="habit-management__link-detail">暂未读取计划详情</p>
            <Button size="small" :disabled="locked" @click="changeLink(id, false)">解除关联</Button>
          </li>
        </ul>
        <DataLoadNotice v-if="!catalog" :error="planError" loading-text="正在加载计划…" @retry="reloadPlans" />
        <div v-else class="habit-management__link-form">
          <label class="habit-management__search">筛选计划
            <input v-model="query" class="form-input" type="search" placeholder="按标题或日期筛选" @input="chosenPlan = ''" />
          </label>
          <BaseSelect show-label v-model="chosenPlan" label="新增计划关联" :options="[
              { value: '', label: candidates.length ? `选择已有计划（可添加 ${candidates.length} 个）` : '没有符合筛选的计划' },
              ...candidates.map(plan => ({ value: plan.id, label: `${plan.date} · ${plan.title}` })),
            ]" />
          <Button :disabled="locked || !chosenPlan" @click="changeLink(chosenPlan, true)">添加关联</Button>
        </div>
      </section>
    </div>
    <p v-if="actionError" role="alert">{{ actionError }}</p>
    <p v-if="store.writeRecovery" role="status">写入结果待确认。关闭习惯管理后可重新读取服务端结果。</p>
    <template #footer><Button aria-label="关闭" :disabled="store.writing" @click="emit('close')">关闭</Button></template>
  </BaseModal>
</template>

<style scoped>
.habit-management, .habit-management__list, .habit-management__confirm,
.habit-management section { display: grid; gap: var(--space-2); min-width: 0; overflow-wrap: anywhere; }
.habit-management { gap: var(--space-4); }
.habit-management__list { padding: 0; list-style: none; }
.habit-management__list li, .habit-management__confirm { padding: 12px 14px; background: var(--color-surface-2); border: 1px solid var(--color-line-soft); border-radius: 16px; }
.habit-management__actions { display: flex; flex-wrap: wrap; align-items: end; gap: var(--space-2); }
.habit-management__links { padding-top: var(--space-4); border-top: 1px solid var(--color-line); }
.habit-management__link-form {
  display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: end; gap: var(--space-3);
}
.habit-management__search { grid-column: 1 / -1; }
.habit-management__link-row { display: flex; align-items: center; gap: var(--space-3); }
.habit-management__link-detail { flex: 1; min-width: 0; }
.habit-management__link-detail summary { cursor: pointer; overflow-wrap: anywhere; }
.habit-management__link-detail p { margin-top: 6px; color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.habit-management__link-row .ant-btn { flex: 0 0 auto; }
.habit-management__link-form .form-input { min-height: 36px; border-radius: var(--radius-md); }
.habit-management__search input::placeholder { color: var(--color-text-secondary); text-align: center; }
.habit-management__link-form .ant-btn { min-height: 36px; border-radius: var(--radius-md); }
:global(.lifeos-modal:has(.habit-management) .ant-modal[class*='-leave-active']) {
  animation-duration: var(--motion-standard);
}
label { display: grid; gap: var(--space-1); min-width: 0; max-width: 100%; }
input { max-width: 100%; min-height: var(--control-height); color: inherit; }
</style>
