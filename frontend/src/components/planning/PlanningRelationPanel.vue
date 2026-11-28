<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { RouteLocationRaw } from 'vue-router'
import SectionCard from '@/components/common/SectionCard.vue'
import BaseSelect from '@/components/common/BaseSelect.vue'
import { canWriteF3 } from '@/config/api'
import { useFormSubmission } from '@/composables/useFormSubmission'
import { relationPageSize, type RelationLookup, type RelationOption } from '@/composables/useRelationCandidates'
import { useAuthStore } from '@/stores/auth'
import { workspaceError } from '@/stores/versionedWorkspace'

type Relation = RelationOption & { status?: string; phaseId?: string | null; to?: RouteLocationRaw }
const props = defineProps<{
  scope: string; title: string; rows?: Relation[]; readError?: string; options?: RelationOption[]; phases?: RelationOption[]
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
        <RouterLink v-if="row.to" :to="row.to">{{ row.name }}</RouterLink>
        <span v-else>{{ row.name }}</span>
        <span v-if="row.status"> · {{ row.status }}</span>
        <span v-if="phases && row.phaseId"> · {{ phases.find(phase => phase.id === row.phaseId)?.name ?? '已关联阶段' }}</span>
        <form v-if="phases && canWriteF3 && change" :key="row.phaseId ?? ''"
          @submit.prevent="savePhase($event, row)">
          <BaseSelect name="phase" :model-value="row.phaseId ?? ''" :label="`阶段 · ${row.name}`" :disabled="busy"
            :options="[{ value: '', label: '未分阶段' }, ...phases.map(phase => ({ value: phase.id, label: phase.name }))]" />
          <button type="submit" :disabled="busy">保存阶段</button>
        </form>
        <button v-if="canWriteF3 && change" class="planning-relations__unlink" type="button" :disabled="busy" @click="save(row.id, false)">解除关联</button>
      </li>
    </ul>
    <template v-if="canWriteF3 && change && rows">
      <button v-if="!active" type="button" @click="active = true; lookup()">选择已有记录</button>
      <template v-else>
        <form v-if="loadOptions" @submit.prevent="lookup()">
          <label>按名称筛选 <input v-model="search" /></label>
          <button type="submit" :disabled="busy">查询</button>
          <button v-if="offset" type="button" :disabled="busy" @click="lookup(offset - relationPageSize)">上一批</button>
          <button v-if="more" type="button" :disabled="busy" @click="lookup(offset + relationPageSize)">下一批</button>
        </form>
        <form @submit.prevent="save(target, true)">
          <BaseSelect v-model="target" :label="`选择${title}`"
            :options="[{ value: '', label: '请选择', disabled: true }, ...choices.map(item => ({ value: item.id, label: item.name }))]" />
          <button type="submit" :disabled="busy || !canLink">关联</button>
        </form>
      </template>
    </template>
    <p v-if="error" role="alert">{{ error }}</p>
  </SectionCard>
</template>

<style scoped>
.planning-relations { min-height: 160px; }
.relations { padding: 0; list-style: none; overflow-wrap: anywhere; }
.relations li { display: flex; align-items: center; flex-wrap: wrap; gap: 7px 12px; margin-block: .5rem; }
.relations li form { flex: 1 0 100%; justify-content: flex-end; }
form { display: flex; gap: .5rem; flex-wrap: wrap; margin-block: .4rem; }
label { display: flex; align-items: center; gap: 5px; flex-wrap: wrap; }
.base-select { width: min(190px, 100%); }
:is(input, button) { max-width: 100%; min-height: 34px; padding: 5px 12px; border: 1px solid var(--color-line); border-radius: 9px; color: var(--color-text); background: var(--color-surface); }
button { cursor: pointer; font-size: var(--font-size-sm); }
button:disabled { opacity: .6; cursor: default; }
.planning-relations__unlink { margin-inline-start: auto; color: var(--color-danger-deep); border-color: transparent; }
</style>
