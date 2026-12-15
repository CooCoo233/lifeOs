import type { DateString } from '@/types'
import { isValidDateString } from '@/utils/date'

type CreateBlock = 'conflict' | 'expired' | 'unsupported'
export type CreateOperation = 'habits' | 'plans' | 'tasks'
export type CreateIntent = { key: string; fingerprint: string; date?: DateString; block?: CreateBlock }

export const createBlockReasons: Record<CreateBlock, string> = {
  conflict: '服务器记录的原提交内容不一致，不能改用新键。请核对列表。',
  expired: '原提交已超过服务端重放期限。请核对列表，再决定是否发起全新的创建。',
  unsupported: '后端未确认支持创建防重，不能重试原请求。',
}

const uuidPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/

export function createIntentStorageKey(owner: number, operation: CreateOperation | `v2:${string}`): string {
  return `lifeos:create-intent:v1:${owner}:${operation}`
}

export function readCreateIntent(storageKey: string): CreateIntent | undefined {
  const raw = sessionStorage.getItem(storageKey)
  if (raw === null) return undefined
  const intent = JSON.parse(raw) as CreateIntent
  if (!intent || !uuidPattern.test(intent.key) || !/^[0-9a-f]{64}$/.test(intent.fingerprint)
      || (intent.date !== undefined && !isValidDateString(intent.date))
      || (intent.block !== undefined && !Object.hasOwn(createBlockReasons, intent.block))) {
    throw new Error('无法读取原创建记录，请勿重复提交。')
  }
  return intent
}

export async function fingerprintCreate(body: object): Promise<string> {
  const bytes = new TextEncoder().encode(JSON.stringify(body))
  const digest = await crypto.subtle.digest('SHA-256', bytes)
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, '0')).join('')
}
