import type { DateString } from '@/types'
import type { ItemSettings } from '@/stores/itemSettings'

/** 编辑表单在规则之外的本地部分：今日完成量与打卡标记只改今天。 */
export interface HabitFormExtras {
  settings: Partial<ItemSettings>
  todayVal?: number
  todayTouched: boolean
  mark?: 'expected' | 'confirmed' | 'skipped' | 'missed' | 'todo'
  markTouched: boolean
}

export interface HabitFormExtrasDeps {
  date: DateString
  /** 保存前服务端今日是否已实际打卡。 */
  completed: boolean
  current: ItemSettings
  extras: HabitFormExtras
  /** 等月份缓存重取变新；写操作仍要求数据新，变不新就不打卡。 */
  waitFresh: () => Promise<boolean>
  checkin: (completed: boolean) => Promise<boolean>
  /** 持续量精确编辑：用户明确保存今日完成量时，把该数值提交服务器。 */
  absolute?: (value: number) => Promise<boolean>
  persist: (patch: Partial<ItemSettings>) => void
  notify: { success: (message: string) => void; error: (message: string) => void }
}

/**
 * 规则已保存后落本地设置与今日量/标记。
 * 需要改打卡状态时先等数据变新再发打卡请求；打卡没成功就不写
 * 今日进度/标记、不报「已保存」，只保留表单设置并把两件事分开说。
 */
export async function applyHabitFormExtras(deps: HabitFormExtrasDeps): Promise<boolean> {
  const { date, completed, current, extras } = deps
  const patch: Partial<ItemSettings> = { ...extras.settings }
  let checkinTo: boolean | undefined
  if (extras.markTouched && extras.mark) {
    const marks = { ...current.marks }
    const progress = { ...current.progress }
    if (extras.mark === 'skipped' || extras.mark === 'missed') {
      marks[date] = extras.mark
      if (completed) checkinTo = false
    } else if (extras.mark === 'expected') {
      delete marks[date]
      delete progress[date]
      if (patch.expectMode === 'manual') patch.expectMode = 'long'
      if (completed) checkinTo = false
    } else if (extras.mark === 'confirmed') {
      delete marks[date]
      if (current.habit_type === 'amount' || patch.habit_type === 'amount') {
        progress[date] = Math.max(progress[date] ?? 0, patch.dailyTarget ?? current.dailyTarget)
      } else {
        progress[date] = patch.frequency?.type === 'daily' ? patch.frequency.n : 1
      }
      if (!completed) checkinTo = true
      patch.lastActualDate = date
    } else {
      delete marks[date]
      delete progress[date]
      if (completed) checkinTo = false
    }
    patch.marks = marks
    patch.progress = progress
  } else if (extras.todayTouched && extras.todayVal !== undefined) {
    const target = patch.dailyTarget ?? current.dailyTarget
    patch.progress = { ...current.progress, [date]: extras.todayVal }
    const shouldComplete = extras.todayVal >= target
    if (shouldComplete !== completed) checkinTo = shouldComplete
    if (shouldComplete) patch.lastActualDate = date
  }

  const submitAbsolute = Boolean(
    deps.absolute && extras.todayTouched && extras.todayVal !== undefined
    && !(extras.markTouched && extras.mark),
  )
  if (submitAbsolute) {
    let ok = false
    try {
      ok = await deps.waitFresh() && await deps.absolute!(extras.todayVal!)
    } catch {
      ok = false
    }
    if (!ok) {
      const { marks: _marks, progress: _progress, lastActualDate: _last, ...settingsOnly } = patch
      deps.persist(settingsOnly)
      deps.notify.error('习惯规则已保存，但今日完成量没有保存到服务器；联网后重新打开编辑再保存一次')
      return false
    }
  } else if (checkinTo !== undefined) {
    let ok = false
    try {
      ok = await deps.waitFresh() && await deps.checkin(checkinTo)
    } catch {
      ok = false
    }
    if (!ok) {
      const { marks: _marks, progress: _progress, lastActualDate: _last, ...settingsOnly } = patch
      deps.persist(settingsOnly)
      deps.notify.error('习惯规则已保存，但打卡没有保存，今日量和标记未记上；联网后重新打开编辑再保存一次')
      return false
    }
  }
  deps.persist(patch)
  deps.notify.success('已保存')
  return true
}
