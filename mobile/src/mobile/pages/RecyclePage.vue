<script setup lang="ts">
import { computed, onMounted, onScopeDispose, ref, watch } from 'vue'
import { f3Mode } from '@/config/api'
import { useVersionedWorkspace, useWorkspaceQuery } from '@/stores/versionedWorkspace'
import { purgeEntity, restoreEntity } from '@/mobile/actions'
import { reportError, showUndo } from '@/mobile/feedback'
import { retentionDays } from '@/mobile/logic'
import { useDelayedFlag } from '@/mobile/delayed'
import { useEdgeSpring } from '@/mobile/spring'
import SwipeRow from '@/mobile/parts/SwipeRow.vue'
import BottomSheet from '@/mobile/parts/BottomSheet.vue'
import type { EntityKind, RecycleItem } from '@/types/recycleBin'

const modern = f3Mode !== 'legacy'
const workspace = useVersionedWorkspace()
const list = useWorkspaceQuery(() => modern ? 'recycle' : '', workspace.recycled)
const filter = ref<'all' | 'habits' | 'plans' | 'tasks' | 'goals' | 'long'>('all')
const confirm = ref<RecycleItem[] | null>(null)
const renameItem = ref<RecycleItem | null>(null)
const newName = ref('')
const skeleton = useDelayedFlag(() => modern && !list.data.value && !list.error.value)
const labels: Partial<Record<EntityKind, string>> = {
  habits: '习惯', 'legacy-plans': '计划', tasks: '任务', goals: '目标', plans: '长期计划', milestones: '里程碑', phases: '阶段',
}
const groups = [
  ['all', '全部'], ['habits', '习惯'], ['plans', '计划'], ['tasks', '任务'], ['goals', '目标'], ['long', '长期计划'],
] as const
function matches(item: RecycleItem, id = filter.value) {
  if (id === 'all') return true
  if (id === 'habits') return item.kind === 'habits'
  if (id === 'plans') return item.kind === 'legacy-plans'
  if (id === 'tasks') return item.kind === 'tasks'
  if (id === 'goals') return item.kind === 'goals'
  return item.kind === 'plans'
}
const rows = computed(() => (list.data.value ?? []).filter((item) => matches(item)))
function count(id: typeof filter.value) {
  return (list.data.value ?? []).filter((item) => matches(item, id)).length
}
async function restore(item: RecycleItem, renamed?: string) {
  if (item.name_conflict && !renamed) {
    renameItem.value = item
    newName.value = `${item.name}（恢复）`
    return
  }
  try {
    await restoreEntity(item.kind, item.id, item.revision, renamed)
    renameItem.value = null
    showUndo('已恢复', async () => { throw new Error('恢复已经提交。若要再次删除，请回到原列表。') })
    list.retry()
  } catch (error) { reportError(error) }
}
async function purge(item: RecycleItem) {
  try {
    await purgeEntity(item.kind, item.id, item.revision)
    list.retry()
  } catch (error) { reportError(error) }
}
async function clearAll() {
  const batch = confirm.value
  confirm.value = null
  if (!batch) return
  for (const item of batch) {
    if (!item.can_purge) { reportError(new Error(`${item.name} 还不能彻底删除`)); continue }
    await purge(item)
  }
}

/* 以下为纯展示：分类胶囊的果冻选中层（双弹簧）与行图标/剩余天数文案。 */
const track = ref<HTMLElement>()
const edges = ref<{ left: number; right: number } | null>(null)
const reduced = ref(false)
const spring = useEdgeSpring(edges, reduced)
function measure() {
  const root = track.value
  if (!root) return
  const index = groups.findIndex(([id]) => id === filter.value)
  const cell = root.querySelectorAll<HTMLElement>('.trash-cat')[index]
  if (!cell) return
  const box = root.getBoundingClientRect()
  const item = cell.getBoundingClientRect()
  edges.value = { left: item.left - box.left, right: item.right - box.left }
}
let media: MediaQueryList | undefined
onMounted(() => {
  media = window.matchMedia('(prefers-reduced-motion: reduce)')
  const sync = () => { reduced.value = media?.matches === true }
  sync()
  media.addEventListener('change', sync)
  measure()
  const observer = new ResizeObserver(measure)
  if (track.value) observer.observe(track.value)
  onScopeDispose(() => {
    media?.removeEventListener('change', sync)
    observer.disconnect()
  })
})
watch([filter, () => list.data.value], () => requestAnimationFrame(measure))
const pillStyle = computed(() => spring.left.value === 0 && spring.right.value === 0 && !edges.value
  ? { opacity: 0 }
  : { transform: `translateX(${spring.left.value}px)`, width: `${Math.max(0, spring.right.value - spring.left.value)}px` })
