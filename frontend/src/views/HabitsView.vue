<script setup lang="ts">
import { App, Button, Dropdown, Menu, MenuItem } from 'ant-design-vue'
import { computed, nextTick, ref, watch } from 'vue'
import BaseBadge from '@/components/common/BaseBadge.vue'
import BaseDatePicker from '@/components/common/BaseDatePicker.vue'
import BaseSelect from '@/components/common/BaseSelect.vue'
import BaseIcon from '@/components/common/BaseIcon.vue'
import BaseProgress from '@/components/common/BaseProgress.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import WriteRecoveryNotice from '@/components/common/WriteRecoveryNotice.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import SectionCard from '@/components/common/SectionCard.vue'
import { useAppStore, useHabitsStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import type { DailyHabit, HabitDefinition, HabitRule, HabitRuleInput } from '@/types'
import { addDays, businessDate, formatFullDate } from '@/utils/date'
import { habitFrequency, habitStatuses } from '@/utils/habitLabels'
import HabitFormCard from '@/components/habits/HabitFormCard.vue'
import HabitWeekChart from '@/components/habits/HabitWeekChart.vue'
import HabitWeeklyProgress from '@/components/habits/HabitWeeklyProgress.vue'
import HabitDayDetails from '@/components/habits/HabitDayDetails.vue'
import HabitManagement from '@/components/habits/HabitManagement.vue'
import { useWriteFeedback } from '@/composables/useWriteFeedback'
import { useHabitRead } from '@/composables/useHabitRead'
import { canWriteF3, f3Mode } from '@/config/api'
import { useOperationRecovery } from '@/stores/operationRecovery'
import { useVersionedWorkspace, workspaceError } from '@/stores/versionedWorkspace'
import type { ManualCheckinReceipt } from '@/types/taskV2'

const appStore = useAppStore()
const habitsStore = useHabitsStore()
const auth = useAuthStore()
const modern = f3Mode !== 'legacy'
const { message } = App.useApp()
const workspace = useVersionedWorkspace()
const recovery = useOperationRecovery()
const operationId = ref('')
const checkinError = ref('')
const pendingCheckin = computed(() => canWriteF3 && ['sending', 'checking', 'unknown', 'replayable'].includes(recovery.state.kind))
const checkinReceipt = computed(() => {
  const result = recovery.state
  if (result.kind !== 'confirmed' || !('operation_id' in result.receipt)
    || result.receipt.operation_id !== operationId.value || !('checkin' in result.receipt)) return
  return result.receipt as ManualCheckinReceipt
})

const daily = computed(() => habitsStore.getDailyHabits(appStore.currentDate))
const today = computed(() => appStore.today)
const filter = ref<'open' | 'archived' | 'all'>('open')
const habits = computed(() => habitsStore.habits.filter((habit) => filter.value === 'all'
  || (filter.value === 'archived' ? habit.status === 'archived' : habit.status !== 'archived')))
const { data: definitions, error: listError, reload: reloadList } = useHabitRead(() => 'list', () => habitsStore.loadList())
const { data: entries, error: dayError, reload: reloadDay } = useHabitRead(() => appStore.currentDate, habitsStore.loadDay)
const { data: weekly, error: weekError, reload: reloadWeek } = useHabitRead(() => appStore.currentDate, habitsStore.loadWeek)
const { data: recent, error: recentError, reload: reloadRecent } = useHabitRead(() => appStore.currentDate, habitsStore.loadRecent)
const daysById = computed(() => new Map(entries.value?.map((row) => [row.id, row])))
watch(checkinReceipt, (receipt) => {
  if (receipt) {
    message.success({ key: 'habit-checkin', content: receipt.checkin.completed ? '已记录打卡' : '已取消打卡' })
  }
})
const selectedBackfill = ref('')
const recordsOpen = ref(false)
const canBackfill = computed(() => entries.value?.filter((item) => item.rule?.status === 'active') ?? [])
watch(() => appStore.currentDate, () => { selectedBackfill.value = ''; recordsOpen.value = false })

const summary = computed(() => habitsStore.getDailySummary(appStore.currentDate))
const currentDateText = computed(() => formatFullDate(appStore.currentDate))
const ready = computed(() => habitsStore.isRecordMonthReady(appStore.currentDate))
const loadError = computed(() => habitsStore.getLoadError(appStore.currentDate))
const locked = computed(() => !ready.value || habitsStore.writing || Boolean(habitsStore.writeRecovery))
const createLocked = computed(() => locked.value || habitsStore.creationBlocked)
const { actionError, runAction } = useWriteFeedback(locked)
const leadingHabit = computed(() => daily.value.reduce<DailyHabit | null>((best, habit) => {
  return habit.streak > (best?.streak ?? 0) ? habit : best
}, null))
const recentDayCount = 7
const recentDays = computed(() => {
  if (!ready.value) return {}

  return Object.fromEntries(Array.from({ length: recentDayCount }, (_, index) => {
    const date = addDays(appStore.currentDate, index - recentDayCount + 1)
    return [date, habitsStore.getDailySummary(date, appStore.currentDate)]
  }))
})

/** 表单状态：新增 / 编辑 */
const formOpen = ref(false)
const editingHabit = ref<HabitDefinition | null>(null)
const scheduled = ref<HabitRule>()
const manageId = ref<string>()
const manageOpen = ref(false)
let afterManagement: { habit: HabitDefinition; rule?: HabitRule } | undefined
const formLocked = computed(() => editingHabit.value ? locked.value : createLocked.value)
const { actionError: formError, runAction: runFormAction } = useWriteFeedback(formLocked)
const formArea = ref<HTMLElement | null>(null)
let needsFormFocus = false
watch([formArea, formLocked], ([area, blocked]) => {
  if (!needsFormFocus || !area || blocked) return
  const input = area.querySelector('input:not(:disabled)')
  if (!(input instanceof HTMLInputElement)) return
  input.focus()
  needsFormFocus = document.activeElement !== input
}, { flush: 'post' })
let formTrigger: HTMLElement | null = null

function openForm(event: MouseEvent | undefined, habit: HabitDefinition | null, rule?: HabitRule): void {
  actionError.value = ''
  formError.value = ''
  formTrigger = event?.currentTarget instanceof HTMLElement ? event.currentTarget : null
  needsFormFocus = true
  editingHabit.value = habit
  scheduled.value = rule
  formOpen.value = true
}

function closeForm(): void {
  formOpen.value = false
  needsFormFocus = false
  editingHabit.value = null
  scheduled.value = undefined
  const trigger = formTrigger
  formTrigger = null
  void nextTick(() => trigger?.focus())
}

function openManagement(id: string) {
  manageId.value = id
  manageOpen.value = true
}

function editAfterManagement(habit: HabitDefinition, rule?: HabitRule) {
  afterManagement = { habit, rule }
  manageOpen.value = false
}

function finishManagement() {
  manageId.value = undefined
  const edit = afterManagement
  afterManagement = undefined
  if (edit) openForm(undefined, edit.habit, edit.rule)
}

watch(() => auth.sessionId, () => {
  actionError.value = ''
  formError.value = ''
  manageOpen.value = false
  manageId.value = undefined
  afterManagement = undefined
  selectedBackfill.value = ''
  recordsOpen.value = false
  operationId.value = ''
  checkinError.value = ''
  closeForm()
}, { flush: 'sync' })

function onFormSubmit(input: HabitRuleInput): void {
  const id = editingHabit.value?.id
  void runFormAction(() => id ? habitsStore.updateHabit(id, input, Boolean(scheduled.value)) : habitsStore.addHabit(input), closeForm)
}

function toggle(habitId: string): void {
  const item = daysById.value.get(habitId)
  if (item?.rule?.status !== 'active' || appStore.currentDate > businessDate()) return
  if (canWriteF3) { void recordCheckin(habitId, !item.audit?.completed); return }
  void runAction(() => habitsStore.checkin(habitId, appStore.currentDate, !item.audit?.completed), () => {
    message.success({ key: 'habit-checkin', content: item.audit?.completed ? '已取消打卡' : '已记录打卡' })
  })
}

async function recordCheckin(habitId: string, completed: boolean) {
  if (!canWriteF3 || locked.value || pendingCheckin.value
    || daysById.value.get(habitId)?.rule?.status !== 'active' || appStore.currentDate > businessDate()) return
  const session = auth.sessionId
  operationId.value = crypto.randomUUID()
  checkinError.value = ''
  try {
    await workspace.checkin(habitId, appStore.currentDate, completed, operationId.value)
    if (session === auth.sessionId && recovery.state.kind === 'rejected') checkinError.value = workspaceError(recovery.state.error)
  } catch (failure) { if (session === auth.sessionId) checkinError.value = workspaceError(failure) }
}

</script>

<template>
  <div class="habits">
    <p v-if="checkinError" role="alert">{{ checkinError }}</p>
    <div v-if="canWriteF3 && recovery.operation?.target === 'habits' && ['unknown', 'replayable'].includes(recovery.state.kind)" role="status">
      操作结果待核对。
      <button type="button" @click="recovery.recheck()">查询原操作收据</button>
      <button v-if="recovery.state.kind === 'replayable'" type="button" @click="recovery.replay()">重试原操作</button>
    </div>
    <p v-if="checkinReceipt" class="habit-checkin-status" role="status">
      {{ checkinReceipt.business_date }} · {{ checkinReceipt.checkin.completed ? '独立打卡已确认' : '取消打卡已确认' }}
      <span v-if="checkinReceipt.released_source_ids.length"> · 已解除 {{ checkinReceipt.released_source_ids.length }} 个来源</span>
    </p>
    <WriteRecoveryNotice
      v-if="habitsStore.writeRecovery"
      v-bind="habitsStore.writeRecovery"
      :busy="habitsStore.writing"
      @retry="habitsStore.retryWriteRecovery"
      @acknowledge="habitsStore.acknowledgeWriteRecovery"
    />
    <WriteRecoveryNotice
      v-if="habitsStore.createRecovery"
      v-bind="habitsStore.createRecovery"
      :busy="habitsStore.writing"
      @retry="habitsStore.retryCreateRecovery"
      @acknowledge="habitsStore.acknowledgeExpiredCreate"
    />
    <Teleport defer to="#workspace-actions">
      <button class="btn btn--primary habits__create" type="button"
        :aria-label="habitsStore.canRetryCreate ? '恢复习惯创建' : '新增习惯'"
        :disabled="createLocked" @click="openForm($event, null)">
        <BaseIcon symbol-id="icon-plus" />
        {{ habitsStore.canRetryCreate ? '恢复习惯创建' : '新建习惯' }}
      </button>
    </Teleport>
    <div class="habits__metrics">
      <SectionCard title="本日日频打卡" class="habits__stat habits__overview">
        <div v-if="ready" class="habits__metric">
          <p class="habits__metric-value">{{ summary.done }} / {{ summary.total }}</p>
          <BaseProgress v-if="!modern && summary.rate !== null" :percent="summary.rate" label="当日习惯完成率" size="small" />
          <p class="habits__metric-note">
            {{ currentDateText }} · {{ summary.total ? `已有 ${summary.done} 项打卡` : '暂无习惯可统计' }}
          </p>
        </div>
        <DataLoadNotice v-else :error="loadError" loading-text="正在加载习惯…" @retry="habitsStore.loadMonth(appStore.currentDate)" />
      </SectionCard>
      <SectionCard v-if="ready" title="本日日频待打卡" class="habits__stat">
        <div class="habits__metric">
          <p class="habits__metric-value">{{ summary.total - summary.done }} 项</p>
          <p class="habits__metric-note">
            按所选日生效的规则计算
          </p>
        </div>
      </SectionCard>
      <SectionCard v-if="ready" title="截至所选日的近 7 日完成率" class="habits__stat habits__stat--recent">
        <div class="habits__metric">
          <p v-if="recent" class="habits__metric-value">{{ recent.rate === null ? '—' : `${recent.rate}%` }}</p>
          <DataLoadNotice v-else :error="recentError" loading-text="正在加载七日汇总…" @retry="reloadRecent" />
          <p class="habits__metric-note">含所选日，按各日实际应做项汇总</p>
        </div>
      </SectionCard>
    </div>

    <p v-if="actionError" class="habits__error" role="alert">{{ actionError }}</p>
    <BaseModal :open="formOpen" :title="scheduled ? '修改预约规则' : editingHabit ? '编辑习惯' : habitsStore.canRetryCreate ? '重新输入原习惯内容' : '新建习惯'"
      :width="480" :mask-closable="false" :keyboard="!habitsStore.writing" :closable="!habitsStore.writing"
      @update:open="!$event && closeForm()">
      <div v-if="formOpen" ref="formArea">
        <p v-if="formError" role="alert">{{ formError }}</p>
        <HabitFormCard embedded :mode="editingHabit ? 'edit' : 'create'" :habit="editingHabit"
          :scheduled="scheduled" :recovering="habitsStore.canRetryCreate" :disabled="formLocked"
          @submit="onFormSubmit" @cancel="closeForm" />
      </div>
    </BaseModal>

    <SectionCard v-if="!modern || appStore.currentDate !== today" title="打卡日期与历史补记" class="habits__backfill">
      <template v-if="appStore.currentDate < today" #action><BaseBadge tone="success">历史日期</BaseBadge></template>
      <div class="habits__filters">
        <BaseDatePicker v-if="!modern" class="habits__work-date" label="打卡业务日期" :model-value="appStore.currentDate"
          required :max="today" @update:model-value="appStore.setCurrentDate" />
        <div v-else><strong>补记业务日</strong><p>{{ currentDateText }}</p></div>
        <span v-if="appStore.currentDate > today" role="status">未来日期不能打卡。</span>
        <template v-else-if="appStore.currentDate < today && entries">
          <BaseSelect show-label v-model="selectedBackfill" label="历史补记对象" :options="[
              { value: '', label: '请选择当时启用的习惯' }, ...canBackfill.map(item => ({ value: item.id, label: item.rule?.name ?? '' })),
            ]" />
          <Button type="primary" :disabled="locked || pendingCheckin || !selectedBackfill" @click="toggle(selectedBackfill)">
            {{ daysById.get(selectedBackfill)?.audit?.completed ? '取消该日打卡' : '补记打卡' }}
          </Button>
        </template>
      </div>
      <DataLoadNotice v-if="!entries" :error="dayError" loading-text="正在加载当日打卡记录…" @retry="reloadDay" />
      <Button v-if="appStore.currentDate < today" class="habits__record-link" @click="recordsOpen = true">查看业务日期与记录时间</Button>
      <p v-if="modern" class="habits__metric-note">使用页头日期。可补记或取消当日打卡，规则按所选日期判断。</p>
    </SectionCard>
    <BaseModal v-model:open="recordsOpen" title="业务日期与记录时间" :width="560">
      <HabitDayDetails v-if="recordsOpen && entries" :date="appStore.currentDate" :items="entries" />
      <template #footer><Button @click="recordsOpen = false">关闭</Button></template>
    </BaseModal>

    <div class="habits__grid">
      <SectionCard :title="`${currentDateText} · 习惯清单`" aria-label="习惯清单" class="habits__list-panel">
        <template #action>
          <BaseSelect v-model="filter" label="习惯状态筛选" class="habits__status-filter"
            :options="[{ value: 'open', label: '未归档' }, { value: 'archived', label: '已归档' }, { value: 'all', label: '全部' }]" />
        </template>
        <DataLoadNotice v-if="!definitions" :error="listError" loading-text="正在加载习惯规则…" @retry="reloadList" />
        <template v-else>
        <DataLoadNotice v-if="modern && appStore.currentDate === today && !entries" :error="dayError"
          loading-text="正在加载当日打卡记录…" @retry="reloadDay" />
        <ul v-if="habits.length" class="habits__list">
          <li v-for="habit in habits" :key="habit.id" class="habit-row"
            :class="{ 'habit-row--done': daysById.get(habit.id)?.audit?.completed }">
            <button
              class="habit-row__toggle"
              type="button"
              :aria-label="`打卡 ${habit.name}`"
              :aria-pressed="entries ? Boolean(daysById.get(habit.id)?.audit?.completed) : undefined"
              :aria-describedby="habit.note ? `habit-note-${habit.id}` : undefined"
              :disabled="locked || pendingCheckin || appStore.currentDate > today || daysById.get(habit.id)?.rule?.status !== 'active'"
              @click="toggle(habit.id)"
            >
              <span class="habit-row__check" aria-hidden="true">
                <BaseIcon v-if="daysById.get(habit.id)?.audit?.completed" symbol-id="icon-check" :size="20" />
              </span>
              <span class="habit-row__body">
                <span class="habit-row__name">{{ habit.name }}</span>
                <span :id="habit.note ? `habit-note-${habit.id}` : undefined" class="habit-row__note">
                  {{ habitFrequency(habit.current_rule) }}<template v-if="habit.note"> · {{ habit.note }}</template>
                  <template v-if="habit.status !== 'active'"> · {{ habitStatuses[habit.status] }}</template>
                </span>
                <span v-if="habit.scheduled_rule" class="habit-row__note">已预约 {{ habit.scheduled_rule.effective_from }}</span>
              </span>
            </button>
            <div class="habit-row__status">
              <BaseBadge v-if="!entries">{{ dayError ? '打卡状态未知' : '正在读取打卡状态' }}</BaseBadge>
              <BaseBadge v-else-if="daysById.get(habit.id)?.audit?.completed" tone="success">已打卡</BaseBadge>
              <BaseBadge v-else>{{ daysById.get(habit.id)?.rule?.status === 'active' ? '待打卡' : '当日不打卡' }}</BaseBadge>
            </div>
            <div class="habit-row__actions">
              <Button v-if="habit.current_rule && habit.status !== 'archived'" type="text" size="small"
                :aria-label="`编辑 ${habit.name}`" :disabled="locked" @click="openForm($event, habit)">编辑</Button>
              <Dropdown v-if="modern" :trigger="['click']" placement="bottomRight">
                <Button size="small" :aria-label="`更多操作 ${habit.name}`">···</Button>
                <template #overlay>
                  <Menu>
                    <MenuItem key="manage" @click="openManagement(habit.id)">查看记录与规则</MenuItem>
                    <MenuItem v-if="canWriteF3 && daysById.get(habit.id)?.audit?.completed" key="checkin"
                      :disabled="locked || pendingCheckin || appStore.currentDate > today || daysById.get(habit.id)?.rule?.status !== 'active'"
                      @click="recordCheckin(habit.id, true)">确认独立打卡</MenuItem>
                  </Menu>
                </template>
              </Dropdown>
              <Button v-else size="small" :aria-label="`管理 ${habit.name}`" @click="openManagement(habit.id)">···</Button>
            </div>
          </li>
        </ul>
        <EmptyState v-else :title="filter === 'archived' ? '没有已归档习惯' : '还没有习惯'" />
        </template>
      </SectionCard>

      <aside class="habits__aside" aria-label="习惯辅助信息">
        <SectionCard v-if="ready" title="近一周完成情况">
          <HabitWeekChart :days="recentDays" :selected-date="appStore.currentDate" />
        </SectionCard>
        <SectionCard title="打卡摘要">
          <p v-if="ready" class="habit-summary__daily">日频 · 已打卡 {{ summary.done }} 项 · 待打卡 {{ summary.total - summary.done }} 项</p>
          <HabitWeeklyProgress v-if="weekly" :segments="weekly" />
          <DataLoadNotice v-else :error="weekError" loading-text="正在加载每周进度…" @retry="reloadWeek" />
          <p v-if="leadingHabit" class="habits__metric-note">{{ leadingHabit.name }} · 连续 {{ leadingHabit.streak }} 天</p>
        </SectionCard>
      </aside>
    </div>

    <HabitManagement v-if="manageId" :id="manageId" :open="manageOpen"
      :receipt="checkinReceipt?.checkin.habitId === manageId && checkinReceipt.business_date === appStore.currentDate ? checkinReceipt : undefined"
      @close="manageOpen = false" @after-close="finishManagement" @edit="editAfterManagement" />

  </div>
