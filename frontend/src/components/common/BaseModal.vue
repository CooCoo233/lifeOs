<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, watch } from 'vue'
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
/** 对话框外最近一次获得焦点的控件。新建菜单项点开表单后会被销毁，关闭表单时用它回到打开菜单的按钮。 */
let lastOutside: HTMLElement | null = null
if (typeof document !== 'undefined') {
  document.addEventListener('focusin', (event) => {
    const target = event.target
    if (!(target instanceof HTMLElement) || target === document.body) return
    if (target.closest('[role="dialog"]')) return
    lastOutside = target
  }, true)
}

function visibleDialogs(): HTMLElement[] {
  return [...document.querySelectorAll<HTMLElement>('[role="dialog"]')]
    .filter((node) => node.getClientRects().length > 0)
}

function topDialog(): HTMLElement | undefined {
  const dialogs = visibleDialogs()
  return dialogs[dialogs.length - 1]
}

function editableField(dialog: HTMLElement): HTMLElement | null {
  return dialog.querySelector<HTMLElement>(
    'input:not(:disabled):not([type="hidden"]), textarea:not(:disabled), select:not(:disabled)',
  )
}

function initialFocus(dialog: HTMLElement): HTMLElement {
  const field = editableField(dialog)
  if (field) return field
  const target = dialog.querySelector<HTMLElement>(
    'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
  )
  if (target) return target
  if (!dialog.hasAttribute('tabindex')) dialog.tabIndex = -1
  return dialog
}

function isEditable(node: Element | null): boolean {
  return node instanceof HTMLElement && node.matches('input, textarea, select, [contenteditable="true"]')
}

async function focusInside() {
  if (!trigger && document.activeElement instanceof HTMLElement && document.activeElement !== document.body) {
    trigger = document.activeElement
  }
  await nextTick()
  for (let attempt = 0; attempt < 8; attempt += 1) {
    if (!props.open) return
    const dialog = topDialog()
    if (dialog) {
      const active = document.activeElement
      const inside = dialog.contains(active)
      const field = editableField(dialog)
      // 关闭按钮若先拿到焦点，表单仍应落到可编辑字段；已经在字段上的焦点不抢走。
      if (field && !isEditable(active)) {
        field.focus()
      } else if (!inside) {
        initialFocus(dialog).focus()
      }
      if (dialog.contains(document.activeElement) && (!field || isEditable(document.activeElement) || !dialog.contains(field))) return
      if (dialog.contains(document.activeElement) && field && isEditable(document.activeElement)) return
    }
    await new Promise((resolve) => setTimeout(resolve, 40))
  }
}

let restorePending = false

function restoreTrigger() {
  if (restorePending) return
  restorePending = true
  const el = trigger
  trigger = null
  emit('after-close')
  let attempt = 0
  const tick = () => {
    const remaining = visibleDialogs()
    const connected = el && document.contains(el) ? el : null
    const active = document.activeElement
    const activeOutside = active instanceof HTMLElement
      && active !== document.body
      && document.contains(active)
      && !active.closest('[role="dialog"]')
    // 调用方的 after-close 若已把焦点放到页面控件上，不要再抢回即将被删掉的触发按钮。
    if (remaining.length === 0 && activeOutside && active !== connected) {
      restorePending = false
      return
    }
    // 触发控件还在：回到它。嵌套确认框关闭后，它可能仍在下层对话框里。
    if (connected && (remaining.length === 0 || remaining.some((dialog) => dialog.contains(connected)))) {
      connected.focus()
      restorePending = false
      return
    }
    // 新建菜单项会随菜单销毁。等关闭动画结束、且没有别的对话框时，回到打开菜单的控件。
    if (!connected && remaining.length === 0) {
      if (lastOutside && document.contains(lastOutside) && !lastOutside.closest('[role="dialog"]')) {
        lastOutside.focus()
      }
      restorePending = false
      return
    }
    attempt += 1
    if (attempt < 8) {
      window.setTimeout(tick, 40)
      return
    }
    restorePending = false
  }
  // destroy-on-close 后等一帧再聚焦，避免与 ant Modal 收尾抢焦点。
  void nextTick(tick)
}

const modalKey = `lifeos-modal-${Math.random().toString(36).slice(2)}`

function onDocumentKeydown(event: KeyboardEvent) {
  if (!props.open || !props.keyboard || event.key !== 'Escape' || event.defaultPrevented) return
  const target = event.target
  if (!(target instanceof Element)) return
  const dialog = target.closest('[role="dialog"]')
  if (!dialog || !dialog.classList.contains(modalKey)) return
  if (topDialog() !== dialog) return
  // 焦点在输入框里时，Escape 能冒泡到对话框，但 ant 不会关闭。
  // 内层日期、下拉或表单若已处理 Escape，会 stopPropagation，冒泡到不了 document。
  open.value = false
}

onMounted(() => {
  document.addEventListener('keydown', onDocumentKeydown)
})
onBeforeUnmount(() => {
  document.removeEventListener('keydown', onDocumentKeydown)
})

watch(() => props.open, (isOpen) => {
  if (isOpen) {
    restorePending = false
    void focusInside()
    return
  }
  // 调用方自己的 after-close 可能盖住 ant Modal 的回调，关闭时仍要归还焦点。
  restoreTrigger()
})
</script>

<template>
  <Modal v-model:open="open" :title="title" :width="width" :closable="closable"
    :mask-closable="maskClosable" :keyboard="keyboard" centered destroy-on-close
    transition-name="" mask-transition-name=""
    :after-close="restoreTrigger"
    @after-open-change="(opened: boolean) => { if (opened) void focusInside() }"
    :focus-trigger-after-close="true" :wrap-class-name="`lifeos-modal ${modalKey}`" :footer="$slots.footer ? undefined : null"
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
