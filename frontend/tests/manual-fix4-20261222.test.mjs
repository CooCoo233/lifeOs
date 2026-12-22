import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'

const read = (path) => readFile(new URL(path, import.meta.url), 'utf8')
const [dashboard, dialog, types] = await Promise.all([
  read('../src/views/DashboardView.vue'),
  read('../src/components/common/DeleteImpactDialog.vue'),
  read('../src/types/recycleBin.ts'),
])

test('总览习惯显示预约新名，与习惯页同源', () => {
  assert.match(dashboard, /scheduled_rule/)
  assert.match(dashboard, /independentPlans/)
  assert.match(dashboard, /displayName/)
})

test('回收站同名恢复先提示并可改名恢复或取消', () => {
  assert.match(types, /name_conflict/)
  assert.match(types, /new_name/)
  assert.match(dialog, /name_conflict/)
  assert.match(dialog, /改名恢复/)
  assert.match(dialog, /newName/)
})
