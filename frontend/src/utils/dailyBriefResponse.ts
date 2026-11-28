import { addDays, businessDate, businessDayStart, BUSINESS_TIME_ZONE, formatBusinessTimestamp, isValidDateString } from '@/utils/date'

const categories = ['tech_news', 'knowledge', 'joke', 'inspiration'] as const
const maxItems = 4
const reasons = ['not_collected', 'generation_unavailable', 'insufficient_content', 'attempt_expired', 'cooldown'] as const
export type BriefCategory = typeof categories[number]
type UnavailableReason = typeof reasons[number]

export interface BriefItem {
  id: string
  category: BriefCategory
  title: string
  summary: string
  content: string
  source: string
  url?: string
  publishedAt?: string
}

interface BriefClock { date: string; serverTime: number }
export type DailyBrief = BriefClock & (
  { status: 'ready'; items: BriefItem[] }
  | { status: 'pending' }
  | { status: 'unavailable'; retryAvailable: boolean; reason: UnavailableReason }
)

const timestampPattern = /^\d{4}-\d{2}-\d{2}T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d+)?(?:Z|\+00:00)$/
const uuidPattern = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i

export function timeUntilBriefDayEnds(date: string, serverTime: number): number {
  return businessDayStart(addDays(date, 1)) - serverTime
}

export function formatBriefTime(value: string): string {
  return formatBusinessTimestamp(value, 'minute')
}

function invalid(): never {
  throw new Error('每日简报响应无效')
}

function record(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return invalid()
  return value as Record<string, unknown>
}

function timestamp(value: unknown): number {
  if (typeof value !== 'string' || !timestampPattern.test(value) || !isValidDateString(value.slice(0, 10))) return invalid()
  return Date.parse(value)
}

function plainText(value: unknown, limit: number): string {
  // Tab and newline are the two control characters accepted by the source schema.
  if (typeof value !== 'string' || !value.trim() || [...value].length > limit
    || [...value].some((char) => char.charCodeAt(0) < 32 && char !== '\n' && char !== '\t')) return invalid()
  return value
}

function externalUrl(value: unknown): string | undefined {
  if (value === null) return
  if (typeof value !== 'string' || value.length > 2048 || !/^https?:\/\//i.test(value)
    || /[\s\\]/u.test(value) || [...value].some((char) => char.charCodeAt(0) < 32)) return invalid()
  let url: URL
  try { url = new URL(value) } catch { return invalid() }
  if (url.username || url.password || /^https?:\/\/[^/?#]*@/i.test(value)) return invalid()
  const host = url.hostname.replace(/\.$/, '')
  if (host.startsWith('[')) {
    // Public IPv6 unicast. Local, mapped, multicast and documentation literals are excluded.
    if (!/^\[[23][0-9a-f]{3}:/i.test(host) || /^\[(?:2001:db8|3fff):/i.test(host)) return invalid()
  } else if (/^\d+(?:\.\d+){3}$/.test(host)) {
    const [a, b, c] = host.split('.').map(Number)
    if (a === 0 || a === 10 || a === 127 || a >= 224 || (a === 100 && b >= 64 && b <= 127)
      || (a === 169 && b === 254) || (a === 172 && b >= 16 && b <= 31)
      || (a === 192 && (b === 168 || (b === 0 && (c === 0 || c === 2))))
      || (a === 198 && (b === 18 || b === 19 || (b === 51 && c === 100)))
      || (a === 203 && b === 0 && c === 113)) return invalid()
  } else {
    const labels = host.split('.')
    const tld = labels.at(-1) ?? ''
    if (labels.length < 2 || !labels.every((label) => /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(label))
      || !/^(?:[a-z]+|xn--[a-z0-9-]+)$/.test(tld) || ['local', 'localhost', 'internal'].includes(tld)) return invalid()
  }
  if (url.port === '0') return invalid()
  return url.href
}

function readItem(value: unknown, serverTime: number) {
  const item = record(value)
  const { id, category, published_at, display_order } = item
  if (typeof id !== 'string' || !uuidPattern.test(id) || typeof category !== 'string'
    || !categories.some((candidate) => candidate === category)
    || typeof display_order !== 'number' || !Number.isInteger(display_order)
    || display_order < 1 || display_order > maxItems) return invalid()
  if (published_at !== null && timestamp(published_at) > serverTime) return invalid()
  return { order: display_order, item: {
    id: id.toLowerCase(), category: category as BriefCategory, title: plainText(item.title, 160),
    summary: plainText(item.summary, 400), content: plainText(item.content, 4000),
    source: plainText(item.source_name, 100), url: externalUrl(item.source_url),
    publishedAt: published_at === null ? undefined : published_at as string,
  } }
}

export function readDailyBrief(value: unknown, httpStatus: number): DailyBrief {
  const body = record(value)
  const { brief_date: date, status, manual_retry_available: retryAvailable, unavailable_reason: reason, items } = body
  const serverTime = timestamp(body.server_time)
  if (typeof date !== 'string' || !isValidDateString(date) || body.timezone !== BUSINESS_TIME_ZONE
    || businessDate(new Date(serverTime)) !== date
    || typeof retryAvailable !== 'boolean' || !Array.isArray(items)
    || (httpStatus !== 200 && (httpStatus !== 202 || status !== 'pending'))) return invalid()
  const clock = { date, serverTime }
  if (status === 'ready') {
    const fetched = timestamp(body.fetched_at)
    const published = timestamp(body.published_at)
    const dayStart = businessDayStart(date)
    if (retryAvailable || reason !== null || fetched < dayStart || fetched > published || published > serverTime
      || items.length < 1 || items.length > maxItems) return invalid()
    const entries = items.map((item) => readItem(item, serverTime)).sort((a, b) => a.order - b.order)
    const ids = new Set<string>()
    const seenCategories = new Set<BriefCategory>()
    for (const [index, { order, item }] of entries.entries()) {
      if (order !== index + 1 || ids.has(item.id)) return invalid()
      ids.add(item.id)
      seenCategories.add(item.category)
    }
    // The API has no version field. A non-knowledge category indicates the legacy shape.
    if (!entries.every(({ item }) => item.category === 'knowledge')
      && (entries.length < 2 || seenCategories.size !== entries.length)) return invalid()
    return { ...clock, status, items: entries.map(({ item }) => item) }
  }
  if (body.fetched_at !== null || body.published_at !== null || items.length !== 0) return invalid()
  if (status === 'pending' && !retryAvailable && reason === null) return { ...clock, status }
  if (status === 'unavailable' && typeof reason === 'string' && reasons.some((candidate) => candidate === reason)
    && (reason !== 'cooldown' || !retryAvailable)) {
    return { ...clock, status, reason: reason as UnavailableReason, retryAvailable }
  }
  return invalid()
}
