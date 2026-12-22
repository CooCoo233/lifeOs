<script setup lang="ts">
import { Button } from 'ant-design-vue'

withDefaults(defineProps<{
  title: string
  submitText: string
  error?: string
  errorId: string
  disabled?: boolean
  cancelDisabled?: boolean
  stacked?: boolean
  showCancel?: boolean
  embedded?: boolean
  /** 编辑态删除入口文案（如「删除习惯」）；不传则不显示 */
  deleteText?: string
  deleteDisabled?: boolean
}>(), { showCancel: true })
defineEmits<{ submit: []; cancel: []; delete: [] }>()
</script>

<template>
  <form class="editor-form" :class="{ 'editor-form--embedded': embedded }" @submit.prevent="!disabled && $emit('submit')">
    <h3 v-if="!embedded" class="editor-form__title">{{ title }}</h3>
    <div class="editor-form__fields" :class="{ 'editor-form__fields--stacked': stacked }"><slot /></div>
    <div class="editor-form__feedback">
      <p v-if="error" :id="errorId" class="editor-form__error" role="alert">{{ error }}</p>
    </div>
    <div class="editor-form__actions">
      <Button v-if="deleteText" class="editor-form__delete" danger type="text" html-type="button"
        :aria-label="deleteText" :disabled="deleteDisabled ?? disabled" @click="$emit('delete')">{{ deleteText }}</Button>
      <Button v-if="showCancel" html-type="button" aria-label="取消" :disabled="cancelDisabled ?? disabled" @click="$emit('cancel')">取消</Button>
      <Button type="primary" html-type="submit" :aria-label="submitText" :disabled="disabled">{{ submitText }}</Button>
    </div>
  </form>
</template>

<style scoped>
.editor-form {
  padding: var(--space-5);
  background: var(--color-surface);
  border: 1px solid var(--color-line);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-sm);
}

.editor-form__title {
  margin-bottom: var(--space-4);
  font-size: var(--font-size-lg);
}

.editor-form__fields {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-4);
}

.editor-form__fields--stacked {
  grid-template-columns: minmax(0, 1fr);
}

.editor-form__fields :slotted(label) {
  display: grid;
  align-content: start;
  gap: var(--space-1);
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.editor-form__error {
  margin-top: var(--space-2);
  color: var(--color-danger);
  font-size: var(--font-size-sm);
}

.editor-form__actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-2);
  margin-top: var(--space-4);
}
.editor-form__delete { margin-inline-end: auto; }

.editor-form--embedded { padding: 0; border: 0; box-shadow: none; }
.editor-form--embedded .editor-form__feedback {
  display: grid;
  align-content: center;
  min-height: var(--editor-form-action-gap, var(--space-5));
}
.editor-form--embedded .editor-form__error { margin-top: 0; line-height: 1.2; overflow-wrap: anywhere; }
.editor-form--embedded .editor-form__actions {
  position: sticky;
  bottom: -24px;
  z-index: 2;
  margin-top: 0;
  padding-top: var(--space-3);
  padding-bottom: 24px;
  border-top: 1px solid var(--color-line);
  background: var(--color-surface);
}
.editor-form--embedded .editor-form__actions :deep(button) {
  min-width: 80px;
  min-height: 38px;
  border-radius: var(--radius-md);
}
.editor-form--embedded .editor-form__actions :deep(.ant-btn-primary) { min-width: 104px; }
.editor-form--embedded .editor-form__actions :deep(.ant-btn-default) {
  background: var(--color-surface-3);
  border-color: transparent;
}
.editor-form--embedded .editor-form__actions :deep(.editor-form__delete) {
  min-width: 0;
  padding-inline: 14px;
  color: var(--color-danger-deep);
  background: transparent;
  border: 1px dashed color-mix(in srgb, var(--color-danger) 55%, transparent);
  border-radius: var(--radius-md);
}
.editor-form--embedded .editor-form__actions :deep(.editor-form__delete:hover:not(:disabled)) {
  background: var(--color-danger-soft);
  border-color: var(--color-danger);
}

@media (max-width: 640px) {
  .editor-form__fields {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
