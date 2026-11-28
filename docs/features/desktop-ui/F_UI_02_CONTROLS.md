# F-UI-02 公共表单控件与已完成创建确认

2026-11-27，用户授权统一日期及下拉控件、调整登录注册说明文字，并为兼容任务的已完成创建增加确认。保持现有布局、API、数据语义与发布边界。

## 实施与验收入口

本节的截图和地址为该批次实测记录。当前人工验收使用 [F-INT-01 固定入口](F_INT_01.md)，15733 已停用。

- 登录、注册的表单说明和切换提示使用较柔和的灰色，保留可读对比与原有认证流程。[登录](http://127.0.0.1:15733/login) · [注册](http://127.0.0.1:15733/register) · [登录截图](../../../frontend/.e2e/f-ui-02-controls/login.png)
- 从总览日期控制抽出 `BaseDatePicker`，统一日期字段的中文日历、日期格式、完整点击区域和键盘行为。习惯补记上限、规则生效下限、周期结束日下限、必填及禁用场景仍由调用处传入。历史整页月历和仅选时刻的控件保持各自用途。[总览日历](../../../frontend/.e2e/f-ui-02-controls/dashboard-calendar.png) · [习惯补记日历](../../../frontend/.e2e/f-ui-02-controls/habit-backfill-calendar.png) · [习惯生效日期](../../../frontend/.e2e/f-ui-02-controls/habit-effective-date.png) · [习惯](http://127.0.0.1:15733/habits)
- `BaseSelect` 接管普通单项下拉，复用绿色主题、键盘和约 180 毫秒浮层动效。保留各选项、失效状态与原实体关系。兼容任务三个状态仍以文字及浅蓝、浅黄、浅绿区分。[习惯筛选](../../../frontend/.e2e/f-ui-02-controls/habit-filter.png) · [编辑习惯](../../../frontend/.e2e/f-ui-02-controls/habit-edit-status.png) · [目标](http://127.0.0.1:15732/goals) · [长期计划](http://127.0.0.1:15732/long-term-plans)
- 在「目标 → 任务」的兼容模式，新建任务选择「已完成」后，点击创建显示确认弹窗。返回修改保留状态与字段。确认时走原创建请求。新版创建门禁继续适用。[兼容任务](http://127.0.0.1:15733/tasks) · [确认截图](../../../frontend/.e2e/f-ui-02-controls/task-completed-confirmation.png) · [320px 窄屏日期选择](../../../frontend/.e2e/f-ui-02-controls/task-calendar-320.png)
- 两个本机实例和测试 runner 各用独立 SQLite v17。合成验收账号沿用 `frontend/.e2e/f-ui-02/review-access.txt`。同时登录两个本机端口时，使用普通窗口与无痕窗口分别验收。[隔离启动说明](F_UI_02.md#本机验收)

公共组件约定已写入 [LifeOS 工程手册](../../ENGINEERING.md#4-ui-与验收)。Figma、真实数据库、后端和正式截图基准保持原有状态。

另外可查看[注册](../../../frontend/.e2e/f-ui-02-controls/register.png)、[任务日期](../../../frontend/.e2e/f-ui-02-controls/task-calendar.png)、[目标编辑](../../../frontend/.e2e/f-ui-02-controls/goals-fields.png)、[长期计划编辑](../../../frontend/.e2e/f-ui-02-controls/long-term-plans-fields.png)及[审计筛选](../../../frontend/.e2e/f-ui-02-controls/audit-filters.png)截图。

## 文件范围

- 共用控件与主题涉及 `frontend/src/components/common/BaseDatePicker.vue`、`BaseSelect.vue`、`DateSwitcher.vue`、`frontend/src/assets/styles/base.css`、`variables.css`。
- 业务组件涉及 `frontend/src/components/habits/` 的 `HabitFormCard.vue`、`HabitManagement.vue`，`history/` 的 `AuditTimeline.vue`、`ProgressTrend.vue`，`planning/` 的 `PlanningCatalog.vue`、`PlanningRelationPanel.vue`，`plans/ArrangementEditor.vue`，`tasks/` 的 `TaskFormCard.vue`、`TaskV2Editor.vue`、`TaskTemplatePanel.vue`、`TaskActionPanel.vue`，以及 `layout/AuthDialog.vue`。
- 页面涉及 `frontend/src/views/` 的 `HabitsView.vue`、`PlansView.vue`、`TasksView.vue`、`TaskDetailView.vue`、`GoalDetailView.vue`、`PlanDetailView.vue`。
- 测试涉及 `frontend/tests/e2e/fixtures/interaction.ts`，`e2e/functional/` 下的 `habits.spec.ts`、`habit-history-joint.spec.ts`、`workspace.spec.ts`，`e2e-v14/` 下的 `core-pages.spec.ts`、`core-workflow.spec.ts`、`daily-execution.spec.ts`、`history-recycle.spec.ts`。

静态核对确认 20 个日期组件使用点和 26 个单项选择使用点均通过公共封装。页面日期显示、历史整页月历和仅选时刻的输入保留各自职责。

## 实际验证

命令从 `frontend` 执行。两套自动化 runner 使用独占 SQLite v17 及单 worker。本机 Chromium 验收独立于自动化计数。

| 验证 | 收集 | 通过 | 失败 | 跳过 |
| --- | ---: | ---: | ---: | ---: |
| 兼容首次专项 | 8 | 3 | 5 | 0 |
| 兼容扩大专项 | 15 | 12 | 3 | 0 |
| 兼容习惯与任务第一次复验 | 3 | 1 | 2 | 0 |
| 兼容任务第二次复验 | 2 | 1 | 1 | 0 |
| 兼容任务及习惯历史最终复验 | 2 | 2 | 0 | 0 |
| 新版目标、任务和计划 | 3 | 3 | 0 | 0 |
| 新版每日安排、习惯和周期 | 4 | 4 | 0 | 0 |
| 新版审计、历史与回收站 | 7 | 7 | 0 | 0 |
| 新版跨模块执行 | 5 | 5 | 0 | 0 |
| 新版只读安排与模板 | 1 | 1 | 0 | 0 |

- [兼容首次专项](../../../frontend/playwright-report/run-67PjDq/index.html) · [兼容扩大专项](../../../frontend/playwright-report/run-xCKcNQ/index.html) · [兼容第一次复验](../../../frontend/playwright-report/run-gj1Jns/index.html) · [兼容第二次复验](../../../frontend/playwright-report/run-1e502K/index.html) · [兼容最终复验](../../../frontend/playwright-report/run-qFlLMM/index.html)
- [新版清单、关联和门禁](../../../frontend/playwright-report/run-v14-7ww8uz/index.html) · [新版每日安排最终复验](../../../frontend/playwright-report/run-v14-82G0l8/index.html) · [历史与回收站](../../../frontend/playwright-report/run-v14-qKxzyD/index.html) · [跨模块执行](../../../frontend/playwright-report/run-v14-LMnbb8/index.html) · [只读模式](../../../frontend/playwright-report/run-v14-2JtLDu/index.html)
- 首轮暴露出下拉可访问名称、日期键盘确认和关闭焦点问题，相关用例最终通过。删除用例等待编辑弹窗退出并恢复焦点后再发起下一操作。兼容与新版用例实际操作屏幕上的下拉和日期控件，保留状态、权限、API 字段、写入次数及持久化断言。各次复验有重叠，兼容共覆盖 16 个不同用例，新版共覆盖 20 个。B1D-001 沿用延期记录，本轮未复跑。
- 新版清单首轮 1/3，每日安排前两轮均 2/4。保留[清单首轮](../../../frontend/playwright-report/run-v14-BRiyqg/index.html)、[每日安排首轮](../../../frontend/playwright-report/run-v14-fEkUzt/index.html)和[中间轮](../../../frontend/playwright-report/run-v14-nFOwK9/index.html)的失败证据。
- 实际 Chromium 验证了登录注册说明、总览与补记日历、习惯频率和状态、目标及长期计划编辑、审计筛选、320px 弹层，以及任务确认前无 POST 和取消保留草稿。隔离自动化验证确认后恰好发出一次 `status: 'done'` 的原创建请求。[本机浏览器日志](../../../frontend/.e2e/f-ui-02-controls/browser-verified.log)
- `npm run type-check`、`npm run build`、`git diff --check` 通过。其他模块全量测试未执行。[类型检查](../../../frontend/.e2e/f-ui-02-controls/type-check.log) · [构建](../../../frontend/.e2e/f-ui-02-controls/build.log)

```powershell
node tests/e2e/fixtures/run.mjs functional/habits.spec.ts functional/workspace.spec.ts functional/tasks.spec.ts smoke/login.spec.ts --grep '新建每日习惯|周目标|归档和恢复|习惯与计划|Tasks |Dashboard 无当日|访客可访问|注册'
node tests/e2e/fixtures/run.mjs functional/habits.spec.ts functional/workspace.spec.ts --grep '新建每日习惯|Tasks 新增校验|Tasks 和 Settings'
node tests/e2e/fixtures/run.mjs functional/workspace.spec.ts --grep 'Tasks 新增校验|Tasks 和 Settings'
node tests/e2e/fixtures/run.mjs functional/workspace.spec.ts functional/habit-history-joint.spec.ts --grep 'Tasks 新增校验|真实 Chromium：登录、预约 PATCH'

$env:VITE_LIFEOS_F3_MODE = 'core'
node tests/e2e/fixtures/v14_run.mjs core-pages.spec.ts
$env:LIFEOS_F3_EXECUTION_FIXTURES = '1'
node tests/e2e/fixtures/v14_run.mjs daily-execution.spec.ts
Remove-Item Env:LIFEOS_F3_EXECUTION_FIXTURES
$env:LIFEOS_F3_HISTORY_FIXTURES = '1'
node tests/e2e/fixtures/v14_run.mjs history-recycle.spec.ts
Remove-Item Env:LIFEOS_F3_HISTORY_FIXTURES
$env:LIFEOS_F3_WORKFLOW_FIXTURES = '1'
node tests/e2e/fixtures/v14_run.mjs core-workflow.spec.ts
Remove-Item Env:LIFEOS_F3_WORKFLOW_FIXTURES
$env:VITE_LIFEOS_F3_MODE = 'read'
$env:LIFEOS_F3_EXECUTION_FIXTURES = '1'
node tests/e2e/fixtures/v14_run.mjs daily-execution.spec.ts
Remove-Item Env:LIFEOS_F3_EXECUTION_FIXTURES
Remove-Item Env:VITE_LIFEOS_F3_MODE

node .e2e/f-ui-02-controls/review.mjs
```
