<script setup lang="ts">
import { computed } from 'vue'
import { useGoalsStore } from '@/stores/goals'
import { useWorkspaceQuery } from '@/stores/versionedWorkspace'

const props = defineProps<{ id: string }>()
const goals = useGoalsStore()
const miles = useWorkspaceQuery(() => `card-miles:${props.id}`, () => goals.milestones(props.id))
const progress = useWorkspaceQuery(() => `card-progress:${props.id}`, () => goals.progress(props.id))
const done = computed(() => miles.data.value?.filter((item) => item.completed).length ?? 0)
const next = computed(() => miles.data.value?.find((item) => !item.completed))
</script>

<template>
  <p class="m-kicker">里程碑 {{ miles.data.value ? `${done}/${miles.data.value.length}` : '…' }}<span v-if="next"> · 下一个 {{ next.name }}</span></p>
  <div v-if="progress.data.value?.completion.rate != null" class="m-bar" aria-hidden="true"><span :style="{ width: `${progress.data.value.completion.rate}%` }" /></div>
</template>
