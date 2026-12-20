import { ref } from 'vue'

function boolPref(key: string) {
  let initial = true
  try { initial = localStorage.getItem(key) !== '0' } catch { /* 本机偏好 */ }
  const value = ref(initial)
  const set = (next: boolean) => {
    value.value = next
    try { localStorage.setItem(key, next ? '1' : '0') } catch { /* 本机偏好 */ }
  }
  return { value, set }
}

const brief = boolPref('lifeos.web.showBrief')
export const showBrief = brief.value
export const setShowBrief = brief.set

/** 全完成彩带庆祝（设置里可关）。 */
const celebrate = boolPref('lifeos.web.celebrate')
export const showCelebrate = celebrate.value
export const setShowCelebrate = celebrate.set

/** 系统推荐入口（新建菜单最后一项，设置里可关）。 */
const reco = boolPref('lifeos.web.recommendations')
export const showRecommendations = reco.value
export const setShowRecommendations = reco.set
