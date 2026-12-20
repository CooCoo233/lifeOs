<script setup lang="ts">
import { ref, watch } from 'vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import SectionCard from '@/components/common/SectionCard.vue'
import BaseSelect from '@/components/common/BaseSelect.vue'
import { canWriteF3 } from '@/config/api'
import { useAuthStore } from '@/stores/auth'
import { useLiveHistoryStore } from '@/stores/liveHistory'
import { useWorkspaceQuery, workspaceError } from '@/stores/versionedWorkspace'
import { formatBusinessTimestamp, businessDate } from '@/utils/date'

const props = defineProps<{ kind: 'goals' | 'plans'; id: string; saveAllowed?: boolean }>()
const history = useLiveHistoryStore()
const auth = useAuthStore()
const period = ref<'day' | 'week' | 'month'>('day')
const samples = useWorkspaceQuery(() => JSON.stringify([props.kind, props.id, period.value]),
  () => history.samples(props.kind, props.id, { period: period.value }))
const busy = ref(false)
const result = ref('')
watch([() => props.id, () => auth.sessionId], () => { result.value = '' }, { flush: 'sync' })

async function save() {
  if (!canWriteF3 || !props.saveAllowed || busy.value) return
  const owner = auth.sessionId
  const id = props.id
  busy.value = true
  result.value = ''
  try {
    const response = await history.saveSample(props.kind, id, businessDate())
    if (owner !== auth.sessionId || id !== props.id) return
    if (response.kind === 'confirmed') result.value = '已保存今日冻结进度。'
    else if (response.kind === 'unconfirmed' && response.observed?.length) result.value = '已读回今日的冻结进度记录。'
    else result.value = workspaceError(response.error)
  } catch (failure) {
    if (owner === auth.sessionId && id === props.id) result.value = workspaceError(failure)
  } finally { busy.value = false }
}
</script>

<template>
  <SectionCard title="冻结进度趋势" class="trend">
    <BaseSelect show-label v-model="period" label="采样周期" class="progress-period" :options="[
      { value: 'day', label: '日' }, { value: 'week', label: '周' }, { value: 'month', label: '月' },
    ]" />
    <p class="trend__intro">按已保存的采样显示。周和月展示各期间最后一笔采样。</p>
    <button v-if="canWriteF3 && saveAllowed" type="button" class="trend__save" :disabled="busy" @click="save">保存今日进度样本</button>
    <p v-if="result" role="status">{{ result }}</p>
    <DataLoadNotice v-if="!samples.data.value" :error="samples.error.value" loading-text="正在读取冻结进度" @retry="samples.retry()" />
    <p v-else-if="!samples.data.value.length" class="trend__empty">暂无冻结进度样本。</p>
    <ul v-else class="trend__list" aria-label="冻结进度样本">
      <li v-for="row in samples.data.value" :key="row.snapshot_id">
        {{ row.as_of_date }} · {{ row.name }} · {{ row.completion.done }} / {{ row.completion.total }}
        · {{ row.completion.rate == null ? '暂无可统计事项' : row.completion.rate + '%' }}
        <small> · 保存于 {{ formatBusinessTimestamp(row.captured_at) }}</small>
      </li>
    </ul>
  </SectionCard>
</template>

<style scoped>
.progress-period { width: min(144px, 100%); margin-block: var(--space-2); }

/* 精修：与审计时间线同语言 */
.trend { border-radius: var(--radius-lg); border-color: var(--color-line); box-shadow: var(--shadow-sm); }
.trend__intro { color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.trend__save { min-height: 36px; margin-top: 12px; padding: 6px 16px; border: 0; border-radius: 12px; cursor: pointer;
  background: var(--color-primary-soft); color: var(--color-primary-deep); font-weight: var(--font-weight-semibold);
  transition: background-color var(--motion-fast) ease; }
.trend__save:hover:not(:disabled) { background: var(--color-primary-border); }
.trend__save:disabled { opacity: .5; cursor: default; }
.trend__empty { margin-top: 16px; padding: 22px; text-align: center; color: var(--color-text-secondary);
  background: var(--color-surface-2); border: 1px dashed var(--color-line); border-radius: var(--radius-md); }
.trend__list { display: grid; gap: 6px; margin: 14px 0 0; padding: 0; list-style: none; }
.trend__list li { padding: 10px 14px; background: var(--color-surface-2); border: 1px solid var(--color-line-soft);
  border-radius: var(--radius-md); font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.trend__list small { color: var(--color-text-secondary); }

</style>
