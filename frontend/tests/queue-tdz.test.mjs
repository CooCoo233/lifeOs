import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'
const read = (p) => readFile(new URL(p, import.meta.url), 'utf8')

// watch(allDoneToday) 在 setup 期间求值 computed -> derived -> serverDay -> queue；
// queue 若声明在后，const TDZ 抛 ReferenceError，内容区空白（2026-12-25 Coo 实证）。
for (const [name, path] of [['习惯页', '../src/views/HabitsView.vue'], ['总览', '../src/views/DashboardView.vue']]) {
  test(`${name}：queue 声明在 serverDay 首次求值之前`, async () => {
    const src = await read(path)
    const queueAt = src.indexOf('const queue = useHabitDayQueue()')
    const watchAt = src.indexOf('watch(allDoneToday')
    assert.ok(queueAt >= 0 && watchAt >= 0)
    assert.ok(queueAt < watchAt, `queue@${queueAt} 应在 watch(allDoneToday)@${watchAt} 之前`)
  })
}
