import { viewports } from '../fixtures/environment'
import { expectNoHorizontalOverflow } from '../fixtures/interaction'
import { openScreen, workspaceScreens, type Screen } from '../fixtures/screens'
import { expect, test } from '../fixtures/test'

const keyActions = {
  dashboard: '',
  habits: '新增习惯',
  plans: '新建计划',
  tasks: '新建任务',
  history: '查看当日详情',
  settings: '退出登录',
}

for (const [name, viewport] of Object.entries(viewports)) {
  test.describe(`${name} ${viewport.width}×${viewport.height}`, () => {
    test.use({ viewport })

    test('login 不发生横向溢出', async ({ page }) => {
      await openScreen(page, 'login')
      await expectNoHorizontalOverflow(page)
    })

    for (const screen of Object.keys(workspaceScreens) as Exclude<Screen, 'login'>[]) {
      test(`${screen} 正常渲染且不发生横向溢出`, async ({ signedIn: page }) => {
        await openScreen(page, screen)
        expect(await page.evaluate(() => [innerWidth, innerHeight])).toEqual([viewport.width, viewport.height])
        await expectNoHorizontalOverflow(page)

        if (keyActions[screen]) {
          await expect(page.getByRole('button', { name: keyActions[screen], exact: true })).toBeEnabled()
        }
        if (screen === 'habits' || screen === 'plans') {
          const cards = page.locator(`.${screen}__metrics > section`)
          await expect(cards).toHaveCount(3)
          const top = await cards.evaluateAll((items) => items.map((item) => item.getBoundingClientRect().top))
          const wrapped = screen === 'habits' ? viewport.width <= 1000 : viewport.width === viewports.Mobile.width
          if (wrapped) expect(top[1]).toBeGreaterThan(top[0])
          else expect(top[1]).toBe(top[0])
          expect(top[2]).toBe(top[1])
        }

        if (screen !== 'dashboard') return
        const nav = page.getByRole('navigation', { name: '主导航' })
        if (viewport.width <= 768) {
          const menu = page.getByRole('button', { name: '打开导航菜单' })
          await expect(nav).toBeHidden()
          await menu.press('Enter')
          await expect(nav).toBeVisible()
          await nav.getByRole('link', { name: '总览' }).click()
          await expect(nav).toBeHidden()
          await expect(menu).toHaveAttribute('aria-expanded', 'false')
        } else {
          await expect(nav).toBeVisible()
          const sidebar = page.locator('#workspace-sidebar')
          const collapse = page.getByRole('button', { name: '收起侧边栏' })
          if (viewport.width >= 1200) await collapse.press('Enter')
          const expand = page.getByRole('button', { name: '展开侧边栏' })
          await expect(expand).toHaveAttribute('aria-expanded', 'false')
          await expect(sidebar).toHaveCSS('width', '72px')
          await expect(nav.getByRole('button', { name: '目标', exact: true })).toBeVisible()
          await expect(nav.getByRole('link', { name: '总览', exact: true })).toHaveAttribute('aria-current', 'page')
          await expand.press('Enter')
          await expect(collapse).toHaveAttribute('aria-expanded', 'true')
          await expect(sidebar).toHaveCSS('width', viewport.width < 1360 ? '208px' : '228px')
          await expect(nav).toBeVisible()
          await expectNoHorizontalOverflow(page)
          await nav.getByRole('button', { name: '目标', exact: true }).press('Enter')
          await expect(page).toHaveURL('/tasks')
          const subnav = nav.getByRole('navigation', { name: '目标二级导航' })
          await expect(subnav.getByRole('link', { name: '任务', exact: true })).toHaveAttribute('aria-current', 'page')
          await expect(subnav.getByRole('link', { name: '计划', exact: true })).toHaveAttribute('aria-disabled', 'true')
        }
      })
    }
  })
}
