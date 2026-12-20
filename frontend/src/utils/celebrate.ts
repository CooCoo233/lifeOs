import { ref } from 'vue'

/** 全完成庆祝触发信号：页面 watch 到「未全完 → 全完」跃迁时调用，覆盖层播放。 */
export const celebrateSignal = ref(0)

export function maybeCelebrate(wasAll: boolean, nowAll: boolean) {
  if (!wasAll && nowAll) celebrateSignal.value++
}
