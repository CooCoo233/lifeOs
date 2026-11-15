import { ref } from 'vue'

/** 写入锁跟随 store，切换页面不会解锁，旧会话的响应不会更新新会话。 */
export function createSessionWriteLock(getVersion: () => number) {
  const writing = ref(false)

  async function run<T>(request: () => Promise<T>, apply: (result: T) => void): Promise<boolean> {
    if (writing.value) return false
    const version = getVersion()
    writing.value = true
    try {
      const result = await request()
      if (getVersion() !== version) return false
      apply(result)
      return true
    } catch (error) {
      if (getVersion() !== version) return false
      throw error
    } finally {
      if (getVersion() === version) writing.value = false
    }
  }

  function reset(): void {
    writing.value = false
  }

  return { writing, run, reset }
}
