import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'

const read = (path) => readFile(new URL(path, import.meta.url), 'utf8')
const [search, habits, menu] = await Promise.all([
  read('../src/components/layout/GlobalSearch.vue'),
  read('../src/views/HabitsView.vue'),
  read('../src/components/common/CreateMenu.vue'),
])

test('搜索下拉顶部有分类筛选：全部/习惯/计划/任务/目标/长期计划', () => {
  for (const label of ['全部', '习惯', '计划', '任务', '目标', '长期计划']) {
    assert.match(search, new RegExp(`label: '${label}'`))
  }
  assert.match(search, /global-search__cats/)
  assert.match(search, /category\.value === 'all' \|\| doc\.page === category\.value/)
})

test('习惯改名后列表立即显示新名（预约规则名优先）', () => {
  assert.match(habits, /displayName\(habit\)/)
  assert.match(habits, /scheduled_rule\?\.name/)
})

test('推荐打开时给旧版无标识条目补来源标识', () => {
  assert.match(menu, /legacyRecoMarkers/)
  assert.match(menu, /saveRecoMarker\(markerKind\[page\], row\.id, row\.recoId, ownerId\)/)
})
