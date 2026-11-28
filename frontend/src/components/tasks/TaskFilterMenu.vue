<script setup lang="ts">
import { Popover } from 'ant-design-vue'
import { nextTick, ref, watch } from 'vue'

const open = ref(false)
const trigger = ref<HTMLButtonElement>()
const panel = ref<HTMLElement>()
watch(open, async (visible) => {
  if (!visible) return
  await nextTick()
  requestAnimationFrame(() => {
    if (!open.value) return
    const choice = panel.value?.querySelector<HTMLButtonElement>('button[aria-pressed="true"]')
      ?? panel.value?.querySelector<HTMLButtonElement>('button')
    choice?.focus()
  })
})

function close() {
  open.value = false
  trigger.value?.focus()
}
</script>

<template>
  <Popover v-model:open="open" trigger="click" placement="bottomRight" :arrow="false">
    <template #content>
      <section ref="panel" class="task-filter-menu" aria-label="筛选任务" @keydown.esc.stop="close">
        <h3>筛选任务</h3>
        <p class="task-filter-menu__label">状态</p>
        <slot />
        <div class="task-filter-menu__unavailable">
          <p>截止日期、计划执行日暂不可用</p>
          <p>优先级与所属计划暂不可用</p>
        </div>
      </section>
    </template>
    <button ref="trigger" class="task-filter-menu__trigger" type="button"
      :aria-expanded="open" @keydown.esc.stop="close">
      筛选 <span aria-hidden="true">{{ open ? '▴' : '▾' }}</span>
    </button>
  </Popover>
</template>

<style scoped>
.task-filter-menu__trigger {
  display: inline-flex; align-items: center; justify-content: center; gap: 8px;
  min-width: 125px; height: 32px; padding-inline: 16px;
  border: 1px solid var(--color-line-strong); border-radius: var(--radius-md);
  color: var(--color-text); background: var(--color-surface); cursor: pointer;
}
.task-filter-menu__trigger:hover, .task-filter-menu__trigger[aria-expanded="true"] { background: var(--color-primary-soft); }
.task-filter-menu { width: min(358px, calc(100vw - 56px)); padding: 8px 10px; }
.task-filter-menu h3 { margin-bottom: 10px; font-size: var(--font-size-lg); }
.task-filter-menu__label { margin-bottom: 7px; font-size: var(--font-size-sm); color: var(--color-text-secondary); }
.task-filter-menu :deep(.task-filter-options) { display: flex; flex-wrap: wrap; gap: 8px; }
.task-filter-menu :deep(.task-filter-options > button) {
  min-width: 75px; min-height: 30px; padding-inline: 10px; border: 0; border-radius: var(--radius-pill);
  color: var(--color-text-secondary); background: var(--color-surface-3); font-size: 12px; cursor: pointer;
}
.task-filter-menu :deep(.task-filter-options > button[aria-pressed="true"]) {
  color: var(--color-primary-deep); background: var(--color-primary-soft);
}
.task-filter-menu__unavailable { margin-top: 18px; display: grid; gap: 8px; color: var(--color-text-secondary); font-size: var(--font-size-sm); }
@media (max-width: 600px) { .task-filter-menu__trigger { min-width: 72px; } }
</style>
