import { ApiError, CreateProtocolUnavailableError, type CreateReceipt } from '@/utils/apiClient'
import type { DateString } from '@/types'
import { classifyWriteFailure } from '@/utils/writeFailure'
import { createBlockReasons, createIntentStorageKey, fingerprintCreate, readCreateIntent, type CreateIntent } from './createIntent'

type Result<T> = { kind: 'confirmed'; value: T }
  | { kind: 'rejected'; error: unknown }
  | { kind: 'unconfirmed'; error: unknown; expired?: boolean }
type Scope = { account: number; route: string; guard: () => void }
type Check<T> = Scope & { receipt: (key: string) => Promise<T> }
type Command<T, B extends object> = Check<T> & {
  body: B; date?: DateString; send: (body: B, key: string) => Promise<CreateReceipt<T>>
}

const missingReceipt = (error: unknown) => error instanceof ApiError && error.status === 404 && error.detail === '创建收据不存在'
const expired = (error: unknown) => error instanceof ApiError && error.status === 410 && error.detail === '幂等键已过期'
const keyMismatch = (error: unknown) => error instanceof ApiError && error.status === 409 && error.detail === '幂等键已用于不同的创建请求'
const storageKey = ({ account, route }: Scope) => createIntentStorageKey(account, `v2:${route}`)

/** Bind the browser intent before making a request, keeping only the key and input fingerprint in storage. */
export function createKeyedSubmitter() {
  const writing = new Set<string>()

  function pending(scope: Scope) {
    scope.guard()
    return readCreateIntent(storageKey(scope))
  }

  // A receipt-only check works after reload without storing or asking for the original business fields.
  async function check<T>(command: Check<T>): Promise<Result<T>> {
    const key = storageKey(command)
    if (writing.has(key)) return { kind: 'rejected', error: new Error('提交正在处理。') }
    const intent = pending(command)
    if (!intent) return { kind: 'rejected', error: new Error('没有待核对的创建记录。') }
    if (intent.block === 'conflict' || intent.block === 'expired') {
      return { kind: 'unconfirmed', error: new Error(createBlockReasons[intent.block]), expired: intent.block === 'expired' }
    }
    writing.add(key)
    try {
      const value = await command.receipt(intent.key)
      command.guard()
      sessionStorage.removeItem(key)
      return { kind: 'confirmed', value }
    } catch (error) {
      command.guard()
      if (expired(error)) {
        sessionStorage.setItem(key, JSON.stringify({ ...intent, block: 'expired' }))
        return { kind: 'unconfirmed', error: new Error(createBlockReasons.expired), expired: true }
      }
      return { kind: 'unconfirmed', error }
    } finally {
      writing.delete(key)
    }
  }

  async function submit<T, B extends object>(command: Command<T, B>): Promise<Result<T>> {
    const { guard } = command
    const key = storageKey(command)
    if (writing.has(key)) return { kind: 'rejected', error: new Error('提交正在处理。') }
    writing.add(key)
    try {
      guard()
      const previous = readCreateIntent(key)
      if (previous?.block === 'conflict' || previous?.block === 'expired') {
        return { kind: 'unconfirmed', error: new Error(createBlockReasons[previous.block]), expired: previous.block === 'expired' }
      }
      // Serialize once before awaiting so edits in the form never change the captured input.
      const body = JSON.parse(JSON.stringify(command.body)) as B
      const fingerprint = await fingerprintCreate(body)
      guard()
      if (previous && previous.fingerprint !== fingerprint) {
        return { kind: 'unconfirmed', error: new Error('内容与原提交不同，请恢复原表单内容再核对。') }
      }
      const intent: CreateIntent = previous ?? { key: crypto.randomUUID(), fingerprint, date: command.date }
      const save = () => sessionStorage.setItem(key, JSON.stringify(intent))
      const confirm = (value: T): Result<T> => {
        guard()
        sessionStorage.removeItem(key)
        return { kind: 'confirmed', value }
      }
      const block = (reason: NonNullable<CreateIntent['block']>): Result<T> => {
        guard()
        intent.block = reason
        save()
        return { kind: 'unconfirmed', error: new Error(createBlockReasons[reason]), expired: reason === 'expired' }
      }
      if (previous) {
        try {
          return confirm(await command.receipt(intent.key))
        } catch (error) {
          guard()
          if (expired(error)) return block('expired')
          if (!missingReceipt(error) || intent.block === 'unsupported') return { kind: 'unconfirmed', error }
          // A 404 can race a late commit. Only this explicit submission may replay the original key and input.
        }
      } else save()
      try {
        return confirm((await command.send(body, intent.key)).resource)
      } catch (error) {
        guard()
        if (expired(error)) return block('expired')
        if (keyMismatch(error)) return block('conflict')
        if (error instanceof CreateProtocolUnavailableError) block('unsupported')
        else if (!previous && classifyWriteFailure(error) !== 'unknown') {
          sessionStorage.removeItem(key)
          return { kind: 'rejected', error }
        }
        try {
          return confirm(await command.receipt(intent.key))
        } catch (receiptError) {
          guard()
          if (expired(receiptError)) return block('expired')
          return { kind: 'unconfirmed', error }
        }
      }
    } finally {
      writing.delete(key)
    }
  }

  async function acknowledgeExpiry(scope: Scope, readCurrent: () => Promise<unknown>) {
    const key = storageKey(scope)
    if (writing.has(key)) return false
    scope.guard()
    const pending = readCreateIntent(key)
    if (pending?.block !== 'expired') return false
    writing.add(key)
    try {
      await readCurrent()
      scope.guard()
      sessionStorage.removeItem(key)
      return true
    } finally {
      writing.delete(key)
    }
  }

  return { submit, pending, check, acknowledgeExpiry }
}
