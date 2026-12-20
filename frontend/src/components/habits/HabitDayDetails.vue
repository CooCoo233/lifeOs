<script setup lang="ts">
import type { HabitDayEntry, DateString } from '@/types'
import { formatBusinessTimestamp } from '@/utils/date'
import { habitFrequency, habitStatuses } from '@/utils/habitLabels'

defineProps<{ items: HabitDayEntry[]; date: DateString }>()
</script>

<template>
  <section class="habit-audit" aria-label="历史习惯及打卡记录">
    <h4>当日习惯规则与打卡记录</h4>
    <p v-if="!items.length">该日期没有习惯规则或打卡记录，那天就安安静静地过去了。</p>
    <ul v-else>
      <li v-for="item in items" :key="item.id">
        <strong>{{ item.rule?.name ?? '旧打卡（当日无有效规则）' }}</strong>
        <p v-if="item.rule?.note">{{ item.rule.note }}</p>
        <p v-if="item.rule">{{ habitFrequency(item.rule) }} · {{ habitStatuses[item.rule.status] }}</p>
        <p>业务日期：{{ date }} · {{ item.audit ? (item.audit.completed ? '已打卡' : '已取消打卡') : '无打卡记录' }}</p>
        <template v-if="item.audit">
          <p>创建时间：{{ formatBusinessTimestamp(item.audit.created_at) }}</p>
          <p>修改时间：{{ formatBusinessTimestamp(item.audit.updated_at) }}</p>
        </template>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.habit-audit { display: grid; gap: var(--space-2); overflow-wrap: anywhere; }
ul { display: grid; gap: var(--space-2); list-style: none; padding: 0; }
li { padding: 12px 14px; background: var(--color-surface-2); border: 1px solid var(--color-line-soft); border-radius: 16px; }
p { color: var(--color-text-secondary); font-size: var(--font-size-sm); }
</style>
