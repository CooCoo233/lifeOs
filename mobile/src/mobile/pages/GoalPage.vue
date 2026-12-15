<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useGoalsStore } from '@/stores/goals'
import { useVersionedWorkspace, useWorkspaceQuery } from '@/stores/versionedWorkspace'
import { canWriteF3 } from '@/config/api'
import { milestoneAct, removeEntity } from '@/mobile/actions'
import { reportError, showUndo } from '@/mobile/feedback'
import RecordSheet from '@/mobile/parts/RecordSheet.vue'
import type { MilestoneResource } from '@/types/planning'
import { useAppStore } from '@/stores/app'

const route = useRoute()
const app = useAppStore()
const goals = useGoalsStore()
const workspace = useVersionedWorkspace()
const id = computed(() => String(route.params.id || ''))
const goal = useWorkspaceQuery(() => id.value, () => workspace.goal(id.value))
const milestones = useWorkspaceQuery(() => id.value ? `milestones:${id.value}` : '', () => goals.milestones(id.value))
const editor = ref(false)
const editing = ref<MilestoneResource>()
const focus = computed(() => typeof route.query.milestone === 'string' ? route.query.milestone : '')
const ordered = computed(() => [...(milestones.data.value ?? [])].sort((a, b) => (a.expected_on || '9999').localeCompare(b.expected_on || '9999')))
const done = computed(() => ordered.value.filter((item) => item.completed).length)
watch(focus, (value) => {
  if (!value) return
  requestAnimationFrame(() => document.getElementById(`milestone-${value}`)?.scrollIntoView({ block: 'center' }))
})
async function act(item: MilestoneResource, action: 'confirm' | 'reopen') {
  try {
    await milestoneAct(item, action)
    showUndo(action === 'confirm' ? '已确认达成' : '已重新打开', () => milestoneAct(item, action === 'confirm' ? 'reopen' : 'confirm'))
    milestones.retry()
  } catch (error) { reportError(error) }
}
async function destroy(item: MilestoneResource) {
  try {
    await removeEntity('milestones', item.id)
    showUndo('已删除', async () => { throw new Error('请到回收站恢复，离线时不会假装已恢复。') })
    milestones.retry()
  } catch (error) { reportError(error) }
}
</script>

<template>
  <div data-testid="mobile-goal">
    <header class="m-subhead"><RouterLink class="m-icon-btn" to="/goals" aria-label="返回">‹</RouterLink><h1>{{ goal.data.value?.name || '目标' }}</h1></header>
    <p v-if="goal.error.value" class="m-error">{{ goal.error.value }}</p>
    <p class="m-kicker">里程碑 {{ done }}/{{ ordered.length }}</p>
    <p v-if="milestones.error.value" class="m-error">{{ milestones.error.value }}</p>
    <ol class="m-card">
      <li v-for="item in ordered" :id="`milestone-${item.id}`" :key="item.id" class="m-mile" :class="{ 'is-focus': focus === item.id }">
        <i class="m-mile__node" :class="{ 'is-on': item.completed }" />
        <div>
          <strong>{{ item.name }}</strong>
          <p class="m-kicker">{{ item.completed ? '已达成' : '未达成' }} · {{ item.expected_on || '没有预期日期' }}</p>
          <p v-if="item.description">{{ item.description }}</p>
          <div class="m-actions">
            <button class="m-ghost" type="button" :disabled="!canWriteF3" @click="editing = item; editor = true">编辑</button>
            <button class="m-ghost" type="button" :disabled="!canWriteF3" @click="act(item, item.completed ? 'reopen' : 'confirm')">{{ item.completed ? '重新打开' : '确认达成' }}</button>
            <button class="m-danger" type="button" :disabled="!canWriteF3" @click="destroy(item)">删除</button>
          </div>
        </div>
      </li>
    </ol>
    <button class="m-primary" type="button" :disabled="!canWriteF3" @click="editing = undefined; editor = true">新建里程碑</button>
    <RecordSheet v-if="editor" kind="milestone" :title="editing ? '编辑里程碑' : '新建里程碑'" :date="app.today" :goal-id="id" :milestone="editing" @close="editor = false" @done="editor = false; milestones.retry()" />
  </div>
</template>