const tones: Partial<Record<EntityKind, string>> = {
  habits: 'g', 'legacy-plans': 'b', tasks: 'b', goals: 'a', plans: 'b', milestones: 'g', phases: 'a',
}
const icons: Partial<Record<EntityKind, string>> = {
  habits: 'm5 12.5 4.5 4.5L19 7.5',
  'legacy-plans': 'M4 6.5h16M8 3.5v4M16 3.5v4M5.5 5h13a1.5 1.5 0 0 1 1.5 1.5V19a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 19V6.5A1.5 1.5 0 0 1 5.5 5Z',
  tasks: 'M4 6.5h16M4 12h16M4 17.5h10',
  goals: 'M12 20a8 8 0 1 1 0-16 8 8 0 0 1 0 16Zm0-4.5a3.5 3.5 0 1 1 0-7 3.5 3.5 0 0 1 0 7Z',
  plans: 'M5 19V6a2 2 0 0 1 2-2h4v15H7a2 2 0 0 1-2-2Zm14 0V6a2 2 0 0 0-2-2h-4v15h4a2 2 0 0 0 2-2Z',
  milestones: 'M5 21V4m0 1h11l-2.5 3.5L16 12H5',
  phases: 'M4 19V5m0 7h9m0 0V5m0 14v-7m7 7V5',
}
function daysLeft(item: RecycleItem): number | null {
  return retentionDays(item.eligible_at, Date.now())
}
</script>

