import { ref, type Ref } from 'vue'

/** 页面只处理反馈和成功后的界面变化，写入锁由 store 持有。 */
export function useWriteFeedback(locked: Readonly<Ref<boolean>>) {
  const actionError = ref('')

  async function runAction(action: () => Promise<boolean>, afterSuccess?: () => void): Promise<void> {
    if (locked.value) return
    actionError.value = ''
    try {
      if (await action()) afterSuccess?.()
    } catch (error) {
      actionError.value = error instanceof Error ? error.message : '操作失败，请稍后重试'
    }
  }

  return { actionError, runAction }
}
