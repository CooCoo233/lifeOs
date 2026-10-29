import type { DateString } from '@/types'

const DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/

/** 校验 YYYY-MM-DD 日期字符串 */
export function isValidDateString(value: string): value is DateString {
  return DATE_PATTERN.test(value) && !Number.isNaN(parseDateString(value).getTime())
}

/** Date -> YYYY-MM-DD（本地时区） */
export function toDateString(date: Date = new Date()): DateString {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

/** 今天的 YYYY-MM-DD */
export function todayString(): DateString {
  return toDateString(new Date())
}

/** YYYY-MM-DD -> Date（本地零点） */
export function parseDateString(value: DateString): Date {
  const [year, month, day] = value.split('-').map(Number)
  return new Date(year, month - 1, day)
}

/** 日期加减天数 */
export function addDays(value: DateString, amount: number): DateString {
  const date = parseDateString(value)
  date.setDate(date.getDate() + amount)
  return toDateString(date)
}

/** 日期加减月份（自动收敛到目标月有效日期） */
export function addMonths(value: DateString, amount: number): DateString {
  const date = parseDateString(value)
  const target = new Date(date.getFullYear(), date.getMonth() + amount, 1)
  const daysInTargetMonth = new Date(target.getFullYear(), target.getMonth() + 1, 0).getDate()
  target.setDate(Math.min(date.getDate(), daysInTargetMonth))
  return toDateString(target)
}

/** 获取某年某月的所有日期（1 号到月末） */
export function getMonthDays(year: number, monthIndex: number): DateString[] {
  const daysInMonth = new Date(year, monthIndex + 1, 0).getDate()
  const result: DateString[] = []
  for (let day = 1; day <= daysInMonth; day += 1) {
    result.push(toDateString(new Date(year, monthIndex, day)))
  }
  return result
}

/** 获取日期是星期几（0=周日） */
export function getWeekday(value: DateString): number {
  return parseDateString(value).getDay()
}

/** 格式化为中文长日期，如 2026年10月26日 */
export function formatDisplayDate(value: DateString): string {
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  }).format(parseDateString(value))
}

/** 格式化为中文星期，如 星期一 */
export function formatWeekday(value: DateString): string {
  return new Intl.DateTimeFormat('zh-CN', { weekday: 'long' }).format(parseDateString(value))
}

/** 格式化为完整日期，如 2026年10月26日 星期一 */
export function formatFullDate(value: DateString): string {
  return `${formatDisplayDate(value)} ${formatWeekday(value)}`
}

/** 格式化当天日期，用于顶部区域展示 */
export function formatToday(date: Date = new Date()): string {
  return formatFullDate(toDateString(date))
}