<template>
  <div data-testid="mobile-recycle">
    <header class="subpage-head">
      <RouterLink class="m-back" to="/me" aria-label="返回">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m14.5 5-7 7 7 7" /></svg>
      </RouterLink>
      <h1>回收站</h1>
      <button v-if="modern && rows.length" class="clear-btn" type="button" @click="confirm = rows">{{ filter === 'all' ? '清空回收站' : '清空该分类' }}</button>
    </header>
    <section v-if="!modern" class="m-card legacy-card">
      <span class="tile tone-a" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4.5 6.5h15M9.5 6V4.5h5V6M7 6.5l.8 13h8.4l.8-13" /></svg>
      </span>
      <h2>当前工作区没有回收站</h2>
      <p>当前工作区使用原有接口。删除会直接提交到原来的删除接口，没有回收站列表，这里不会编造已删除项目。</p>
    </section>
    <template v-else>
      <p class="trash-intro">删除后保留 30 天，到期自动彻底删除。历史记录和已保存快照不受影响。</p>
      <div class="trash-cats">
        <div ref="track" class="trash-cats-track" role="group" aria-label="回收站分类">
          <span class="trash-cat-pill" :style="pillStyle" aria-hidden="true" />
          <button
            v-for="[id, label] in groups"
            :key="id"
            class="trash-cat"
            :class="{ 'on-pill': filter === id }"
            type="button"
            :aria-pressed="filter === id"
            :aria-label="`${label}，共 ${count(id)} 项`"
            @click="filter = id"
          >
            <span>{{ label }}</span><span class="trash-cat-count">{{ count(id) }}</span>
          </button>
        </div>
      </div>
      <p v-if="list.error.value" class="m-error">{{ list.error.value }} <button type="button" @click="list.retry()">重试</button></p>
      <div v-else-if="skeleton" class="m-skeleton"><i /><i /></div>
      <section v-else-if="!rows.length" class="m-card big-empty">
        <span class="tile" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4.5 6.5h15M9.5 6V4.5h5V6M7 6.5l.8 13h8.4l.8-13" /></svg>
        </span>
        <h2>{{ filter === 'all' ? '回收站是空的' : '这个分类是空的' }}</h2>
        <p>删掉的内容会在保留期内出现，保留 30 天，后悔了还能捡回来。</p>
      </section>
      <div v-else class="m-card m-rows trash-list">
        <SwipeRow
          v-for="item in rows"
          :key="item.kind + item.id"
          :title="item.name"
          :actions="[{ id: 'restore', label: '恢复', tone: 'restore' }, { id: 'purge', label: '彻底删除', tone: 'purge' }]"
          @action="(id) => id === 'purge' ? confirm = [item] : restore(item)"
        >
          <div class="trash-row">
            <span class="tile" :class="`tone-${tones[item.kind] ?? 's'}`" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path :d="icons[item.kind] ?? icons.tasks" /></svg>
            </span>
            <span class="body">
              <span class="name">{{ item.name }}</span>
              <span class="meta">
                {{ labels[item.kind] || item.kind }} ·
                <span v-if="daysLeft(item) === null">保留天数未知</span>
                <span v-else :class="{ soon: (daysLeft(item) ?? 99) <= 7 }">还剩 {{ daysLeft(item) }} 天</span>
              </span>
              <span class="trash-actions">
                <button class="trash-restore" type="button" @click.stop="restore(item)">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4.7 8.4A8.5 8.5 0 1 1 3.6 13M12 8v4.5l3 1.8" /></svg>恢复
                </button>
                <button class="trash-purge" type="button" @click.stop="confirm = [item]">彻底删除</button>
              </span>
            </span>
          </div>
        </SwipeRow>
      </div>
    </template>
    <BottomSheet v-if="renameItem" title="已有同名条目" @close="renameItem = null">
      <p class="sheet-text">已有同名{{ labels[renameItem.kind] || '' }}，直接恢复会重复。改个名字再恢复，或取消。</p>
      <input v-model="newName" class="m-input" type="text" maxlength="40" aria-label="恢复后的名称" />
      <div class="m-actions">
        <button class="m-ghost" type="button" @click="renameItem = null">取消</button>
        <button class="m-primary" type="button" :disabled="!newName.trim()" @click="restore(renameItem, newName.trim())">改名恢复</button>
      </div>
    </BottomSheet>
    <BottomSheet v-if="confirm" title="确认清空" @close="confirm = null">
      <p class="sheet-text">{{ confirm.length === 1 ? `彻底删除「${confirm[0].name}」？此操作不能撤销。` : `只清空当前范围的 ${confirm.length} 项，其他分类不受影响。不能彻底删除的项会留下来。` }}</p>
      <div class="m-actions">
        <button class="m-ghost" type="button" @click="confirm = null">取消</button>
        <button class="m-danger" type="button" @click="clearAll">确认</button>
      </div>
    </BottomSheet>
  </div>
</template>

<style scoped>
/* 回收站：分类胶囊果冻选中 + 左滑恢复/彻底删除（原型 .trash-* / .clear-btn / .big-empty 取值） */
.subpage-head { display: flex; align-items: center; gap: 12px; padding: 8px 2px 18px; }
.subpage-head h1 { font-size: 22px; font-weight: 700; letter-spacing: -0.01em; }
.clear-btn {
  flex: none; min-height: 38px; margin-left: auto; padding: 8px 4px;
  color: var(--red); font-size: 13.5px; font-weight: 700;
}
.trash-intro { margin: -6px 4px 14px; color: var(--ink-2); font-size: 13.5px; line-height: 1.8; }

/* 分类胶囊贴边横滑；选中背景是独立一层主题色胶囊，弹簧驱动它流过去，
   压在按钮底色之上、文字之下 */
