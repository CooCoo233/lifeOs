import { ref } from 'vue'

export const pageError = ref('')
export const undoToast = ref<{ text: string; run?: () => Promise<unknown> } | null>(null)
let timer = 0

export function showUndo(text: string, run: () => Promise<unknown>) {
  undoToast.value = { text, run }
  window.clearTimeout(timer)
  timer = window.setTimeout(() => { undoToast.value = null }, 4000)
}

export function dismissUndo() {
  window.clearTimeout(timer)
  undoToast.value = null
}

export function reportError(error: unknown, fallback = '没有完成，请重试') {
  pageError.value = error instanceof Error ? error.message : fallback
}

let sheetLocks = 0
export function lockSheetBody() {
  sheetLocks += 1
  document.body.style.overflow = 'hidden'
  return () => {
    sheetLocks = Math.max(0, sheetLocks - 1)
    if (sheetLocks === 0) document.body.style.overflow = ''
  }
}

/** 纯提示（无撤销动作），如系统推荐添加成功。 */
export function showToast(text: string) {
  undoToast.value = { text }
  window.clearTimeout(timer)
  timer = window.setTimeout(() => { undoToast.value = null }, 3200)
}
