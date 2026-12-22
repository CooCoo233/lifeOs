import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'

const read = (path) => readFile(new URL(path, import.meta.url), 'utf8')
const [expect, timePicker, datePicker, baseCss, habitForm, itemSettings, taskDetail, dateUtil, record, mobileTypes, createMenu] =
  await Promise.all([
    read('../src/components/common/ExpectationSettings.vue'),
    read('../src/components/common/BaseTimePicker.vue'),
    read('../src/components/common/BaseDatePicker.vue'),
    read('../src/assets/styles/base.css'),
    read('../src/components/habits/HabitFormCard.vue'),
    read('../src/stores/itemSettings.ts'),
    read('../src/views/TaskDetailView.vue'),
    read('../src/utils/date.ts'),
    read('../../mobile/src/mobile/parts/RecordSheet.vue'),
    read('../../mobile/src/types/index.ts'),
    read('../src/components/common/CreateMenu.vue'),
  ])

test('阶段天数 chips 与计数器同一行容器、窄屏换行（web+mobile）', () => {
  const row = expect.slice(expect.indexOf('expect__row'), expect.indexOf('expect__note', expect.indexOf('expect__row')))
  assert.match(row, /expect__stepper/, '计数器应在 chips 同一行容器内')
  assert.match(expect, /\.expect__row \{[^}]*flex-wrap: wrap/)
  const mRow = record.slice(record.indexOf('阶段天数'), record.indexOf('move-note', record.indexOf('阶段天数')))
  assert.match(mRow, /stage-row/, 'mobile 阶段行应有统一行容器')
  assert.match(record, /\.stage-row \{[^}]*flex-wrap: wrap/)
})

test('BaseTimePicker 点击外部关闭、Esc 只关面板不冒泡', () => {
  assert.match(timePicker, /pointerdown|mousedown/, '应监听外部点击')
  assert.match(timePicker, /contains\(/)
  assert.match(timePicker, /Escape[\s\S]{0,120}stopPropagation|stopPropagation[\s\S]{0,120}Escape/)
})

test('输入 99:99 提示无效且不代改（不夹到 23:59、不清空）', () => {
  assert.doesNotMatch(timePicker, /Math\.min\(23/)
  assert.doesNotMatch(timePicker, /Math\.min\(59/)
  assert.match(timePicker, /时间无效|请输入有效/)
  assert.match(timePicker, /aria-invalid/)
})

test('任务实际完成只显示年月日，历史审计仍保留秒', () => {
  assert.match(dateUtil, /formatBusinessDate/)
  assert.match(taskDetail, /formatBusinessDate\(task\.completed_at\)/)
  assert.doesNotMatch(taskDetail, /formatBusinessTimestamp\(task\.completed_at/)
})

test('频率每周上限 7（一天最多记一次），不静默截断；每月/间隔保留', () => {
  assert.match(itemSettings, /weekly: \[1, 7,/)
  assert.doesNotMatch(habitForm, /Math\.min\(freq\.n, 7\)/)
  assert.doesNotMatch(createMenu, /Math\.min\(spec\.freq\.n, 7\)/)
  assert.match(habitForm, /每周 1–7 次/)
  assert.match(record, /freqType\.value === 'weekly' \? 7/)
  assert.match(mobileTypes, /weekly'\) return \{ type, count: Math\.min\(7,/)
  assert.match(itemSettings, /monthly: \[1, 31,/)
  assert.match(itemSettings, /interval: \[1, 30,/)
})

test('日历弹窗位置/比例统一（bottomLeft + 固定比例宽度）', () => {
  assert.match(datePicker, /placement="bottomLeft"/)
  assert.match(baseCss, /\.lifeos-date-popup \.ant-picker-date-panel \{ width: min\(320px, calc\(100vw - 16px\)\)/)
  assert.match(expect, /\.expect__cal \{[^}]*width: min\(360px, 100%\)/)
})