.trash-cats {
  margin: 0 -18px 12px; padding: 4px 18px 8px;
  overflow-x: auto; overflow-y: hidden; scrollbar-width: none;
  -webkit-overflow-scrolling: touch; overscroll-behavior-x: contain;
}
.trash-cats::-webkit-scrollbar { display: none; }
.trash-cats-track { position: relative; display: flex; gap: 8px; width: max-content; }
.trash-cat-pill {
  position: absolute; left: 0; top: 0; z-index: 1; height: 40px;
  border-radius: 999px; background: var(--primary); box-shadow: var(--seg-shadow);
  pointer-events: none; will-change: transform, width;
}
.trash-cat {
  position: relative; display: inline-flex; align-items: center; gap: 6px; flex: none;
  height: 40px; min-height: 40px; padding: 0 8px 0 15px;
  border: 1px solid var(--line); border-radius: 999px;
  background: var(--card); color: var(--ink-2);
  font-size: 13.5px; font-weight: 600; white-space: nowrap;
  transition: color 0.18s ease;
}
.trash-cat > span { position: relative; z-index: 2; }
.trash-cat-count {
  display: inline-grid; min-width: 22px; height: 22px; padding: 0 6px; place-items: center;
  border-radius: 999px; background: var(--surface-2); color: var(--ink-2);
  font-size: 11.5px; font-weight: 700; font-variant-numeric: tabular-nums;
  transition: background 0.18s ease, color 0.18s ease;
}
.trash-cat.on-pill { color: var(--on-primary); font-weight: 700; }
.trash-cat.on-pill .trash-cat-count {
  background: color-mix(in srgb, var(--on-primary) 20%, transparent); color: var(--on-primary);
}
.trash-cat:focus-visible { outline: none; }
.trash-cat:focus-visible::after {
  content: ""; position: absolute; inset: -3px; z-index: 3;
  border: 2px solid var(--primary); border-radius: 999px; pointer-events: none;
}

.trash-row { display: flex; gap: 13px; padding: 14px 16px; background: var(--card); }
.trash-list :deep(.m-swipe + .m-swipe) .trash-row { border-top: 1px solid var(--surface-2); }
.tile { display: grid; width: 44px; height: 44px; flex: none; place-items: center; border-radius: 14px; }
.tile svg { width: 22px; height: 22px; }
.tone-g { background: var(--primary-soft); color: var(--primary); }
.tone-b { background: var(--tile-blue); color: var(--blue); }
.tone-a { background: var(--tile-amber); color: var(--amber); }
.tone-s { background: var(--surface-2); color: var(--ink-2); }
.body { flex: 1; min-width: 0; }
.name { display: block; font-size: 15.5px; font-weight: 600; line-height: 1.35; overflow-wrap: anywhere; }
.meta { display: block; margin-top: 3px; color: var(--ink-2); font-size: 12.5px; line-height: 1.55; }
.meta .soon { color: var(--red); font-weight: 700; }
.trash-actions { display: flex; gap: 8px; margin-top: 11px; }
.trash-actions button {
  display: inline-flex; align-items: center; gap: 5px; min-height: 37px;
  padding: 8px 15px; border-radius: 999px; font-size: 13px; font-weight: 700;
}
.trash-actions button svg { width: 15px; height: 15px; }
.trash-restore { background: var(--primary-soft); color: var(--primary-ink); }
.trash-purge { background: var(--now-soft); color: var(--red); }

.big-empty { padding: 42px 26px 38px; text-align: center; }
.big-empty .tile {
  width: 72px; height: 72px; margin: 0 auto 16px; border-radius: 50%;
  background: var(--surface-2); color: var(--ink-3);
}
.big-empty .tile svg { width: 32px; height: 32px; }
.big-empty h2 { font-size: 16.5px; }
.big-empty p { margin-top: 6px; color: var(--ink-2); font-size: 13.5px; line-height: 1.8; }

.legacy-card { padding: 22px 20px; }
.legacy-card .tile { width: 58px; height: 58px; margin-bottom: 16px; border-radius: 18px; }
.legacy-card .tile svg { width: 29px; height: 29px; }
.legacy-card h2 { margin-bottom: 7px; font-size: 18px; }
.legacy-card p { color: var(--ink-2); font-size: 13.5px; line-height: 1.8; }
.sheet-text { color: var(--ink-2); font-size: 14px; line-height: 1.75; }

@media (prefers-reduced-motion: reduce) {
  .trash-cat, .trash-cat-count { transition: none; }
}
</style>
