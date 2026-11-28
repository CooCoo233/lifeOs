import { computed, ref } from 'vue'
import type { DateString } from '@/types'
import { ApiError, CreateProtocolUnavailableError, UnconfirmedWriteError } from '@/utils/apiClient'
import type { CreateReceipt } from '@/utils/apiClient'
import { createBlockReasons, createIntentStorageKey, fingerprintCreate, readCreateIntent } from './createIntent'
import type { CreateIntent, CreateOperation } from './createIntent'

type Recheck = (isCurrent: () => boolean) => Promise<boolean>
type Recovery = { reason: string; checked: boolean; readError?: string; date?: string }
type CreateRecovery = Recovery & { create: 'retry' | 'expired' | 'blocked' }

/** 写入锁跟随 store，切换页面不会解锁，旧会话的响应不会更新新会话。 */
export function createSessionWriteLock(getVersion: () => number, notifyChange: () => void,
  creation: { operation: CreateOperation; owner: () => number | undefined; reconcile: (date?: DateString) => Recheck }) {
  const writing = ref(false)
  const recovery = ref<Recovery>()
  const createRecovery = ref<CreateRecovery>()
  const intent = ref<CreateIntent>()
  const createDate = computed(() => intent.value?.date)
  const canRetryCreate = computed(() => createRecovery.value?.create === 'retry')
  const creationBlocked = computed(() => Boolean(createRecovery.value && (!canRetryCreate.value || createRecovery.value.readError)))
  let recheck: Recheck | undefined

  function storageKey(): string | undefined {
    const owner = creation.owner()
    return owner === undefined ? undefined : createIntentStorageKey(owner, creation.operation)
  }

  function showCreateRecovery(current: CreateIntent, reason?: string) {
    createRecovery.value = {
      reason: reason ?? (current.block ? createBlockReasons[current.block] : '尚未收到原提交的有效确认。'),
      date: current.date,
      checked: false,
      create: current.block === 'expired' ? 'expired' : current.block ? 'blocked' : 'retry',
    }
  }

  async function runCreate<B extends object, T>(date: DateString | undefined,
    build: (originalDate: DateString | undefined) => B,
    request: (body: B, key: string) => Promise<CreateReceipt<T>>, apply: (result: T) => void,
    buildLegacy?: (originalDate: DateString | undefined) => B | undefined): Promise<boolean> {
    if (writing.value || recovery.value || creationBlocked.value) return false
    const scopedKey = storageKey()
    if (!scopedKey) return false
    const version = getVersion()
    const isCurrent = () => getVersion() === version
    writing.value = true
    try {
      const previous = intent.value
      const originalDate = previous?.date ?? date
      let body = build(originalDate)
      let fingerprint = await fingerprintCreate(body)
      if (previous && previous.fingerprint !== fingerprint) {
        const legacy = buildLegacy?.(originalDate)
        if (legacy) {
          body = legacy
          fingerprint = await fingerprintCreate(legacy)
        }
      }
      if (!isCurrent()) return false
      if (previous && previous.fingerprint !== fingerprint) {
        throw new Error('内容与原提交不同。请重新输入原表单内容后再提交。')
      }
      const current: CreateIntent = previous ?? { key: crypto.randomUUID(), fingerprint, date: originalDate }
      sessionStorage.setItem(scopedKey, JSON.stringify(current))
      intent.value = current
      try {
        const result = await request(body, current.key)
        if (!isCurrent()) return false
        if (result.replayed) await creation.reconcile(current.date)(isCurrent)
        if (!isCurrent()) return false
        if (!result.replayed) apply(result.resource)
        sessionStorage.removeItem(scopedKey)
        intent.value = undefined
        createRecovery.value = undefined
        notifyChange()
        return true
      } catch (error) {
        if (!isCurrent()) return false
        const block = error instanceof CreateProtocolUnavailableError ? 'unsupported'
          : error instanceof ApiError && error.status === 409 ? 'conflict'
          : error instanceof ApiError && error.status === 410 ? 'expired' : undefined
        if (!previous && error instanceof ApiError && [400, 422].includes(error.status)) {
          sessionStorage.removeItem(scopedKey)
          intent.value = undefined
          throw error
        }
        const retained: CreateIntent = { ...current, block }
        intent.value = retained
        showCreateRecovery(retained, block ? undefined : error instanceof Error ? error.message : undefined)
        if (block) sessionStorage.setItem(scopedKey, JSON.stringify(retained))
        await checkCreate(version)
        if (isCurrent() && createRecovery.value?.checked) notifyChange()
        return false
      }
    } finally {
      if (isCurrent()) writing.value = false
    }
  }

  async function run<T>(request: () => Promise<T>, apply: (result: T) => void, reconcile: Recheck, date?: string): Promise<boolean> {
    if (writing.value || recovery.value) return false
    const version = getVersion()
    writing.value = true
    try {
      const result = await request()
      if (getVersion() !== version) return false
      apply(result)
      notifyChange()
      return true
    } catch (error) {
      if (getVersion() !== version) return false
      if (!(error instanceof UnconfirmedWriteError)) throw error
      recovery.value = { reason: error.message, checked: false, date }
      recheck = reconcile
      const confirmed = await check(version, recovery, recheck)
      if (getVersion() === version) {
        if (confirmed) recheck = undefined
        notifyChange()
      }
      return confirmed
    } finally {
      if (getVersion() === version) writing.value = false
    }
  }

  async function check<S extends Recovery>(version: number, slot: { value: S | undefined }, read: Recheck): Promise<boolean> {
    const state = slot.value
    if (!state) return false
    const isCurrent = () => getVersion() === version
    try {
      const confirmed = await read(isCurrent)
      if (!isCurrent()) return false
      slot.value = confirmed ? undefined : { ...state, checked: true, readError: undefined }
      return confirmed
    } catch (error) {
      if (isCurrent()) slot.value = { ...state, checked: false,
        readError: error instanceof Error ? error.message : '无法核对服务端数据' }
      return false
    }
  }

  function checkCreate(version: number): Promise<boolean> {
    return check(version, createRecovery, async (isCurrent) => {
      await creation.reconcile(intent.value?.date)(isCurrent)
      // A list read cannot prove which request created a row, or that a late request won't commit.
      return false
    })
  }

  async function retry(checkResult: (version: number) => Promise<unknown>): Promise<void> {
    if (writing.value) return
    const version = getVersion()
    writing.value = true
    try {
      await checkResult(version)
    } finally {
      if (getVersion() === version) writing.value = false
    }
  }

  function retryRecovery(): Promise<void> {
    return retry(async (version) => {
      if (recheck && await check(version, recovery, recheck) && getVersion() === version) recheck = undefined
    })
  }

  function retryCreateRecovery(): Promise<void> {
    return retry(checkCreate)
  }

  async function retryFailedRecovery(): Promise<void> {
    const version = getVersion()
    if (recovery.value?.readError) await retryRecovery()
    if (version === getVersion() && createRecovery.value?.readError) await retryCreateRecovery()
  }

  function clearRecovery(): void {
    recovery.value = undefined
    recheck = undefined
  }

  function acknowledgeRecovery(): void {
    if (writing.value || !recovery.value?.checked) return
    clearRecovery()
  }

  function acknowledgeExpiredCreate(): void {
    if (writing.value || !createRecovery.value?.checked || createRecovery.value.create !== 'expired') return
    const key = storageKey()
    if (!key) return
    try {
      sessionStorage.removeItem(key)
    } catch {
      return
    }
    intent.value = undefined
    createRecovery.value = undefined
  }

  function getRecoveryLoadError(): string | undefined {
    return (recovery.value?.readError || createRecovery.value?.readError) && '写入结果未确认，请重新读取服务端数据。'
  }

  function isRecordDataCurrent(): boolean {
    return !recovery.value || recovery.value.checked
  }

  function isDataCurrent(): boolean {
    return isRecordDataCurrent() && !createRecovery.value?.readError
  }

  function reset(): void {
    writing.value = false
    clearRecovery()
    createRecovery.value = undefined
    intent.value = undefined
    const key = storageKey()
    if (!key) return
    try {
      intent.value = readCreateIntent(key)
      if (intent.value) showCreateRecovery(intent.value)
    } catch {
      createRecovery.value = { reason: '无法读取浏览器中的原创建记录，请勿重复提交。', checked: false, create: 'blocked' }
    }
  }

  return { writing, recovery, createRecovery, createDate, canRetryCreate, creationBlocked, runCreate, run, reset,
    retryRecovery, retryCreateRecovery, retryFailedRecovery, acknowledgeRecovery, acknowledgeExpiredCreate,
    getRecoveryLoadError, isDataCurrent, isRecordDataCurrent }
}
