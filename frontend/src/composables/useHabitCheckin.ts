import type { DateString } from '@/types'
import {
  itemSettings, type HabitDayDerived,
} from '@/stores/itemSettings'
import { useAuthStore } from '@/stores/auth'
import { useHabitDayQueue, type HabitDayOp, type HabitKind } from '@/stores/habitDayQueue'
import { consumeConfirmedCelebration } from '@/utils/celebrateEvents'

export interface HabitToggleTarget {
  id: string
  name: string
  date: DateString
  completed: boolean
  derived: HabitDayDerived
}

export function habitKindOf(id: string): { habitKind: HabitKind; dailyN: number; dailyTarget: number } {
  const settings = itemSettings('habit', id)
  if (settings.habit_type === 'amount') {
    return { habitKind: 'amount', dailyN: 1, dailyTarget: settings.dailyTarget }
  }
  if (settings.frequency.type === 'daily' && settings.frequency.n > 1) {
    return { habitKind: 'multi', dailyN: settings.frequency.n, dailyTarget: settings.frequency.n }
  }
  return { habitKind: 'once', dailyN: 1, dailyTarget: 1 }
}

export function useHabitCheckin(
  toast: (msg: string) => void,
  notifyError: (msg: string) => void = toast,
  options: {
    isServerAllDone?: (day: string) => boolean
    isServerAllDoneReliable?: (day: string) => boolean
  } = {},
) {
  const queue = useHabitDayQueue()
  const auth = useAuthStore()

  function describe(op: HabitDayOp | undefined, target: HabitToggleTarget): string {
    const settings = itemSettings('habit', target.id)
    const extra = target.derived.offSchedule
    const snapshot = op?.sendSnapshot
    if (target.derived && settings.habit_type === 'amount') {
      if (snapshot && !snapshot.targetCompleted) {
        return extra ? ('已取消今日额外完成「' + target.name + '」') : ('「' + target.name + '」已撤销打卡')
      }
      const next = settings.progress[target.date] ?? settings.dailyTarget
      return extra
        ? ('已记今日额外完成「' + target.name + '」· ' + next + ' ' + settings.unit)
        : ('打卡成功 · ' + target.name + ' ' + next + ' ' + settings.unit + '，量可在编辑里改')
    }
    if (settings.frequency.type === 'daily' && settings.frequency.n > 1) {
      const next = settings.progress[target.date] ?? 0
      return snapshot?.targetCompleted
        ? ('「' + target.name + '」今日 ' + settings.frequency.n + ' 次都完成了')
        : ('「' + target.name + '」今日已记 ' + next + ' / ' + settings.frequency.n + ' 次')
    }
    if (snapshot && !snapshot.targetCompleted) {
      return settings.expectMode !== 'manual' && !extra
        ? ('「' + target.name + '」已取消确认，回到预期')
        : extra ? ('已取消今日额外完成「' + target.name + '」') : ('「' + target.name + '」已撤销打卡')
    }
    const wasExpected = target.derived.state === 'expected'
    return extra
      ? ('已记今日额外完成「' + target.name + '」')
      : wasExpected ? ('「' + target.name + '」确认完成，空心勾变实心了')
        : ('「' + target.name + '」打卡成功' + (settings.frequency.type === 'daily' ? ('，' + target.derived.streakText) : ''))
  }

  async function toggle(target: HabitToggleTarget): Promise<void> {
    const { id, name, date, completed, derived } = target
    if (derived.state === 'skipped') {
      toast('「' + name + '」今天已跳过，改标记在编辑的高级设置里')
      return
    }
    if (derived.state === 'missed') {
      toast('「' + name + '」今天标了未完成，改标记在编辑的高级设置里')
      return
    }
    const kind = habitKindOf(id)
    queue.noteServerState(id, date, completed)
    const intent = queue.intentForClick({
      habitId: id, day: date, observedCompleted: completed, ...kind,
    })
    const recordedVal = derived.recorded ? derived.todayVal : 0
    const result = queue.enqueue({
      habitId: id, day: date, intent, observedCompleted: completed, recordedVal, ...kind,
    })
    if (!result.ok) {
      notifyError(result.message)
      return
    }
    const status = await result.settled
    const op = queue.outcomeOf(result.operationId)
    if (status === 'confirmed' || op?.status === 'confirmed') {
      const receipt = queue.lastReceipt(id, date)
      const released = receipt?.operation_id === result.operationId && receipt.released_source_ids.length
        ? (' · 已解除 ' + receipt.released_source_ids.length + ' 个来源') : ''
      toast(describe(op, target) + released)
      const userId = auth.user?.id
      if (userId !== undefined && options.isServerAllDone) {
        const confirmedEvent = queue.confirmedEvents.find((event) => event.operationId === result.operationId)
        // 全勤状态不可靠或基线未建立时不改基线，留给 confirmedEvents，等页面在可靠后再判断。
        consumeConfirmedCelebration({
          userId,
          day: date,
          allDone: options.isServerAllDone(date),
          reliable: options.isServerAllDoneReliable ? options.isServerAllDoneReliable(date) : false,
          operationId: result.operationId,
          occurredAt: confirmedEvent?.occurredAt,
        })
      }
      return
    }
    if (status === 'local_pending' || op?.status === 'local_pending') {
      toast('这次中间进度还在同步，尚未由服务器确认')
      return
    }
    if (status === 'paused' || op?.status === 'paused') {
      notifyError(op?.error || '这次打卡已暂停，后续操作已保留')
      return
    }
    if (status === 'queued') {
      notifyError(queue.notice || '这次打卡已记录，但暂时不能发送')
      return
    }
    notifyError(op?.error || '打卡没有保存，请重试')
  }

  return { toggle }
}
