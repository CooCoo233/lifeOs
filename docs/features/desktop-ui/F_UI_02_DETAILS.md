# F-UI-02 人工验收交互细节整改

2026-11-27，用户认可整体实施并授权局部整改。范围为习惯日期与管理、兼容任务表单和共用侧栏动效。其它页面保持原验收范围。

## 实施

- 习惯兼容页的「打卡日期与历史补记」支持点击整个业务日期输入区打开原生日历。沿用键盘输入、未来日期限制和原日期处理。习惯管理的「筛选计划」和「选择已有日程」按 Frame `65:1365` 的关联区调整样式。保留本机原生选项列表和关联流程。关闭后待退出过渡完成再卸载，预约编辑在管理弹窗关闭后打开。
- 兼容任务的高级设置用约 180 毫秒展开收起。保留日期、备注等草稿和原新建弹窗动画。状态下拉项和选中值分别使用浅蓝、浅黄、浅绿，仍显示原状态文字。「高」优先级增加暖色小圆点。开启下拉时优先关闭下拉，再响应弹窗关闭。
- 一级「目标」的二级顺序改为「任务、目标、计划」。切换到其它一级导航时，二级区用同一折叠过渡收起。正常模式默认进入目标页，兼容模式默认进入任务，其他目标和计划入口明确显示兼容模式限制。原路径和发布门禁继续适用。
- 公用动效使用 120 毫秒反馈和 180 毫秒折叠。侧栏、按钮、输入与下拉复用现有 CSS 与组件过渡。减少动态效果时折叠立即完成。测试证据和页面截图单独保存，历史视觉基准保留。

## 本机验收

本节保留该批次的实测地址。当前人工验收使用 [F-INT-01 固定入口](F_INT_01.md)，15733 已停用。

- [习惯管理和兼容任务](http://127.0.0.1:15733/habits) · [兼容任务](http://127.0.0.1:15733/tasks)。15733 的健康检查返回 200，Vite 前端为兼容模式。目标与长期计划在该模式不可用。
- [目标](http://127.0.0.1:15732/goals) · [长期计划](http://127.0.0.1:15732/long-term-plans)。15732 的健康检查返回 200，Vite 前端使用既有新版验收模式。真实浏览器核对两页可从导航打开，刷新后正确高亮。
- 两套本机实例各用独立 SQLite v17，自动化另用临时隔离库。账号见 Git 忽略目录 `frontend/.e2e/f-ui-02/review-access.txt`。同一时间打开两套实例可分别使用普通和无痕窗口。
- 实际截图包含[习惯管理](../../../frontend/.e2e/f-ui-02-details/habit-management.png)、[任务高级设置](../../../frontend/.e2e/f-ui-02-details/task-advanced.png)、[任务状态和优先级](../../../frontend/.e2e/f-ui-02-details/task-edit-status.png)、[目标导航](../../../frontend/.e2e/f-ui-02-details/goals-navigation.png)及[长期计划导航](../../../frontend/.e2e/f-ui-02-details/plans-navigation.png)。

## 文件范围

- `frontend/src/assets/styles/` 的 `base.css` 和 `variables.css`。
- `frontend/src/components/` 的 `common/BaseModal.vue`、`habits/HabitManagement.vue`、`layout/AppSidebar.vue`、`tasks/TaskFormCard.vue` 和 `tasks/TaskWorkspaceNav.vue`，以及 `frontend/src/views/HabitsView.vue` 与 `frontend/src/router/index.ts`。
- `frontend/tests/e2e/functional/workspace.spec.ts`、`frontend/tests/e2e-v14/core-pages.spec.ts`。任务写入和模式门禁的业务断言保留。

## 实际验证

命令从 `frontend` 执行。自动化均在独占 SQLite v17 单 worker 运行。

| 运行 | 收集 | 通过 | 失败 | 跳过 |
| --- | ---: | ---: | ---: | ---: |
| 常规影响范围首轮 | 15 | 13 | 2 | 0 |
| 习惯全组和任务第一次复验 | 7 | 5 | 2 | 0 |
| 任务标签及下拉交互的中间复验 | 2 | 0 | 2 | 0 |
| 兼容任务写入最终复验 | 2 | 2 | 0 | 0 |
| 新版只读页、深链接和门禁 | 1 | 1 | 0 | 0 |

- [首轮](../../../frontend/playwright-report/run-vB9M6q/index.html) · [习惯全组](../../../frontend/playwright-report/run-yezaxJ/index.html) · [任务中间复验](../../../frontend/playwright-report/run-1Vnc9L/index.html) · [任务最终复验](../../../frontend/playwright-report/run-6A4spS/index.html) · [新版只读](../../../frontend/playwright-report/run-v14-HzHp2H/index.html)
- 首轮及中间轮两个任务用例在下拉定位或打开步骤超时。修正读屏重复标签，以可见下拉完成测试选择。最终复验验证了创建、编辑、改期、删除和统计联动，HTTP 状态、保存字段与持久化断言保持原标准。
- 实际 Chromium 验收检查两个本机模式、日期正文打开原生选择器、管理弹窗退出动画和焦点恢复、任务高级区和导航的过渡事件、三状态配色、键盘选择、草稿保留及减少动态效果。[验收日志](../../../frontend/.e2e/f-ui-02-details/browser-final.log)
- `npm run type-check`、`npm run build`、`git diff --check` 通过。本轮未重复执行其它页面全量测试。[类型检查](../../../frontend/.e2e/f-ui-02-details/type-check.log) · [构建](../../../frontend/.e2e/f-ui-02-details/build.log)

```powershell
node tests/e2e/fixtures/run.mjs functional/habits.spec.ts functional/tasks.spec.ts functional/workspace.spec.ts --grep 'Tasks|习惯|七日|周目标|任务'
node tests/e2e/fixtures/run.mjs functional/habits.spec.ts functional/workspace.spec.ts --grep '新建每日习惯|周目标分段|归档和恢复|习惯与计划多对多|七日完成率|Tasks 新增校验|Tasks 改期'
node tests/e2e/fixtures/run.mjs functional/workspace.spec.ts --grep 'Tasks 新增校验|Tasks 改期'
$env:VITE_LIFEOS_F3_MODE = 'read'
node tests/e2e/fixtures/v14_run.mjs core-pages.spec.ts
Remove-Item Env:VITE_LIFEOS_F3_MODE
node .e2e/f-ui-02-details/review.mjs
```
