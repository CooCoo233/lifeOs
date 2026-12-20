<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Button, Input } from 'ant-design-vue'
import type { RouteLocationRaw } from 'vue-router'
import BaseBadge from '@/components/common/BaseBadge.vue'
import SectionCard from '@/components/common/SectionCard.vue'
import BaseSelect from '@/components/common/BaseSelect.vue'
import { canWriteF3 } from '@/config/api'
import { useFormSubmission } from '@/composables/useFormSubmission'
import { relationPageSize, type RelationLookup, type RelationOption } from '@/composables/useRelationCandidates'
import { useAuthStore } from '@/stores/auth'
import { taskStatusLabels } from '@/stores/taskV2'
import { workspaceError } from '@/stores/versionedWorkspace'

type Relation = RelationOption & { status?: string; phaseId?: string | null; to?: RouteLocationRaw }
const props = defineProps<{
  scope: string; title: string; entityLabel: string; rows?: Relation[]; readError?: string; options?: RelationOption[]; phases?: RelationOption[]
  loadOptions?: RelationLookup
  change?: (id: string, linked: boolean, phase?: string | null, previous?: string | null) => Promise<{ kind: string; error?: unknown }>
}>()
const target = ref('')
const search = ref('')
const candidates = ref<RelationOption[]>()
const active = ref(false)
const offset = ref(0)
const more = ref(false)
const error = ref('')
const auth = useAuthStore()
const scope = () => `${auth.sessionId}:${props.scope}`
const { busy, run } = useFormSubmission(scope)
const choices = computed(() => (candidates.value ?? props.options ?? [])
  .filter(item => !props.rows?.some(row => row.id === item.id)))
const canLink = computed(() => choices.value.some(item => item.id === target.value))
function statusLabel(status: string) {
  return taskStatusLabels[status as keyof typeof taskStatusLabels] ?? status
}
watch(scope, () => {
  target.value = ''
  search.value = ''
  candidates.value = undefined
  active.value = false
  offset.value = 0
  more.value = false
  error.value = ''
}, { flush: 'sync' })

async function lookup(at = 0) {
  const load = props.loadOptions
  if (!canWriteF3 || !load) return
  await run(async (isCurrent) => {
    error.value = ''
    try {
      const page = await load(search.value.trim(), at)
      if (!isCurrent()) return
      candidates.value = page.items
      more.value = page.more
      offset.value = at
      target.value = ''
    } catch (failure) { if (isCurrent()) error.value = workspaceError(failure) }
  })
}

async function save(id: string, linked: boolean, phase?: string | null, previous?: string | null) {
  const change = props.change
  if (!canWriteF3 || !change || !id || (linked && previous === undefined && !canLink.value)) return
  await run(async (isCurrent) => {
    error.value = ''
    try {
      const result = await change(id, linked, phase, previous)
      if (!isCurrent()) return
      if (result.kind === 'confirmed') target.value = ''
      else error.value = workspaceError(result.error)
    } catch (failure) { if (isCurrent()) error.value = workspaceError(failure) }
  })
}

function savePhase(event: Event, row: Relation) {
  const form = event.currentTarget
  if (!(form instanceof HTMLFormElement)) return
  const phase = new FormData(form).get('phase')
  if (typeof phase === 'string') void save(row.id, true, phase || null, row.phaseId ?? null)
}
</script>