</template>

<style scoped>
.habits,
.habits__aside {
  display: grid;
  gap: var(--space-4);
}

.habits__filters { display: flex; flex-wrap: wrap; align-items: end; gap: var(--space-3); }
.habits__filters label { display: grid; gap: var(--space-1); min-width: 0; }

.habits__metrics {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-4);
}

.habits__metrics > :only-child {
  grid-column: 1 / -1;
}

.habits :deep(.panel) { border-radius: var(--radius-lg); border-color: var(--color-line); box-shadow: none; }
.habits__create { min-width: 172px; min-height: 40px; }
.habits__stat { min-height: 125px; padding: 16px 19px; }
.habits__stat :deep(.panel-head) { margin-bottom: 13px; }
.habits__stat :deep(.panel-title) { color: var(--color-text-secondary); font-size: 13px; font-weight: 400; }
.habits__backfill { position: relative; padding: 16px 21px; }
.habits__backfill :deep(.panel-head) { justify-content: flex-start; gap: 22px; }
.habits__filters > div { min-width: 178px; }
.habits__work-date, .habits__filters .base-select { width: 225px; }
.habits__status-filter { width: 116px; }
.habits__record-link { margin-block: 8px; }
.habits__list-panel { padding: 15px 19px 20px; }
.habits__list-panel :deep(.panel-head) { padding-bottom: 8px; margin-bottom: 12px; border-bottom: 1px solid var(--color-line); }
.habit-summary__daily { color: var(--color-text-secondary); font-weight: 600; margin-bottom: 8px; }
.habit-checkin-status { color: var(--color-primary-deep); font-size: var(--font-size-sm); }

