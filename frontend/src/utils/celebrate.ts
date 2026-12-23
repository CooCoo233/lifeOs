import { ref } from 'vue'

/** 全完成庆祝触发信号：页面 watch 到「未全完 → 全完」跃迁时调用，覆盖层播放。 */
export const celebrateSignal = ref(0)

export function maybeCelebrate(wasAll: boolean, nowAll: boolean) {
  if (!wasAll && nowAll) celebrateSignal.value++
}

/** 五次彩带彩蛋：两分钟内反复补满逐次加量，第五次满屏；超时或第五次后重置。 */
export const CELEBRATE_WINDOW_MS = 120_000
export const CELEBRATE_PIECES = [36, 72, 120, 180, 320] as const
export function nextCelebrateLevel(count: number, lastAt: number, now: number): { level: number; count: number; lastAt: number } {
  // 仅当 occurredAt 不早于上次触发，且落在 120 秒窗口内，才累加；倒退时间戳重新起算。
  const inWindow = lastAt > 0 && now >= lastAt && now - lastAt <= CELEBRATE_WINDOW_MS
  const nextCount = inWindow ? count + 1 : 1
  const level = Math.min(nextCount, 5)
  return level >= 5 ? { level, count: 0, lastAt: 0 } : { level, count: nextCount, lastAt: now }
}
