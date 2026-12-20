<script setup lang="ts">
import { computed } from 'vue'
import type { CompletionOptions, TaskHabitResult } from '@/types/taskV2'
import { useOperationRecovery } from '@/stores/operationRecovery'

const props = defineProps<{ options?: CompletionOptions; operationId?: string }>()
const selected = defineModel<string[]>({ default: () => [] })
const recovery = useOperationRecovery()
const resultLabels = { generated: '已打卡', supported: '已关联至现有打卡', retained: '保留其他来源', reverted: '已撤销打卡结果' }
const receipt = computed(() => {
  const result = recovery.state
  return result.kind === 'confirmed' && 'event_id' in result.receipt && result.receipt.event_id === props.operationId
    && 'habit_results' in result.receipt ? result.receipt as import('@/types/taskV2').TaskActionReceipt : undefined
})
const name = (id: string) => props.options?.candidates.find(candidate => candidate.habit_id === id)?.name ?? id
function label(item: TaskHabitResult) {
  if (item.reason === 'source_already_released'
    || (item.reason === 'keep' && props.options?.undo_options.some(source => source.habit_id === item.habit_id && source.released))) {
    return '来源已解除'
  }
  return item.reason === 'keep' ? '保留本次来源' : resultLabels[item.status]
}
</script>

<template>
  <div v-if="!operationId">
    <p>已有习惯打卡默认保留。仅可撤销本次完成产生的来源。</p>
    <fieldset v-if="options?.undo_options.length">
      <legend>选择要撤销的打卡来源</legend>
      <label v-for="source in options.undo_options" :key="source.habit_id">
        <input v-model="selected" type="checkbox" :value="source.habit_id" :disabled="source.released" />
        {{ name(source.habit_id) }} · {{ source.released ? '来源已解除' : '撤销本次来源' }}
      </label>
    </fieldset>
  </div>
  <div v-else-if="receipt?.habit_results?.length" role="status">
    <p>本次习惯操作结果</p>
    <ul>
      <li v-for="item in receipt.habit_results" :key="item.habit_id">
        {{ name(item.habit_id) }} · {{ item.business_date }} · {{ label(item) }}
      </li>
    </ul>
  </div>
</template>

<style scoped>
div { display: grid; gap: 12px; }
p { color: var(--color-text-secondary); font-size: var(--font-size-sm); }
fieldset { display: grid; gap: 8px; margin: 0; padding: 14px 16px; border: 1px solid var(--color-line-soft); border-radius: 16px; background: var(--color-surface-2); }
legend { padding-inline: 6px; color: var(--color-text-secondary); font-size: var(--font-size-sm); font-weight: 650; }
label {
  display: flex; align-items: center; gap: 10px; padding: 10px 12px;
  border: 1px solid var(--color-line-soft); border-radius: var(--radius-md); background: var(--color-surface);
  overflow-wrap: anywhere; cursor: pointer;
}
label:has(input:checked) { border-color: var(--color-primary-border); background: var(--color-primary-soft); }
input { flex: none; accent-color: var(--color-primary-deep); }
ul { display: grid; gap: 8px; margin: 0; padding: 0; list-style: none; }
li { padding: 10px 14px; border: 1px solid var(--color-line-soft); border-radius: var(--radius-md); background: var(--color-completed-surface); overflow-wrap: anywhere; }
</style>