.habits__metric {
  min-width: 0;
  display: grid;
  align-content: start;
  gap: var(--space-2);
}

.habits__metric-note,
.habit-row__note {
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.habits__metric-value {
  color: var(--color-primary-deep);
  font-size: var(--font-size-stat);
  font-weight: var(--font-weight-semibold);
  line-height: var(--line-height-stat);
  font-variant-numeric: tabular-nums;
}
.habits__stat--recent .habits__metric-value { color: var(--color-blue-deep); }

.habits__grid {
  display: grid;
  grid-template-columns: minmax(0, 1.95fr) minmax(0, 1fr);
  align-items: start;
  gap: var(--space-4);
}

.habits__list {
  padding: 0;
  margin: 0;
  list-style: none;
  display: grid;
  gap: 7px;
}

.habit-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 5em max-content;
  align-items: center;
  gap: var(--space-3);
  min-height: 54px;
  padding: 6px 14px;
  border: 1px solid var(--color-line);
  border-radius: var(--radius-md);
}

.habit-row--done { background: var(--color-completed-surface); }

.habit-row__toggle {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  min-width: 0;
  padding: 0;
  color: inherit;
  background: transparent;
  border: 0;
  border-radius: var(--radius-sm);
  text-align: left;
  cursor: pointer;
}

