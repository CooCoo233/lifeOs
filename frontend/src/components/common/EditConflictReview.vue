<script setup lang="ts">
import { Button } from 'ant-design-vue'
import type { EditFieldConflict } from '@/composables/useEditConflict'

defineProps<{
  conflicts: readonly EditFieldConflict[]
  labels: Record<string, string>
  continueText?: string
  format?: (field: string, value: string | number | null) => string
}>()
const emit = defineEmits<{ accept: [choice?: 'mine' | 'server'] }>()
</script>

<template>
  <div class="edit-conflict-review">
    <template v-if="conflicts.length">
      <p>以下字段也已在其他位置修改。请选择这些冲突字段要保留的值，其他修改会合并。继续编辑后仍需保存。</p>
      <ul>
        <li v-for="item in conflicts" :key="item.field">
          <strong>{{ labels[item.field] }}</strong>
          <dl>
            <dt>服务器当前值</dt><dd>{{ format?.(item.field, item.server) ?? (item.server === '' || item.server === null ? '未设置' : item.server) }}</dd>
            <dt>我的草稿</dt><dd>{{ format?.(item.field, item.mine) ?? (item.mine === '' || item.mine === null ? '未设置' : item.mine) }}</dd>
          </dl>
        </li>
      </ul>
      <div class="edit-conflict-review__actions">
        <Button @click="emit('accept', 'server')">保留服务器值并继续编辑</Button>
        <Button @click="emit('accept', 'mine')">保留我的冲突值并继续编辑</Button>
      </div>
    </template>
    <Button v-else @click="emit('accept')">{{ continueText ?? '用当前草稿继续编辑' }}</Button>
  </div>
</template>

<style scoped>
.edit-conflict-review { min-width: 0; overflow-wrap: anywhere; }
.edit-conflict-review ul { margin: var(--space-2) 0; padding-inline-start: var(--space-4); }
.edit-conflict-review dl { margin-block: var(--space-1); }
.edit-conflict-review dt { color: var(--color-text-secondary); }
.edit-conflict-review dd { margin-inline-start: 0; white-space: pre-wrap; }
.edit-conflict-review__actions { display: flex; flex-wrap: wrap; gap: var(--space-2); }
</style>
