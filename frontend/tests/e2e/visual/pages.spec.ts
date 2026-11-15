import { openScreen, workspaceScreens, type Screen } from '../fixtures/screens'
import { test } from '../fixtures/test'
import { captureVisual } from '../fixtures/visual'

test('login desktop', async ({ page }, info) => {
  await openScreen(page, 'login')
  await captureVisual(page, info, 'login-desktop.png')
})

for (const screen of Object.keys(workspaceScreens) as Exclude<Screen, 'login'>[]) {
  if (screen === 'tasks') continue
  test(`${screen} desktop`, async ({ signedIn: page }, info) => {
    await openScreen(page, screen)
    await captureVisual(page, info, `${screen}-desktop.png`)
  })
}

test('tasks desktop', async ({ signedIn: page, seededTasks }, info) => {
  await openScreen(page, 'tasks')
  await captureVisual(page, info, 'tasks-desktop.png')
})
