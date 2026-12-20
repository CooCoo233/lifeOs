import {
  CalendarDays, Check, ChevronLeft, ChevronRight, Circle, CircleCheck, Flag,
  History, LayoutDashboard, ListTodo, Menu, Pencil, Plus, Settings, Target,
  Trash2, X,
} from '@lucide/vue'
import type { Component } from 'vue'

/** 全站图标统一使用 Lucide（@lucide/vue）：线条风格，颜色随 currentColor 跟随主题。
 * 新增图标只需在此登记语义名，调用方用 <BaseIcon :icon="icons.xxx" />。 */
export const icons = {
  dashboard: LayoutDashboard,
  habits: CircleCheck,
  plans: CalendarDays,
  tasks: ListTodo,
  history: History,
  settings: Settings,
  calendar: CalendarDays,
  menu: Menu,
  previous: ChevronLeft,
  next: ChevronRight,
  check: Check,
  plus: Plus,
  edit: Pencil,
  delete: Trash2,
  close: X,
  circle: Circle,
  goals: Target,
  longTerm: Flag,
} as const satisfies Record<string, Component>

export type IconComponent = (typeof icons)[keyof typeof icons]

/** 旧 iconfont symbolId 兼容映射，仅供 BaseIcon 过渡；新代码请用 icons 语义名。 */
export const legacySymbolIcons: Record<string, IconComponent> = {
  'icon-dashboard': icons.dashboard,
  'icon-check': icons.check,
  'icon-calendar': icons.plans,
  'icon-calendarrili': icons.calendar,
  'icon-task': icons.tasks,
  'icon-history': icons.history,
  'icon-setting': icons.settings,
  'icon-menu': icons.menu,
  'icon-left1': icons.previous,
  'icon-right1': icons.next,
  'icon-left': icons.previous,
  'icon-right': icons.next,
  'icon-plus': icons.plus,
  'icon-edit': icons.edit,
  'icon-delete': icons.delete,
  'icon-close': icons.close,
  'icon-circle': icons.circle,
  'icon-habitat': icons.habits,
}
