import { apiRoutes } from '../../../src/config/api'
import { previousDate, workDate } from '../fixtures/environment'
import { dismissWithEscape, expectNoHorizontalOverflow } from '../fixtures/interaction'
import { navigateWorkspace, openScreen } from '../fixtures/screens'
import { expect, test } from '../fixtures/test'

const desktopViewports = [
  { width: 1280, height: 800 },
  { width: 1440, height: 900 },
  { width: 1920, height: 1080 },
]

for (const viewport of desktopViewports) {
  test(`桌面 UI 首轮修正 ${viewport.width}×${viewport.height}`, async ({ signedIn: page }, info) => {
    await page.setViewportSize(viewport)
    await openScreen(page, 'dashboard')
    const control = (name: string) => page.getByRole('button', { name, exact: true })
    const screenshot = async (name: string) => {
      await page.screenshot({ path: info.outputPath(name + '.png'), animations: 'disabled' })
    }

    await expect(page.getByRole('progressbar', { name: '今日整体完成率' })).toHaveAttribute('aria-valuenow', '43')
    await control('前一天').press('Enter')
    await expect(page.getByLabel('当前工作日期', { exact: true })).toHaveValue(previousDate)
    await expect(page.getByRole('progressbar', { name: '当日整体完成率' })).toHaveAttribute('aria-valuenow', '25')
    await expect(page.getByText('当日整体完成率', { exact: true })).toBeVisible()
    await expect(page.getByRole('heading', { name: '当日习惯', exact: true })).toBeVisible()
    await expect(page.getByRole('heading', { name: '当日计划', exact: true })).toBeVisible()
    await expect(page.getByRole('link', { name: '账户设置' })).toHaveAccessibleDescription('习惯、计划和任务均保存在当前账号，重新登录后仍可查看。')
    await expectNoHorizontalOverflow(page)
    await screenshot('dashboard-past-date')
    await control('回到今天').click()
    await expect(page.getByRole('progressbar', { name: '今日整体完成率' })).toHaveAttribute('aria-valuenow', '43')

    await navigateWorkspace(page, 'plans')
    const form = page.getByRole('complementary', { name: '计划录入与提示' })
    const input = form.getByRole('textbox', { name: '标题' })
    const draftTitle = '日期切换前起草的计划'
    await expect(input).toHaveAccessibleDescription('将保存到 ' + workDate)
    await input.fill(draftTitle)
    await control('前一天').click()
    await expect(input).toHaveValue(draftTitle)
    await expect(input).toHaveAccessibleDescription('将保存到 ' + previousDate)
    await expectNoHorizontalOverflow(page)
    await screenshot('plans-draft-past-date')
    const planResponse = page.waitForResponse(response => new URL(response.url()).pathname === apiRoutes.plans.list
      && response.request().method() === 'POST')
    await page.getByRole('dialog').getByRole('button', { name: '新建计划', exact: true }).click()
    const created = await planResponse
    expect(created.status()).toBe(201)
    expect(created.request().postDataJSON()).toEqual({ date: previousDate, title: draftTitle })
    await control('回到今天').click()
    await expect(page.getByRole('button', { name: '切换完成 ' + draftTitle })).toHaveCount(0)

    await navigateWorkspace(page, 'history')
    const selected = page.getByRole('region', { name: /选中日期.*2024年11月15日/ })
    const day = page.getByRole('button', { name: new RegExp(`^${workDate}，完成率 43%`) })
    await expect(day).toHaveAttribute('aria-pressed', 'true')
    await expect(day.locator('.calendar__day-rate')).toHaveCSS('font-size', '13px')
    for (const label of ['习惯完成率', '计划完成率', '任务完成率']) {
      await expect(selected.getByRole('progressbar', { name: label })).toBeInViewport({ ratio: 1 })
    }
    await expectNoHorizontalOverflow(page)
    await screenshot('history')

    await control('上个月').press('Enter')
    await expect(page.getByRole('heading', { name: '2024 年 10 月' })).toBeVisible()
    await expect(page.getByText(/下方摘要与详情仍对应 2024年11月15日/)).toBeVisible()
    await expect(selected.getByRole('progressbar', { name: '计划完成率' })).toHaveAttribute('aria-valuenow', '25')
    await expectNoHorizontalOverflow(page)
    await screenshot('history-other-month')
    const details = control('查看当日详情')
    const dialog = page.getByRole('dialog', { name: /当日详情.*2024年11月15日/ })
    await details.press('Enter')
    await dismissWithEscape(page, dialog, details)
    await page.getByRole('button', { name: /^2024-10-28，/ }).click()
    await expect(page.getByRole('region', { name: /选中日期.*2024年10月28日/ })).toBeVisible()
    await expect(page.getByText(/下方摘要与详情仍对应/)).toHaveCount(0)

    await test.step('检查习惯、任务和设置的内容、表单和横向溢出', async () => {
      await navigateWorkspace(page, 'habits')
      await expect(page.getByRole('button', { name: '打卡 晨间阅读' })).toHaveAttribute('aria-pressed', 'true')
      await expectNoHorizontalOverflow(page)
      await control('新增习惯').press('Enter')
      await page.getByRole('button', { name: '新建习惯 — 每天重复的小事' }).click()
      const habitName = page.getByRole('textbox', { name: '习惯名称', exact: true })
      await expect(habitName).toBeFocused()
      await habitName.fill('桌面验收草稿')
      await expectNoHorizontalOverflow(page)
      await screenshot('habits-form')
      await page.locator('form').filter({ has: habitName }).getByRole('button', { name: /^取\s*消$/ }).press('Enter')
      await expect(habitName).toBeHidden()

      await navigateWorkspace(page, 'tasks')
      await expect(page.getByText('还没有任务', { exact: true })).toBeVisible()
      await expectNoHorizontalOverflow(page)
      await control('新建任务').press('Enter')
      await page.getByRole('button', { name: '新建任务 — 记下来，做完划掉' }).click()
      const taskTitle = page.getByRole('textbox', { name: '任务名称', exact: true })
      await expect(taskTitle).toBeFocused()
      await taskTitle.fill('桌面验收草稿')
      await expectNoHorizontalOverflow(page)
      await screenshot('tasks-form')
      await page.locator('form').filter({ has: taskTitle }).getByRole('button', { name: /^取\s*消$/ }).press('Enter')
      await expect(taskTitle).toBeHidden()

      await navigateWorkspace(page, 'settings')
      await expect(page.getByText('默认设置为周一起始')).toBeVisible()
      await expect(page.getByRole('radio', { name: '周一', exact: true })).toBeChecked()
      await expectNoHorizontalOverflow(page)
      const logout = control('退出登录')
      await logout.press('Enter')
      const confirmation = page.getByRole('dialog', { name: '退出登录' })
      await expect(confirmation.getByRole('button', { name: '确认退出' })).toBeEnabled()
      await expectNoHorizontalOverflow(page)
      await screenshot('settings-logout')
      await dismissWithEscape(page, confirmation, logout)
    })
  })
}
