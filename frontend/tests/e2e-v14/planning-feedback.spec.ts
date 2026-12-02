import { randomUUID } from 'node:crypto'
import { expect, test, type APIRequestContext } from '@playwright/test'
import { enterDate } from '../e2e/fixtures/interaction'
import { watchFieldMotion } from '../e2e/fixtures/formMotion'

if (process.env.LIFEOS_VISIBLE_CHROME === '1') test.use({ channel: 'chrome', headless: false })

const origin = 'http://127.0.0.1:4188'

async function login(request: APIRequestContext) {
  const response = await request.post('/api/auth/login', {
    headers: { Origin: origin },
    data: { username: 'f3-a', password: process.env.LIFEOS_V14_PASSWORD, cookie_session: true },
  })
  expect(response.status()).toBe(200)
  return { Authorization: 'Bearer ' + (await response.json()).access_token }
}


if (process.env.VITE_LIFEOS_F3_MODE === 'core') {
  test('planning error is visibly displaced, repeats and respects reduced motion', async ({ page, context }, info) => {
    await login(context.request)
    await page.emulateMedia({ reducedMotion: 'no-preference' })
    await page.goto('/long-term-plans')
    await page.bringToFront()
    await page.getByRole('button', { name: '新建计划', exact: true }).click()
    const form = page.getByRole('dialog', { name: '新建长期计划' })
    const name = form.getByRole('textbox', { name: '长期计划名称' })
    const submit = form.getByRole('button', { name: '创建计划', exact: true })
    const samples = []
    const readDefault = await watchFieldMotion(form.locator('form'), [name])
    await submit.click()
    await expect(name).toHaveAttribute('aria-invalid', 'true')
    samples.push({ attempt: 'default-name-only-click', ...await readDefault() })
    await form.getByRole('button', { name: '更多设置' }).click()
    const start = form.getByLabel('开始日期', { exact: true })
    const end = form.getByLabel('结束日期（选填）', { exact: true })
    await enterDate(start, '2026-12-10')
    await enterDate(end, '2026-12-01')
    for (const attempt of ['first', 'repeat', 'reduce']) {
      if (attempt === 'reduce') await page.emulateMedia({ reducedMotion: 'reduce' })
      const read = await watchFieldMotion(form.locator('form'), [name, end])
      await submit.click()
      await expect(name).toHaveAttribute('aria-invalid', 'true')
      await expect(end).toHaveAttribute('aria-invalid', 'true')
      samples.push({ attempt, ...await read() })
    }
    await name.fill('有效的计划名称')
    await expect(name).toHaveAttribute('aria-invalid', 'false')
    await enterDate(end, '2026-12-15')
    await expect(end).not.toHaveAttribute('aria-invalid', 'true')
    await page.emulateMedia({ reducedMotion: 'no-preference' })
    await name.fill('')
    const readName = await watchFieldMotion(form.locator('form'), [name])
    await name.press('Enter')
    await expect(name).toHaveAttribute('aria-invalid', 'true')
    await expect(name).toBeFocused()
    samples.push({ attempt: 'name-only-enter', ...await readName() })
    await info.attach('rendered-field-motion', { body: JSON.stringify(samples, null, 2), contentType: 'application/json' })
    for (const sample of samples) {
      expect(sample.visibility).toBe('visible')
      if (process.env.LIFEOS_VISIBLE_CHROME === '1') expect(sample.browser).not.toContain('HeadlessChrome')
      for (let i = 0; i < sample.durations.length; i++) {
        expect(sample.inputStayedMounted[i]).toBe(true)
        const offsets = sample.frames.map(frame => frame.offsets[i]!)
        if (sample.attempt === 'reduce') {
          expect(sample.durations[i]).toEqual([])
          expect(Math.max(...offsets.map(Math.abs))).toBeLessThan(0.5)
        } else {
          expect(Math.min(...offsets)).toBeLessThanOrEqual(-3)
          expect(Math.max(...offsets)).toBeGreaterThanOrEqual(3)
          expect(sample.durations[i]).toHaveLength(1)
          expect(sample.durations[i]![0]).toBeGreaterThanOrEqual(180)
          expect(sample.durations[i]![0]).toBeLessThanOrEqual(220)
          expect(sample.finished[i]).toBe(true)
          expect(Math.abs(offsets.at(-1)!)).toBeLessThan(0.5)
        }
      }
      if (sample.attempt !== 'reduce') expect(sample.frames.some(frame => frame.offsets.every(x => Math.abs(x) >= 2.5))).toBe(true)
    }
    await form.getByRole('button', { name: '取消', exact: true }).click()
    await expect(form).toBeHidden()
  })

  test('three phases created through the UI are appended after the default phase', async ({ page, context }, info) => {
    await page.emulateMedia({ reducedMotion: 'no-preference' })
    await page.addInitScript(() => {
      document.addEventListener('animationstart', event => {
        if (!(event.target instanceof HTMLElement) || !event.target.classList.contains('ant-modal')) return
        const classes = event.target.classList
        if (classes.contains('ant-zoom-enter-active') || classes.contains('ant-zoom-appear-active')) {
          document.documentElement.dataset.phaseDialogEntered = 'true'
        }
        if (classes.contains('ant-zoom-leave-active')) document.documentElement.dataset.phaseDialogLeft = 'true'
      })
    })
    const headers = await login(context.request)
    const response = await context.request.post('/api/v2/plans', {
      headers: { ...headers, 'Idempotency-Key': randomUUID() },
      data: { name: '阶段追加专项计划', kind: 'staged', start_date: '2020-01-01', enable_phases: true },
    })
    expect(response.status(), await response.text()).toBe(201)
    const plan = await response.json()
    const endpoint = `/api/v2/plans/${plan.id}/phases`
    await page.goto('/long-term-plans/' + plan.id)
    const rows = page.locator('[data-child-id]')
    await expect(rows).toHaveCount(1)
    await expect(rows.first()).toHaveAttribute('data-child-id', plan.default_phase_id)
    const created = []
    for (const [i, title] of ['专项阶段丙', '专项阶段甲', '专项阶段乙'].entries()) {
      await page.getByRole('button', { name: '新建阶段', exact: true }).click()
      const form = page.getByRole('dialog', { name: '新建计划阶段' })
      if (i === 0) await expect(page.locator('html')).toHaveAttribute('data-phase-dialog-entered', 'true')
      await form.getByRole('textbox', { name: '阶段名称' }).fill(title)
      const saved = page.waitForResponse(res => new URL(res.url()).pathname === endpoint && res.request().method() === 'POST')
      await form.getByRole('button', { name: '创建阶段', exact: true }).click()
      const res = await saved
      expect(res.status()).toBe(201)
      expect(res.request().postDataJSON()).not.toHaveProperty('position')
      const phase = await res.json()
      expect(phase).toMatchObject({ name: title, position: i + 1, plan_id: plan.id })
      if (i === 0) await expect(page.locator('html')).toHaveAttribute('data-phase-dialog-left', 'true')
      created.push(phase)
      await expect(rows).toHaveCount(i + 2)
      await expect(rows.last()).toHaveAttribute('data-child-id', phase.id)
    }
    const listed = await context.request.get(endpoint, { headers })
    expect(listed.status()).toBe(200)
    const phases: Array<{ id: string; name: string; position: number }> = await listed.json()
    const ids = [plan.default_phase_id, ...created.map(phase => phase.id)]
    expect(phases.map(phase => phase.position)).toEqual([0, 1, 2, 3])
    expect(phases.map(phase => phase.id)).toEqual(ids)
    await page.reload()
    await expect(rows.locator('strong')).toHaveText(phases.map(phase => phase.name))
    expect(await rows.evaluateAll(elements => elements.map(element => element.getAttribute('data-child-id')))).toEqual(ids)
    await info.attach('phase-order', { body: JSON.stringify(phases.map(({ id, name, position }) => ({ id, name, position })), null, 2), contentType: 'application/json' })
  })
}
