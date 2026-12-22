<script setup lang="ts">
import { computed, nextTick, watch } from 'vue'
import { Modal } from 'ant-design-vue'
const props = withDefaults(defineProps<{
  open: boolean
  title: string
  width?: number | string
  closable?: boolean
  maskClosable?: boolean
  keyboard?: boolean
  bodyMaxHeight?: string
}>(), { width: 640, closable: true, maskClosable: true, keyboard: true })
const emit = defineEmits<{ 'update:open': [open: boolean]; 'after-close': [] }>()
const open = computed({ get: () => props.open, set: (value: boolean) => emit('update:open', value) })
// 焦点进入、Tab 哨兵、焦点恢复与滚动锁定由 Modal 生命周期管理。
// 打开后若焦点仍在触发按钮上，把焦点移进对话框，Escape 和后续关闭才能从对话框内生效。
let trigger: HTMLElement | null = null
async function focusInside() {
  if (!trigger && document.activeElement instanceof HTMLElement) trigger = document.activeElement
  if (!open) return
  await nextTick()
  for (let i = 0; i < 8; i += 1) {
    const dialog = [...document.querySelectorAll<HTMLElement>('[role="dialog"]')].find((node) => node.getClientRects().length > 0)
    if (dialog) {
      if (!dialog.contains(document.activeElement)) {
        const target = dialog.querySelector<HTMLElement>('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')
        const focusable = target ?? dialog
        if (!focusable.hasAttribute('tabindex') && focusable === dialog) dialog.tabIndex = -1
        focusable.focus()
      }
      if (dialog.contains(document.activeElement)) return
    }
    await new Promise((resolve) => setTimeout(resolve, 40))
  }
}
watch(() => props.open, async (open) => {
  if (open) await focusInside()
})
</script>

<template>
  <Modal v-model:open="open" :title="title" :width="width" :closable="closable"
    :mask-closable="maskClosable" :keyboard="keyboard" centered destroy-on-close
    transition-name="" mask-transition-name=""
    :after-close="() => { emit('after-close'); trigger?.focus(); trigger = null }" @after-open-change="(opened: boolean) => { if (opened) void focusInside() }"
    :focus-trigger-after-close="true" wrap-class-name="lifeos-modal" :footer="$slots.footer ? undefined : null"
    :mask-style="{ background: 'rgba(var(--color-overlay-rgb), .36)' }"
    :body-style="{ maxHeight: bodyMaxHeight ?? 'min(60vh, 540px)', overflowY: 'auto' }">
    <template #closeIcon><span aria-hidden="true">✕</span></template>
    <slot />
    <template v-if="$slots.footer" #footer><slot name="footer" /></template>
  </Modal>
</template>

<style>
.lifeos-modal:has(.editor-form) .ant-modal-title {
  font-size: var(--font-size-xl);
}

/* Give moving fields room inside the scrollport without moving or narrowing the form. */
.lifeos-modal .ant-modal-body:has(form, .base-date-picker) {
  --field-motion-gutter: 8px;
  margin-inline: calc(-1 * var(--field-motion-gutter));
  padding-inline: var(--field-motion-gutter);
}

/* 通过公开 wrapClassName 限定范围，不依赖 DOM 层级或子元素顺序。 */
@media (max-width: 640px) {
.lifeos-modal {
  display: flex;
  align-items: flex-end;
}
.lifeos-modal .ant-modal {
  top: 0;
  width: 100vw;
  max-width: 100vw;
  margin: 0;
  padding-bottom: 0;
}
.lifeos-modal .ant-modal-content {
  border-radius: var(--radius-lg) var(--radius-lg) 0 0;
}
}
</style>
