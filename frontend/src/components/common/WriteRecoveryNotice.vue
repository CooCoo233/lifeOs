<script setup lang="ts">
import { Button } from 'ant-design-vue'

defineProps<{ reason: string; checked: boolean; readError?: string; date?: string; busy: boolean;
  create?: 'retry' | 'expired' | 'blocked' }>()
defineEmits<{ retry: []; acknowledge: [] }>()
</script>

<template>
  <div class="write-recovery">
    <p role="alert">
      <strong v-if="create">待确认的创建：</strong>写入结果未确认。{{ reason }}<template v-if="date"> 涉及日期：{{ date }}。</template>
      <template v-if="busy"> 正在处理请求，请稍候。</template>
      <template v-else-if="checked && create"> 已读取服务端数据。列表不能证明原提交失败。</template>
      <template v-else-if="checked"> 已读取服务端数据。请检查列表，确认是否还需要修改或新增。</template>
      <template v-else-if="readError"> 读取失败：{{ readError }}</template>
      <template v-if="create === 'retry'"> 恢复创建时请重新输入原内容（包括选填项），提交会沿用原创建标识。记不清原内容时，请保留待确认状态；你仍可操作已有记录。</template>
    </p>
    <div class="write-recovery__actions">
      <Button :disabled="busy" @click="$emit('retry')">重新读取服务端数据</Button>
      <Button v-if="checked && !create" :disabled="busy" @click="$emit('acknowledge')">已检查列表，继续编辑</Button>
      <Button v-if="checked && create === 'expired'" :disabled="busy" @click="$emit('acknowledge')">已核对，开始新的创建</Button>
    </div>
  </div>
</template>

<style scoped>
.write-recovery {
  display: grid;
  gap: var(--space-2);
  padding: var(--space-3);
  border: 1px solid currentColor;
  border-radius: var(--radius-md);
}

.write-recovery p {
  margin: 0;
}

.write-recovery__actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}
</style>
