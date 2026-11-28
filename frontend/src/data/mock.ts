import type { Habit, HabitRecordMap, PlanItem, Task } from '@/types'
import { addDays, businessDate } from '@/utils/date'

/**
 * Mock 数据工厂。
 * 所有数据均为前端模拟数据，后续接入 API 时替换本模块即可。
 */

/** 习惯定义 */
export function createMockHabits(): Habit[] {
  const today = businessDate()
  return [
    { id: 'habit-early', name: '早起', note: '7 点前起床', createdAt: addDays(today, -30) },
    { id: 'habit-read', name: '阅读 30 分钟', note: '专注阅读，不刷手机', createdAt: addDays(today, -30) },
    { id: 'habit-exercise', name: '运动', note: '跑步或力量训练', createdAt: addDays(today, -20) },
    { id: 'habit-journal', name: '写日记', note: '记录今天的收获', createdAt: addDays(today, -20) },
  ]
}

/** 习惯打卡记录：过去 21 天按固定节奏生成，保证每次生成结果一致 */
export function createMockHabitRecords(): HabitRecordMap {
  const records: HabitRecordMap = {}
  const today = businessDate()
  for (let i = 0; i < 21; i += 1) {
    const date = addDays(today, -i)
    records[date] = {
      'habit-early': i % 7 !== 3,
      'habit-read': i % 3 !== 2,
      'habit-exercise': i % 2 === 0,
      'habit-journal': i % 5 !== 1,
    }
  }
  return records
}

/** 每日计划项（围绕今天生成，含少量历史日期） */
export function createMockPlans(): PlanItem[] {
  const today = businessDate()
  return [
    { id: 'plan-1', date: today, time: '09:00', title: '梳理本周目标', done: true },
    { id: 'plan-2', date: today, time: '11:00', title: 'LifeOS 前端开发', done: true },
    { id: 'plan-3', date: today, time: '15:00', title: '整理项目文档', done: false },
    { id: 'plan-4', date: today, time: '20:00', title: '复盘与记录', done: false },
    { id: 'plan-5', date: addDays(today, -1), time: '10:00', title: '需求梳理', done: true },
    { id: 'plan-6', date: addDays(today, -1), time: '16:00', title: '代码评审', done: true },
    { id: 'plan-7', date: addDays(today, -2), time: '09:30', title: '晨间阅读', done: true },
    { id: 'plan-8', date: addDays(today, -2), time: '14:00', title: '运动 40 分钟', done: false },
  ]
}

/** 任务（截止日期决定归属到哪一天） */
export function createMockTasks(): Task[] {
  const today = businessDate()
  return [
    {
      id: 'task-1',
      title: '完善 LifeOS 页面骨架',
      priority: 'high',
      status: 'doing',
      due: today,
    },
    {
      id: 'task-2',
      title: '补充单元测试',
      priority: 'medium',
      status: 'todo',
      due: addDays(today, 1),
      note: '先覆盖日期与统计工具',
    },
    {
      id: 'task-3',
      title: '整理需求文档',
      priority: 'low',
      status: 'todo',
      due: addDays(today, 2),
    },
    {
      id: 'task-4',
      title: '初始化前端工程',
      priority: 'high',
      status: 'done',
      due: addDays(today, -1),
    },
    {
      id: 'task-5',
      title: '整理书桌与文具',
      priority: 'low',
      status: 'todo',
    },
  ]
}