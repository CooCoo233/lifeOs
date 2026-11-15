import { expect, type Page } from '@playwright/test'
import { workDate } from './environment'

export const workspaceScreens = {
  dashboard: { heading: '总览', ready: (page: Page) => page.getByRole('progressbar', { name: '今日整体完成率' }) },
  habits: { heading: '习惯养成', ready: (page: Page) => page.getByRole('list', { name: '近七日习惯完成率' }) },
  plans: { heading: '每日计划', ready: (page: Page) => page.getByRole('list', { name: '按时间安排的计划' }) },
  tasks: { heading: '任务', ready: (page: Page) => page.getByRole('radiogroup', { name: '筛选任务状态' }) },
  history: { heading: '历史记录', ready: (page: Page) => page.getByRole('progressbar', { name: '计划完成率' }) },
  settings: { heading: '设置', ready: (page: Page) => page.getByRole('radio', { name: '周一' }) },
} as const

export type Screen = keyof typeof workspaceScreens | 'login'

export async function openScreen(page: Page, screen: Screen): Promise<void> {
  await page.goto(`/${screen}`)
  if (screen === 'login') {
    await expect(page.getByRole('button', { name: '登录', exact: true })).toBeVisible()
    return
  }

  const spec = workspaceScreens[screen]
  await expect(page.getByRole('heading', { level: 1, name: spec.heading })).toBeVisible()
  await expect(page.getByLabel('当前工作日期', { exact: true })).toHaveValue(workDate)
  await expect(spec.ready(page)).toBeVisible()
}

export async function navigateWorkspace(page: Page, screen: keyof typeof workspaceScreens): Promise<void> {
  const nav = page.getByRole('navigation', { name: '主导航' })
  const label = screen === 'habits' ? '习惯' : workspaceScreens[screen].heading
  await nav.getByRole('link', { name: label, exact: true }).click()
  await expect(page.getByRole('heading', { level: 1, name: workspaceScreens[screen].heading })).toBeVisible()
  await expect(workspaceScreens[screen].ready(page)).toBeVisible()
}
