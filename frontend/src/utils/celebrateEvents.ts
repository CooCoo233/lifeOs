import { ref } from 'vue'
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
/** 已经判断过的确认操作。放在模块里，切页重新挂载页面也不会丢。 */
const judgedOps = new Set<string>()
/** null = 尚未建立基线（首次加载）；true/false = 上一确认态是否全勤 */
const prevAllDone = new Map<string, boolean | null>()
const BASELINE_KEY = 'lifeos.web.celebrate-baseline.v1'

function readStoredBaselines() {
  try {
    const raw = sessionStorage.getItem(BASELINE_KEY)
    if (!raw) return
    const parsed = JSON.parse(raw) as Record<string, unknown>
    for (const [key, value] of Object.entries(parsed)) {
      if (typeof value === 'boolean') prevAllDone.set(key, value)
    }
  } catch {
    // 读不到上次基线时按首次加载处理，不因此播放。
  }
}

function writeStoredBaselines() {
  try {
    const out: Record<string, boolean> = {}
    for (const [key, value] of prevAllDone) {
      if (typeof value === 'boolean') out[key] = value
    }
    sessionStorage.setItem(BASELINE_KEY, JSON.stringify(out))
  } catch {
    // 基线写盘失败不影响当前页判断。
  }
}

readStoredBaselines()
const listeners = new Set<() => void>()
export const celebrateBaselineTick = ref(0)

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
export function hasCelebrateBaseline(userId: number, day: string) {
  const prev = prevAllDone.get(dayKey(userId, day))
  return prev === true || prev === false
}

export function setCelebrateBaseline(userId: number, day: string, allDone: boolean) {
  const key = dayKey(userId, day)
  // 页面读到未全勤时，以这次可靠读取为准，避免上次会话留下的全勤基线挡住之后的边沿。
  // 页面读到全勤时，不覆盖已保存的未全勤，留给随后确认的恢复操作判断边沿。
  if (!allDone || !prevAllDone.has(key) || prevAllDone.get(key) === null) {
    prevAllDone.set(key, allDone)
    writeStoredBaselines()
    celebrateBaselineTick.value += 1
  }
}


/** 页面消费一条已确认操作。服务器全勤状态还不可靠时返回 false，调用方不能把 operation_id 记成已消费。 */
export function consumeConfirmedCelebration(input: {
  userId: number
  day: string
  allDone: boolean
  reliable: boolean
  operationId: string
  occurredAt?: number
}): boolean {
  if (!input.reliable || !hasCelebrateBaseline(input.userId, input.day)) return false
  reportConfirmedAllDone({
    userId: input.userId,
    day: input.day,
    allDone: input.allDone,
    operationId: input.operationId,
    occurredAt: input.occurredAt,
  })
  return true
}

/**
 * 某条打卡操作被服务器确认后调用。allDone 必须只看服务器 confirmed，不能含 pending。
 */
export function reportConfirmedAllDone(input: {
  userId: number
  day: string
  allDone: boolean
  operationId: string
  occurredAt?: number
}) {
  const key = dayKey(input.userId, input.day)
  const judgedKey = 'alldone:' + input.userId + ':' + input.day + ':' + input.operationId
  // 已经判断过的操作再次进入时，不能用当前 allDone 改写基线，否则会吞掉之后等待可靠状态的边沿。
  if (judgedOps.has(judgedKey)) return
  const prev = prevAllDone.has(key) ? prevAllDone.get(key)! : null
  prevAllDone.set(key, input.allDone)
  judgedOps.add(judgedKey)
  writeStoredBaselines()
  if (prev === null) return
  if (prev || !input.allDone) return
  const id = 'alldone:' + input.userId + ':' + input.day + ':' + input.operationId
  if (seenIds.has(id)) return
  seenIds.add(id)
  pending.push({
    id,
    occurredAt: typeof input.occurredAt === 'number' && Number.isFinite(input.occurredAt) ? input.occurredAt : Date.now(),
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
  judgedOps.clear()
  prevAllDone.clear()
  writeStoredBaselines()
  notify()
}