.habit-row__toggle:disabled {
  cursor: default;
}

.habit-row__check {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 27px;
  height: 27px;
  color: var(--color-primary-deep);
  background: var(--color-surface);
  border: var(--border-width) solid var(--color-line-strong);
  border-radius: var(--radius-sm);
}

.habit-row__toggle:not(:disabled):hover .habit-row__check {
  border-color: var(--color-primary);
}

.habit-row__toggle[aria-pressed='true'] .habit-row__check {
  background: var(--color-success);
  border-color: var(--color-success);
  color: var(--color-on-primary);
}

.habit-row__body,
.habit-row__status {
  display: grid;
  gap: var(--space-1);
}

.habit-row__body {
  min-width: 0;
  overflow-wrap: anywhere;
}

.habit-row__name {
  font-weight: var(--font-weight-semibold);
}

.habit-row__status {
  justify-items: start;
}

.habit-row__actions {
  display: flex;
  gap: var(--space-1);
}

.habit-row__actions .ant-btn {
  display: grid;
  place-items: center;
  min-width: var(--control-height-sm);
  min-height: var(--control-height-sm);
  padding: 0;
  color: var(--color-text-secondary);
}

.habit-row__actions .ant-btn:disabled {
  color: var(--color-text-muted);
}

.habits__metric-note {
  overflow-wrap: anywhere;
}

.habits__error {
  color: var(--color-danger-deep);
}

@media (max-width: 900px) {
  .habits__grid {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (max-width: 1000px) {
  .habits__metrics {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .habits__overview {
    grid-column: 1 / -1;
  }
}

@media (max-width: 640px) {
  .habits__stat {
    padding: var(--space-4);
  }

  .habit-row {
    column-gap: var(--space-2);
  }

  .habit-row__toggle {
    gap: var(--space-2);
  }
}

@media (max-width: 400px) {
  .habit-row {
    grid-template-columns: minmax(0, 1fr) max-content;
    row-gap: var(--space-2);
  }

  .habit-row__toggle {
    grid-column: 1 / -1;
  }

  .habit-row__status {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-1) var(--space-2);
    padding-inline-start: calc(var(--space-6) + var(--space-2));
  }
}
</style>
