import type { DateString } from '@/types'
import {
  itemSettings, persistItemSettings, type HabitDayDerived,
} from '@/stores/itemSettings'

export interface HabitToggleTarget {
  id: string
  name: string
  date: DateString
  completed: boolean
  derived: HabitDayDerived
}

/**
 * 打卡点勾直接成功，绝不弹窗：持续量记满目标，量不对去编辑里改今日
 * 完成量；一步到位点勾完成、每日多次逐次记。卡片上不改标记：跳过 /
 * 未完成只在编辑的高级设置里改，免得误触多一步。
 * checkin 负责服务端实际打卡，返回是否确认成功；本地进度只在成功后落。
 */
export function useHabitCheckin(
  checkin: (id: string, date: DateString, completed: boolean) => Promise<boolean>,
  toast: (msg: string) => void,
) {
  const prevVal = new Map<string, number>()

  async function toggle(target: HabitToggleTarget): Promise<void> {
    const { id, name, date, completed, derived } = target
    const settings = itemSettings('habit', id)
    const freq = settings.frequency
    if (derived.state === 'skipped') {
      toast(`「${name}」今天已跳过，改标记在编辑的高级设置里`)
      return
    }
    if (derived.state === 'missed') {
      toast(`「${name}」今天标了未完成，改标记在编辑的高级设置里`)
      return
    }
    const extra = derived.offSchedule
    const progress = { ...settings.progress }

    if (settings.habit_type === 'amount') {
      if (completed) {
        if (!await checkin(id, date, false)) return
        const back = prevVal.get(id)
        prevVal.delete(id)
        if (back !== undefined && back > 0 && back < settings.dailyTarget) progress[date] = back
        else delete progress[date]
        persistItemSettings('habit', id, { progress })
        toast(extra ? `已取消今日额外完成「${name}」` : `「${name}」已撤销打卡`)
      } else {
        const recordedVal = derived.recorded ? derived.todayVal : 0
        const next = Math.max(recordedVal, settings.dailyTarget)
        if (!await checkin(id, date, true)) return
        prevVal.set(id, recordedVal)
        progress[date] = next
        persistItemSettings('habit', id, { progress, lastActualDate: date })
        toast(extra
          ? `已记今日额外完成「${name}」· ${next} ${settings.unit}`
          : `打卡成功 · ${name} ${next} ${settings.unit}，量可在编辑里改`)
      }
      return
    }

    if (freq.type === 'daily' && freq.n > 1) {
      const current = Math.min(progress[date] ?? (completed ? freq.n : 0), freq.n)
      const next = current >= freq.n ? current - 1 : current + 1
      const shouldComplete = next >= freq.n
      if (shouldComplete !== completed && !await checkin(id, date, shouldComplete)) return
      if (next > 0) progress[date] = next
      else delete progress[date]
      persistItemSettings('habit', id, {
        progress, ...(shouldComplete ? { lastActualDate: date } : {}),
      })
      toast(shouldComplete
        ? `「${name}」今日 ${freq.n} 次都完成了`
        : `「${name}」今日已记 ${next} / ${freq.n} 次`)
      return
    }

    if (completed) {
      if (!await checkin(id, date, false)) return
      delete progress[date]
      persistItemSettings('habit', id, { progress })
      toast(settings.expectMode !== 'manual' && !extra
        ? `「${name}」已取消确认，回到预期`
        : extra ? `已取消今日额外完成「${name}」` : `「${name}」已撤销打卡`)
    } else {
      const wasExpected = derived.state === 'expected'
      if (!await checkin(id, date, true)) return
      progress[date] = 1
      persistItemSettings('habit', id, { progress, lastActualDate: date })
      toast(extra
        ? `已记今日额外完成「${name}」`
        : wasExpected ? `「${name}」确认完成，空心勾变实心了`
          : `「${name}」打卡成功${freq.type === 'daily' ? `，${derived.streakText}` : ''}`)
    }
  }

  return { toggle }
}