<template>
  <SectionCard :title="title" class="planning-relations">
    <p v-if="!rows" :role="readError ? 'alert' : 'status'">关联信息未知{{ readError ? '。' + readError : '' }}</p>
    <p v-else-if="!rows.length">无关联</p>
    <ul v-else class="relations">
      <li v-for="row in rows" :key="row.id" :data-entity-id="row.id">
        <div class="relation__identity">
          <RouterLink v-if="row.to" class="relation__name" :to="row.to">{{ row.name }}</RouterLink>
          <strong v-else class="relation__name">{{ row.name }}</strong>
          <div class="relation__meta">
            <span>{{ entityLabel }}</span>
            <BaseBadge v-if="row.status">{{ statusLabel(row.status) }}</BaseBadge>
            <span v-if="phases && row.phaseId">阶段 · {{ phases.find(phase => phase.id === row.phaseId)?.name ?? '已关联阶段' }}</span>
          </div>
        </div>
        <Button v-if="canWriteF3 && change" class="planning-relations__unlink" danger :disabled="busy"
          @click="save(row.id, false)">解除关联</Button>
        <form v-if="phases && canWriteF3 && change" :key="row.phaseId ?? ''" class="relation__phase relation__fields"
          @submit.prevent="savePhase($event, row)">
          <BaseSelect name="phase" :model-value="row.phaseId ?? ''" :label="`阶段 · ${row.name}`" :disabled="busy"
            :options="[{ value: '', label: '未分阶段' }, ...phases.map(phase => ({ value: phase.id, label: phase.name }))]" />
          <Button html-type="submit" :disabled="busy">保存阶段</Button>
        </form>
      </li>
    </ul>
    <template v-if="canWriteF3 && change && rows">
      <Button v-if="!active" @click="active = true; lookup()">选择已有记录</Button>
      <div v-else class="relation__picker">
        <form v-if="loadOptions" class="relation__fields" @submit.prevent="lookup()">
          <Input v-model:value="search" aria-label="按名称筛选" placeholder="按名称筛选" />
          <Button html-type="submit" :disabled="busy">查询</Button>
          <div v-if="offset || more" class="relation__pagination">
            <Button v-if="offset" :disabled="busy" @click="lookup(offset - relationPageSize)">上一批</Button>
            <Button v-if="more" :disabled="busy" @click="lookup(offset + relationPageSize)">下一批</Button>
          </div>
        </form>
        <form class="relation__fields" @submit.prevent="save(target, true)">
          <BaseSelect v-model="target" :label="`选择${title}`"
            :options="[{ value: '', label: '请选择', disabled: true }, ...choices.map(item => ({ value: item.id, label: item.name }))]" />
          <Button html-type="submit" :disabled="busy || !canLink">关联</Button>
        </form>
      </div>
    </template>
    <p v-if="error" role="alert">{{ error }}</p>
  </SectionCard>
</template>

<style scoped>
.planning-relations { --control-height: 40px; min-height: 160px; }
.planning-relations > p { color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.planning-relations [role="alert"] { margin-top: 10px; color: var(--color-danger-deep); }
.relations { display: grid; gap: 10px; margin-block: 4px 14px; padding: 0; list-style: none; }
.relations li, .relation__fields {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 10px;
}
.relations li {
  padding: 12px 14px; border: 1px solid var(--color-line-soft); border-radius: 18px;
  background: linear-gradient(135deg, var(--color-surface), color-mix(in srgb, var(--color-primary-soft) 26%, var(--color-surface)));
}
.relation__fields { grid-template-columns: minmax(0, 1fr) 86px; }
.relation__name { display: block; font-weight: 600; overflow-wrap: anywhere; }
.relation__meta { display: flex; flex-wrap: wrap; align-items: center; gap: 3px 8px; margin-top: 3px; color: var(--color-text-secondary); font-size: var(--font-size-xs); }
.relation__picker { display: grid; gap: 8px; margin-top: 8px; }
.relation__pagination { display: flex; gap: 8px; }
.relation__phase, .relation__pagination { grid-column: 1 / -1; }
.relation__fields :deep(.ant-input), .planning-relations :deep(.ant-btn) {
  min-height: var(--control-height);
  border-radius: var(--radius-md);
}
.relation__fields :deep(.ant-select-single .ant-select-selector) { height: var(--control-height); }
.relation__fields :deep(.ant-select-single .ant-select-selection-item) { line-height: calc(var(--control-height) - 2px); }
.planning-relations__unlink:not(:disabled) {
  color: var(--color-danger-deep);
  border-color: color-mix(in srgb, var(--color-danger) 44%, var(--color-line));
  background: var(--color-surface);
}
.planning-relations__unlink:not(:disabled):is(:hover, :focus-visible) {
  color: var(--color-danger-deep);
  border-color: var(--color-danger);
  background: var(--color-danger-soft);
}
</style>
