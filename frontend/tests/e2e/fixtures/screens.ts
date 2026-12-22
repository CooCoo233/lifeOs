import { expect, type Page } from '@playwright/test'
import { workDate } from './environment'

export const workspaceScreens = {
  dashboard: { heading: /^(上午好|中午好|下午好|晚上好|夜深了)，/, path: '/dashboard', ready: (page: Page) => page.getByRole('region', { name: '身体状态' }) },
  habits: { heading: '习惯', path: '/habits', ready: (page: Page) => page.getByRole('region', { name: '习惯清单' }) },
  plans: { heading: '每日计划', path: '/plans', ready: (page: Page) => page.getByRole('complementary', { name: '计划录入与提示' }) },
  tasks: { heading: '任务', path: '/tasks', ready: (page: Page) => page.getByRole('radiogroup', { name: '筛选任务状态' }) },
  history: { heading: '历史记录', path: '/history', ready: (page: Page) => page.getByRole('button', { name: '上个月' }) },
  settings: { heading: '设置', path: '/settings', ready: (page: Page) => page.getByLabel('账户概览') },
} as const

export type Screen = keyof typeof workspaceScreens | 'login'

export async function openScreen(page: Page, screen: Screen): Promise<void> {
  await page.goto(`/${screen}`)
  if (screen === 'login') {
    await expect(page.getByRole('button', { name: '登录', exact: true })).toBeVisible()
    return
  }

  const spec = workspaceScreens[screen]
  await expect(page).toHaveURL(new RegExp(`${spec.path}(?:[?#]|$)`))
  if (screen !== 'settings') await expect(page.getByLabel('当前工作日期', { exact: true })).toHaveValue(workDate)
  await expect(spec.ready(page)).toBeVisible()
}

export async function clickWorkspaceNav(page: Page, screen: keyof typeof workspaceScreens): Promise<void> {
  const nav = page.getByRole('navigation', { name: '主导航', exact: true })
  if (screen === 'tasks') {
    const direct = nav.getByRole('link', { name: '任务', exact: true })
    if (await direct.count()) {
      if (new URL(page.url()).pathname !== '/tasks') await direct.click()
      return
    }
    const group = nav.getByRole('button', { name: '目标', exact: true })
    if (await group.getAttribute('aria-expanded') === 'false') await group.click()
    const task = nav.getByRole('navigation', { name: '目标二级导航' }).getByRole('link', { name: '任务', exact: true })
    await expect(task).toBeVisible()
    if (new URL(page.url()).pathname !== '/tasks') await task.click()
    return
  }
  const linkName = screen === 'dashboard' ? '总览' : screen === 'plans' ? '计划' : workspaceScreens[screen].heading
  await nav.getByRole('link', { name: linkName, exact: true }).click()
}

export async function navigateWorkspace(page: Page, screen: keyof typeof workspaceScreens): Promise<void> {
  await clickWorkspaceNav(page, screen)
  await expect(page).toHaveURL(new RegExp(`${workspaceScreens[screen].path}(?:[?#]|$)`))
  await expect(workspaceScreens[screen].ready(page)).toBeVisible()
}
