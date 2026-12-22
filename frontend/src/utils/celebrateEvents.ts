/**
 * B5：彩蛋只由服务器确认后的「今日未全勤 → 今日全勤」边沿驱动。
 * pending 不能触发；重试/重放/重复回执用事件 id 去重；120 秒窗口按 occurredAt。
 */

export interface CelebrateEdgeEvent {
  id: string
  occurredAt: number
  day: string
  userId: number
  sourceOperationId: string
}

const pending: CelebrateEdgeEvent[] = []
const seenIds = new Set<string>()
/** null = 尚未建立基线（首次加载）；true/false = 上一确认态是否全勤 */
const prevAllDone = new Map<string, boolean | null>()
const listeners = new Set<() => void>()

function dayKey(userId: number, day: string) {
  return String(userId) + '|' + day
}

function notify() {
  for (const listener of listeners) listener()
}

export function subscribeCelebrateEvents(listener: () => void): () => void {
  listeners.add(listener)
  return () => { listeners.delete(listener) }
}

/** 页面用服务器确认态建立基线；首次已是全勤不会播放。 */
export function setCelebrateBaseline(userId: number, day: string, allDone: boolean) {
  const key = dayKey(userId, day)
  if (!prevAllDone.has(key) || prevAllDone.get(key) === null) {
    prevAllDone.set(key, allDone)
  }
}

/**
 * 某条打卡操作被服务器确认后调用。allDone 必须只看服务器 confirmed，不能含 pending。
 */
export function reportConfirmedAllDone(input: {
  userId: number
  day: string
  allDone: boolean
  operationId: string
}) {
  const key = dayKey(input.userId, input.day)
  const prev = prevAllDone.has(key) ? prevAllDone.get(key)! : null
  prevAllDone.set(key, input.allDone)
  if (prev === null) return
  if (prev || !input.allDone) return
  const id = 'alldone:' + input.userId + ':' + input.day + ':' + input.operationId
  if (seenIds.has(id)) return
  seenIds.add(id)
  pending.push({
    id,
    occurredAt: Date.now(),
    day: input.day,
    userId: input.userId,
    sourceOperationId: input.operationId,
  })
  notify()
}

/** @deprecated 队列内单习惯确认；请改用页面聚合后的 reportConfirmedAllDone */
export function reportHabitConfirmed(_input: {
  userId: number
  day: string
  habitId: string
  completed: boolean
  operationId: string
}) {
  // 保留空实现以免旧调用崩溃；真正边沿由页面在确认后聚合上报。
}

export function peekCelebrateEvents(): CelebrateEdgeEvent[] {
  return pending.slice()
}

export function takeCelebrateEvent(): CelebrateEdgeEvent | undefined {
  return pending.shift()
}

export function resetCelebrateEvents() {
  pending.length = 0
  notify()
}

export function clearCelebrateTracking() {
  pending.length = 0
  seenIds.clear()
  prevAllDone.clear()
  notify()
}
