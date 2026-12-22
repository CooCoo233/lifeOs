import type { DateString, WeekStart } from '@/types'

export const BUSINESS_TIME_ZONE = 'Asia/Shanghai'
const WEEKDAY_NAMES = ['日', '一', '二', '三', '四', '五', '六']
const DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/
const beijingClock = new Intl.DateTimeFormat('en', {
  timeZone: BUSINESS_TIME_ZONE, calendar: 'gregory', numberingSystem: 'latn', hourCycle: 'h23',
  year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit',
})
const longDate = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'UTC', year: 'numeric', month: 'long', day: 'numeric',
})

/** A calendar date uses a UTC anchor for arithmetic only. It is not a business instant. */
function calendarAnchor(year: number, monthIndex: number, day: number): Date {
  const date = new Date(0)
  date.setUTCFullYear(year, monthIndex, day)
  return date
}

export function parseDateString(value: DateString): Date {
  const [year, month, day] = value.split('-').map(Number)
  return calendarAnchor(year, month - 1, day)
}

function calendarDate(anchor: Date): DateString {
  return `${String(anchor.getUTCFullYear()).padStart(4, '0')}-${String(anchor.getUTCMonth() + 1).padStart(2, '0')}-${String(anchor.getUTCDate()).padStart(2, '0')}`
}

export function isValidDateString(value: string): value is DateString {
  return DATE_PATTERN.test(value) && !value.startsWith('0000') && calendarDate(parseDateString(value)) === value
}

function beijingParts(instant: Date) {
  return Object.fromEntries(beijingClock.formatToParts(instant).map(({ type, value }) => [type, value]))
}

export function businessDate(instant = new Date()): DateString {
  const { year, month, day } = beijingParts(instant)
  return `${year.padStart(4, '0')}-${month}-${day}`
}

export function businessHour(instant: Date): number {
  return Number(beijingParts(instant).hour)
}

/** The service and SQLite use the UTC+08:00 business-day boundary. */
export function businessDayStart(day: DateString): number {
  return Date.parse(`${day}T00:00:00+08:00`)
}

/** 只到年月日（北京时间）：任务实际完成等只需日期的显示用，历史审计仍用带秒的 formatBusinessTimestamp。 */
export function formatBusinessDate(value: string | null): string {
  if (value === null) return '原始时间未知'
  const { year, month, day } = beijingParts(new Date(value))
  return `${year.padStart(4, '0')}-${month}-${day}`
}

export function formatBusinessTimestamp(value: string | null, precision: 'minute' | 'second' = 'second'): string {
  if (value === null) return '原始时间未知'
  const { year, month, day, hour, minute, second } = beijingParts(new Date(value))
  const time = precision === 'minute' ? `${hour}:${minute}` : `${hour}:${minute}:${second}`
  return `${year.padStart(4, '0')}-${month}-${day} ${time}（北京时间）`
}

export function addDays(value: DateString, amount: number): DateString {
  const date = parseDateString(value)
  date.setUTCDate(date.getUTCDate() + amount)
  return calendarDate(date)
}

/** 日期加减月份（自动收敛到目标月有效日期） */
export function addMonths(value: DateString, amount: number): DateString {
  const date = parseDateString(value)
  const target = calendarAnchor(date.getUTCFullYear(), date.getUTCMonth() + amount, 1)
  const lastDay = calendarAnchor(target.getUTCFullYear(), target.getUTCMonth() + 1, 0).getUTCDate()
  target.setUTCDate(Math.min(date.getUTCDate(), lastDay))
  return calendarDate(target)
}

export function getMonthDays(year: number, monthIndex: number): DateString[] {
  const daysInMonth = calendarAnchor(year, monthIndex + 1, 0).getUTCDate()
  return Array.from({ length: daysInMonth }, (_, i) => calendarDate(calendarAnchor(year, monthIndex, i + 1)))
}

export function getWeekday(value: DateString): number {
  return parseDateString(value).getUTCDay()
}

/** 同一周起始日决定月历表头和月首的位置。 */
export function getMonthWeekLayout(firstDay: DateString, weekStartsOn: WeekStart) {
  return {
    weekdayLabels: [...WEEKDAY_NAMES.slice(weekStartsOn), ...WEEKDAY_NAMES.slice(0, weekStartsOn)],
    leadingBlanks: (getWeekday(firstDay) - weekStartsOn + 7) % 7,
  }
}

export function formatDisplayDate(value: DateString): string {
  return longDate.format(parseDateString(value))
}

export function formatWeekday(value: DateString): string {
  return `星期${WEEKDAY_NAMES[getWeekday(value)]}`
}

export function formatFullDate(value: DateString): string {
  return `${formatDisplayDate(value)} ${formatWeekday(value)}`
}
