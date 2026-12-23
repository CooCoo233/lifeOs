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
// 打开后把焦点移进可见对话框；关闭后回到打开前的触发元素。Tab 循环与滚动锁定仍由 ant Modal 负责。
let trigger: HTMLElement | null = null

function visibleDialog(): HTMLElement | undefined {
  return [...document.querySelectorAll<HTMLElement>('[role="dialog"]')]
    .find((node) => node.getClientRects().length > 0)
}

async function focusInside() {
  if (!trigger && document.activeElement instanceof HTMLElement) trigger = document.activeElement
  await nextTick()
  for (let attempt = 0; attempt < 8; attempt += 1) {
    if (!props.open) return
    const dialog = visibleDialog()
    if (dialog) {
      if (!dialog.contains(document.activeElement)) {
        const target = dialog.querySelector<HTMLElement>(
          'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
        )
        const focusable = target ?? dialog
        if (focusable === dialog && !dialog.hasAttribute('tabindex')) dialog.tabIndex = -1
        focusable.focus()
      }
      if (dialog.contains(document.activeElement)) return
    }
    await new Promise((resolve) => setTimeout(resolve, 40))
  }
}

function restoreTrigger() {
  const el = trigger
  trigger = null
  emit('after-close')
  // destroy-on-close 后等一帧再聚焦，避免与 ant Modal 收尾抢焦点。
  void nextTick(() => {
    if (el && document.contains(el)) el.focus()
  })
}

watch(() => props.open, (isOpen) => {
  if (isOpen) void focusInside()
})
</script>

<template>
  <Modal v-model:open="open" :title="title" :width="width" :closable="closable"
    :mask-closable="maskClosable" :keyboard="keyboard" centered destroy-on-close
    transition-name="" mask-transition-name=""
    :after-close="restoreTrigger"
    @after-open-change="(opened: boolean) => { if (opened) void focusInside() }"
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
