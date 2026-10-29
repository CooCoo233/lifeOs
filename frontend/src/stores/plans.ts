import { defineStore } from 'pinia'
import { ref } from 'vue'
import type { CompletionSummary, DateString, PlanInput, PlanItem } from '@/types'
import { createMockPlans } from '@/data/mock'
import { summarizeCompletion } from '@/utils/stats'

/** 每日计划 */
export const usePlansStore = defineStore('plans', () => {
  const plans = ref<PlanItem[]>(createMockPlans())

  /**
   * 获取某天的计划项。
   * 按时间升序排列，无时间的计划排在最后。
   */
  function getPlansByDate(date: DateString): PlanItem[] {
    return plans.value
      .filter((plan) => plan.date === date)
      .sort((a, b) => {
        const timeA = a.time ?? ''
        const timeB = b.time ?? ''
        if (!timeA && !timeB) return 0
        if (!timeA) return 1
        if (!timeB) return -1
        return timeA.localeCompare(timeB)
      })
  }

  /** 某天计划完成情况 */
  function getDailySummary(date: DateString): CompletionSummary {
    const items = getPlansByDate(date).map((plan) => ({ done: plan.done }))
    return summarizeCompletion(items)
  }

  /** 切换计划项完成状态 */
  function togglePlan(id: string): void {
    const plan = plans.value.find((item) => item.id === id)
    if (plan) {
      plan.done = !plan.done
    }
  }

  /** 新增计划，绑定到指定日期 */
  function addPlan(date: DateString, input: PlanInput): void {
    const title = input.title.trim()
    if (!title) return
    const plan: PlanItem = {
      id: crypto.randomUUID(),
      date,
      title,
      time: input.time?.trim() || undefined,
      done: false,
    }
    plans.value.push(plan)
  }

  /** 编辑计划（仅标题与时间），不影响其他计划 */
  function updatePlan(id: string, input: PlanInput): void {
    const plan = plans.value.find((item) => item.id === id)
    if (!plan) return
    const title = input.title.trim()
    if (title) {
      plan.title = title
    }
    plan.time = input.time?.trim() || undefined
  }

  /** 删除指定计划 */
  function removePlan(id: string): void {
    plans.value = plans.value.filter((item) => item.id !== id)
  }

  return {
    plans,
    getPlansByDate,
    getDailySummary,
    togglePlan,
    addPlan,
    updatePlan,
    removePlan,
  }
})