import { computed, onScopeDispose, shallowRef, watch } from 'vue'
import { isValidDateString } from '@/utils/date'

export function validateFormName(value: string, label: string): string | undefined {
  const name = value.trim()
  if (!name) return `请输入${label}。`
  if ([...name].length > 40 || name.includes('\0')) return `${label}须为 1～40 个有效字符。`
}

export function isOrderedFormDateRange(start: string, end: string): boolean {
  return isValidDateString(start) && isValidDateString(end) && end >= start
}

/** A previous form instance cannot release the lock or update the replacement form. */
export function useFormSubmission(scope: () => unknown) {
  const pending = shallowRef<symbol>()
  const reset = () => { pending.value = undefined }
  watch(scope, reset, { flush: 'sync' })
  onScopeDispose(reset)

  async function run(submit: (isCurrent: () => boolean) => Promise<void>) {
    if (pending.value) return
    const token = Symbol()
    const isCurrent = () => pending.value === token
    pending.value = token
    try { await submit(isCurrent) }
    finally { if (isCurrent()) reset() }
  }

  return { busy: computed(() => pending.value !== undefined), run }
}
