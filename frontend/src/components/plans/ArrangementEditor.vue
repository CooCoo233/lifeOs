<script setup lang="ts">
import { ref } from 'vue'
import BaseModal from '@/components/common/BaseModal.vue'
import BaseDatePicker from '@/components/common/BaseDatePicker.vue'
import { canWriteF3 } from '@/config/api'
import { useVersionedWorkspace, workspaceError } from '@/stores/versionedWorkspace'
import type { ArrangementResource } from '@/types/historyV14'
import { isValidDateString } from '@/utils/date'

const props = defineProps<{ arrangement: ArrangementResource; taskTitle: string }>()
const emit = defineEmits<{ close: [] }>()
const workspace = useVersionedWorkspace()
const open = ref(true)
const saving = ref(false)
const needsReview = ref(false)
const observed = ref<ArrangementResource>()
const error = ref('')
const date = ref(props.arrangement.arrangement_date)
const time = ref(props.arrangement.time ?? '')
const original = ref(props.arrangement)

async function save() {
  const prev = original.value
  if (!canWriteF3 || !prev || saving.value || needsReview.value || !isValidDateString(date.value)) return
  const changes = {
    ...(prev.arrangement_date !== date.value ? { arrangement_date: date.value } : {}),
    ...((prev.time ?? '') !== time.value ? { time: time.value || null } : {}),
  }
  if (!Object.keys(changes).length) { open.value = false; return }
  saving.value = true
  error.value = ''
  try {
    const result = await workspace.editArrangement(prev.id, prev.arrangement_date, { ...changes, expected_revision: prev.revision })
    if (result.kind === 'confirmed') open.value = false
    else {
      error.value = workspaceError(result.error)
      if (result.kind === 'unconfirmed') {
        needsReview.value = true
        observed.value = result.observed
      }
    }
  } catch (failure) { error.value = workspaceError(failure) }
  finally { saving.value = false }
}

async function reread() {
  if (!original.value) return
  try { observed.value = await workspace.arrangement(original.value.id) }
  catch (failure) { error.value = workspaceError(failure) }
}
function adoptRevision() {
  if (!observed.value) return
  original.value = observed.value
  needsReview.value = false
  error.value = ''
}
</script>

<template>
  <template v-if="canWriteF3">
    <BaseModal v-model:open="open" :title="`编辑安排 · ${taskTitle}`" :keyboard="!saving" :closable="!saving"
      :mask-closable="false" :after-close="() => emit('close')">
      <form class="arrangement-form" @submit.prevent="save">
        <BaseDatePicker v-model="date" label="安排日期（北京时间）" required />
        <label>安排时刻 <input v-model="time" type="time" /></label>
        <p v-if="error" role="alert">{{ error }}</p>
        <div v-if="needsReview" role="status">
          提交结果待核对，已保留输入。
          <template v-if="observed">
            当前安排为 {{ observed.arrangement_date }} {{ observed.time ?? '未指定时刻' }}。
            <button type="button" @click="adoptRevision">使用最新版本继续编辑</button>
          </template>
          <button v-else type="button" @click="reread">读取最新安排</button>
        </div>
        <button type="submit" :disabled="saving || needsReview">保存安排</button>
      </form>
    </BaseModal>
  </template>
</template>

<style scoped>
.arrangement-form, label { display: grid; gap: .5rem; }
input { max-width: 100%; }
</style>
