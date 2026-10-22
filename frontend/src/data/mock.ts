import type { Habit, PlanItem, Task } from '@/types'

/** 首页静态模拟数据，后续替换为接口数据 */
export const mockHabits: Habit[] = [
  { id: 'h1', name: '早起', completed: true, streak: 12 },
  { id: 'h2', name: '阅读 30 分钟', completed: true, streak: 7 },
  { id: 'h3', name: '运动', completed: false, streak: 3 },
  { id: 'h4', name: '写日记', completed: false, streak: 5 },
]

export const mockPlans: PlanItem[] = [
  { id: 'p1', time: '09:00', title: '梳理本周目标', done: true },
  { id: 'p2', time: '11:00', title: '前端框架搭建', done: true },
  { id: 'p3', time: '15:00', title: '整理项目文档', done: false },
  { id: 'p4', time: '20:00', title: '复盘与记录', done: false },
]

export const mockTasks: Task[] = [
  { id: 't1', title: '完善 LifeOS 页面骨架', priority: 'high', status: 'doing', due: '今天' },
  { id: 't2', title: '补充单元测试', priority: 'medium', status: 'todo', due: '明天' },
  { id: 't3', title: '整理需求文档', priority: 'low', status: 'todo' },
  { id: 't4', title: '初始化前端工程', priority: 'high', status: 'done', due: '昨天' },
]