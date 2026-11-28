# F-UI-02 八个工作台页面

当前人工验收统一使用 [F-INT-01](F_INT_01.md)，下文双实例入口为历史记录。二级导航变更见[交互细节整改](F_UI_02_DETAILS.md)。本页保留八页首次实施的证据。

## 审核与实施依据

2026-11-27，用户确认最新 Figma Page 1 已通过人工审核，授权以《LifeOS_UI_FINAL_人工审核》为本批标准，按公共布局、日常执行、任务与目标计划、历史与设置实施并逐组浏览器验证。单日详情延用现有内容与交互。验收后停在人工审核。

开工为 `feature/auth`、HEAD `e9c3764`，保留工作区既有修改。本地 Figma Agent MCP 对正式文件的设计上下文及截图均返回文件未连接。使用用户授权的最新人工审核包原尺寸 PNG、Frame ID 和节点层级与属性，按其中正式主画面和交互画面实施。截图仅用作设计对照。使用现有 Vue、Ant Design Vue 和本地图标资源。

首次实施时二级顺序为「目标、任务、计划」。随后人工验收改为「任务、目标、计划」。默认兼容部署通过「目标」进入任务，目标与计划不可用。新版模式进入目标列表。原路径、登录回跳与权限守卫沿用。

## 实施与证据

桌面默认截图连接本机新版隔离 SQLite v17。所有标注的数据按该环境的真值渲染。固定的设计样例与运行数据可以有不同日期、名称、条目数、进度或状态。

| 页面及正式 Frame | 实施要点与视觉差异 | Chromium 实际截图 |
| --- | --- | --- |
| 总览 `2:2` | 还原工作日页头、问候与计划执行、两组记录和简报卡。实际完成未知保留未知与已记录数量。备用简报按真实采集状态呈现。任务完成沿用详情确认 | [1440](../../../frontend/.e2e/f-ui-02/dashboard-1440x900.png) · [1280](../../../frontend/.e2e/f-ui-02/dashboard-1280x800.png) · [1920](../../../frontend/.e2e/f-ui-02/dashboard-1920x1080.png) |
| 习惯 `8:2` | 日频指标、历史补记、行勾选和管理、七日图、周目标。写入与撤销走原服务，保留失败、待核对及独立来源。今天与历史日期按实际可操作性显示不同内容 | [1440](../../../frontend/.e2e/f-ui-02/habits-1440x900.png) · [1280](../../../frontend/.e2e/f-ui-02/habits-1280x800.png) · [1920](../../../frontend/.e2e/f-ui-02/habits-1920x1080.png) |
| 每日计划 `8:208` | 已接入的任务和独立日程按真实时刻合并在时间轴，保留各自操作与统计。仅有计划执行日的任务没有编辑安排入口。到期独列，已有关联流程与周期模板继续真实可用 | [1440](../../../frontend/.e2e/f-ui-02/daily-plan-1440x900.png) · [1280](../../../frontend/.e2e/f-ui-02/daily-plan-1280x800.png) · [1920](../../../frontend/.e2e/f-ui-02/daily-plan-1920x1080.png) |
| 任务 `8:403`、`63:564` | 新版六状态筛选及独立详情，兼容版三筛选、有／无截止日期分组及真实增删。简洁创建和高级表单沿用原命令，必填错误在原字段内呈现。无记录和筛选无结果区分 | [1440](../../../frontend/.e2e/f-ui-02/tasks-1440x900.png) · [1280](../../../frontend/.e2e/f-ui-02/tasks-1280x800.png) · [1920](../../../frontend/.e2e/f-ui-02/tasks-1920x1080.png) · [兼容版](../../../frontend/.e2e/f-ui-02/tasks-compat-1440x900.png) |
| 目标 `43:147` | 两栏列表及选中项进度、里程碑与计划预览。读真实数据，名称保留到独立详情的链接。返回恢复筛选、页码与焦点 | [1440](../../../frontend/.e2e/f-ui-02/goals-1440x900.png) · [1280](../../../frontend/.e2e/f-ui-02/goals-1280x800.png) · [1920](../../../frontend/.e2e/f-ui-02/goals-1920x1080.png) |
| 长期计划 `43:263` | 两栏列表、阶段与关联预览，计划详情沿用现有阶段、关系与动作。只读状态由原发布条件决定 | [1440](../../../frontend/.e2e/f-ui-02/long-term-plans-1440x900.png) · [1280](../../../frontend/.e2e/f-ui-02/long-term-plans-1280x800.png) · [1920](../../../frontend/.e2e/f-ui-02/long-term-plans-1920x1080.png) |
| 历史 `49:1032` | 月历与所选日摘要双栏，已有记录圆点、实时与冻结快照独立。兼容模式保留旧完成率热力。单日详情内容与操作延用原实现 | [1440](../../../frontend/.e2e/f-ui-02/history-1440x900.png) · [1280](../../../frontend/.e2e/f-ui-02/history-1280x800.png) · [1920](../../../frontend/.e2e/f-ui-02/history-1920x1080.png) |
| 设置 `8:601` | 账户、周起始偏好、数据管理与关于页面四区。保留待保存、失败与原结果核对，回收站对应已开放模式 | [1440](../../../frontend/.e2e/f-ui-02/settings-1440x900.png) · [1280](../../../frontend/.e2e/f-ui-02/settings-1280x800.png) · [1920](../../../frontend/.e2e/f-ui-02/settings-1920x1080.png) |

- 细节截图包括 [习惯创建](../../../frontend/.e2e/f-ui-02/habit-create.png)、[习惯历史日](../../../frontend/.e2e/f-ui-02/habit-historical-1440x900.png)、[编辑已有安排](../../../frontend/.e2e/f-ui-02/daily-arrangement-edit.png)、[任务筛选](../../../frontend/.e2e/f-ui-02/task-filter.png)、[任务必填状态](../../../frontend/.e2e/f-ui-02/task-create-required.png)、[任务高级设置](../../../frontend/.e2e/f-ui-02/task-create-advanced.png)、[长标题任务](../../../frontend/.e2e/f-ui-02/task-long-title-1280x800.png)、[任务详情](../../../frontend/.e2e/f-ui-02/task-detail.png)、[任务编辑](../../../frontend/.e2e/f-ui-02/task-edit.png)、[目标详情](../../../frontend/.e2e/f-ui-02/goal-detail.png)、[计划详情](../../../frontend/.e2e/f-ui-02/long-term-plan-detail.png)、[日历偏好草稿](../../../frontend/.e2e/f-ui-02/settings-preference-draft.png)、[实时日详情](../../../frontend/.e2e/f-ui-02/history-live-detail.png)及[冻结详情](../../../frontend/.e2e/f-ui-02/history-frozen-detail.png)。
- 本轮发现含习惯条目的 v3 冻结快照返回 201、重新 GET 200 却无法查看。冻结日统计使用 `created_at_date`，实时 API 序列化别名为 `createdAt`。前端在既有严格校验前识别冻结字段，保留冻结正文、所有其他字段验证和详情内容。真实保存与刷新读回见专项浏览器回归。
- 发布边界沿用原能力。新版任务、目标、长期计划的创建，以及直接新增或取消任务安排、周期模板创建、设置导入和导出，继续受既有门禁约束。兼容任务创建与独立日程写入仍可使用。新版只读模式、关联候选和回收站操作各自尊重已有权限。真实数据库、后端、迁移与 Figma 未操作，正式视觉基准未替换。

## 视觉差异与操作步数

- 页头、侧栏、内容栅格、清单、日历与主要弹窗按原尺寸导出逐页对照。保留 Ant Design Vue 和现有浏览器表单控件，日期下拉、系统字形、部分图标与参考像素有差异。目标或长期计划的关系编辑沿用原有表单，任务生命周期操作沿用详情动作区。业务状态、空状态和不可用态按真实数据及门禁呈现，列表密度会随真实数据而变。
- 键盘与鼠标验证了习惯打卡和撤销各 1 步，浏览器文档保持同一实例。兼容任务简洁创建为打开窗口、填写名称、提交 3 步。任务详情编辑从详情开始为打开编辑、修改、保存 3 步。删除从列表操作入口开始需删除、确认 2 步。设置偏好为选择、保存 2 步，刷新后读回。目标和长期计划从列表名称直接进入详情，返回原筛选、页或操作焦点。
- 在 1280×800、1440×900、1920×1080 检查主要内容、视口横向溢出、列表和长标题。兼容模式另录 1440×900。已有测试覆盖窄屏导航、详情和键盘操作。截图与运行日志属于本地验收证据。

## 本次修改文件

以下路径相对仓库根目录。此前工作区已有改动继续保留。

- 公共布局：`frontend/src/layouts/AppLayout.vue`、`frontend/src/router/index.ts`、`frontend/src/components/layout/AppSidebar.vue`、`frontend/src/components/layout/AppHeader.vue`、`frontend/src/components/common/DateSwitcher.vue`、`frontend/src/components/tasks/TaskWorkspaceNav.vue`。
- 页面：`frontend/src/views/` 下的 `DashboardView.vue`、`HabitsView.vue`、`PlansView.vue`、`TasksView.vue`、`TaskV2ListView.vue`、`TaskDetailView.vue`、`GoalsView.vue`、`GoalDetailView.vue`、`LongTermPlansView.vue`、`PlanDetailView.vue`、`HistoryView.vue`、`SettingsView.vue`、`RecycleBinView.vue`。
- 复用组件：`frontend/src/components/` 下的 `dashboard/WelcomeBanner.vue`、`dashboard/DailyBriefCard.vue`、`habits/HabitFormCard.vue`、`history/MonthCalendar.vue`、`plans/PlanFormCard.vue`、`tasks/TaskWorkspace.vue`、`tasks/TaskFormCard.vue`、`tasks/TaskActionPanel.vue`、`tasks/TaskTemplatePanel.vue`、`planning/PlanningCatalog.vue`、`planning/PlanningDetail.vue`、`planning/PlanningProgress.vue`、`planning/PlanningRelationPanel.vue`。数据读取兼容涉及 `frontend/src/types/index.ts`、`frontend/src/utils/historyV14Api.ts`。
- 测试：`frontend/tests/e2e/fixtures/interaction.ts`、`frontend/tests/e2e/fixtures/screens.ts`，`frontend/tests/e2e/functional/` 下的 `habits.spec.ts`、`habit-history-joint.spec.ts`、`tasks.spec.ts`、`workspace.spec.ts`、`write-recovery.spec.ts`，以及 `frontend/tests/e2e/responsive/workspace.spec.ts`、`frontend/tests/e2e/smoke/login.spec.ts`。`frontend/tests/e2e-v14/` 下的 `core-pages.spec.ts`、`core-workflow.spec.ts`、`daily-execution.spec.ts`、`history-recycle.spec.ts`。
- 规格与台账：`docs/context/PROJECT_STATUS.md`、`docs/features/desktop-ui/F_UI_02.md`、`docs/features/desktop-ui/TASKS.md`、`docs/features/desktop-ui/UI_IMPLEMENTATION_INDEX.md`、`docs/features/history/REQUIREMENTS.md`、`docs/features/settings/REQUIREMENTS.md`、`docs/features/tasks/DESIGN.md`、`docs/features/tasks/REQUIREMENTS.md`、`docs/features/tasks/TASKS.md`。

## 执行与验收

从 `frontend` 目录执行，常规和新版 runner 均验证 SQLite v17 隔离标识、外键与完整性。浏览器用一个 worker。表中按运行列计数，复验与首轮有重叠。

| 实际运行 | 收集 | 通过 | 失败 | 跳过 | 证据与覆盖 |
| --- | ---: | ---: | ---: | ---: | --- |
| `npm run type-check`、`npm run build` | — | — | — | — | 两步退出 0。[类型检查](../../../frontend/.e2e/f-ui-02/type-check-verified.log) · [生产构建](../../../frontend/.e2e/f-ui-02/build-verified.log) |
| `npm test` | 62 | 62 | 0 | 0 | 前端逻辑与契约。[日志](../../../frontend/.e2e/f-ui-02/unit-verified.log) |
| 常规影响范围首轮 | 74 | 70 | 4 | 0 | 三档桌面、窄屏工作区、任务、习惯、日程、历史、设置与写入恢复。[HTML](../../../frontend/playwright-report/run-6P8Tqw/index.html) |
| 常规第一次定向复验 | 6 | 4 | 2 | 0 | 1280 历史、习惯异常与历史补记、登录回跳。习惯关闭及重试定位继续修正。[HTML](../../../frontend/playwright-report/run-CeQITq/index.html) |
| 常规定向最终复验 | 6 | 6 | 0 | 0 | 首轮四项及两项真实登录回归通过。[HTML](../../../frontend/playwright-report/run-nQ95sv/index.html) |
| 常规习惯与历史联合 | 4 | 3 | 1 | 0 | 预约、补记审计、冻结 v1、账号隔离、SQL 边界通过。唯一失败为已延期 B1D-001。[HTML](../../../frontend/playwright-report/run-Y2PrWt/index.html) |
| 常规每日简报 | 15 | 15 | 0 | 0 | 三档布局、正式内容、备用内容、重试、超时、续期、跨日和实际请求。[HTML](../../../frontend/playwright-report/run-g0PbaT/index.html) |
| 新版 `core-pages`，可写 | 3 | 3 | 0 | 0 | 任务身份、版本冲突、各状态动作、窄屏和创建门禁。前两轮各有 1 项旧元素定位失败。[HTML](../../../frontend/playwright-report/run-v14-cj2zsb/index.html) |
| 新版 `core-pages`，只读 | 1 | 1 | 0 | 0 | 详情直达和兼容计划写入，禁止新版写入。[HTML](../../../frontend/playwright-report/run-v14-WeWJ1B/index.html) |
| 新版 `daily-execution`，可写 | 4 | 4 | 0 | 0 | 原安排写入及冲突、联动打卡、周期生成、上海跨日。[HTML](../../../frontend/playwright-report/run-v14-eyi0ec/index.html) |
| 新版 `daily-execution`，只读 | 1 | 1 | 0 | 0 | 读取安排和周期实例，拒绝新版写操作。复验覆盖关闭周期弹窗后进入任务详情。[HTML](../../../frontend/playwright-report/run-v14-FIVDBd/index.html) |
| 新版 `core-workflow`，可写 | 5 | 5 | 0 | 0 | 跨模块实体一致、删除恢复后焦点、冻结快照、周期实例、重放和跨标签页恢复。首轮 3/5，中间复验各 4/5，修正弹窗流程、按钮定位和回收站焦点文案后通过。[HTML](../../../frontend/playwright-report/run-v14-BYwXAi/index.html) |
| 新版 `history-recycle`，可写 | 7 | 7 | 0 | 0 | 新增含习惯快照真实保存和读取，以及既有恢复、收据、最终回收、冻结投影。[HTML](../../../frontend/playwright-report/run-v14-oxyPvl/index.html) |

```powershell
node tests/e2e/fixtures/run.mjs functional/desktop-ui-round1.spec.ts functional/habits.spec.ts functional/plans.spec.ts functional/tasks.spec.ts functional/history.spec.ts functional/settings.spec.ts functional/workspace.spec.ts functional/write-recovery.spec.ts responsive/workspace.spec.ts
node tests/e2e/fixtures/run.mjs functional/desktop-ui-round1.spec.ts functional/habits.spec.ts functional/workspace.spec.ts smoke/login.spec.ts --grep '桌面 UI 首轮修正 1280|周目标分段|习惯定义响应异常|打卡审计响应异常|真实登录后调整设备时间|访客可访问登录页，键盘登录'
node tests/e2e/fixtures/run.mjs functional/habit-history-joint.spec.ts
node tests/e2e/fixtures/run.mjs functional/daily-brief.spec.ts

$env:VITE_LIFEOS_F3_MODE = 'core'
node tests/e2e/fixtures/v14_run.mjs core-pages.spec.ts
$env:LIFEOS_F3_EXECUTION_FIXTURES = '1'
node tests/e2e/fixtures/v14_run.mjs daily-execution.spec.ts
Remove-Item Env:LIFEOS_F3_EXECUTION_FIXTURES
$env:LIFEOS_F3_WORKFLOW_FIXTURES = '1'
node tests/e2e/fixtures/v14_run.mjs core-workflow.spec.ts
Remove-Item Env:LIFEOS_F3_WORKFLOW_FIXTURES
$env:LIFEOS_F3_HISTORY_FIXTURES = '1'
node tests/e2e/fixtures/v14_run.mjs history-recycle.spec.ts
Remove-Item Env:LIFEOS_F3_HISTORY_FIXTURES

$env:VITE_LIFEOS_F3_MODE = 'read'
node tests/e2e/fixtures/v14_run.mjs core-pages.spec.ts
$env:LIFEOS_F3_EXECUTION_FIXTURES = '1'
node tests/e2e/fixtures/v14_run.mjs daily-execution.spec.ts
Remove-Item Env:LIFEOS_F3_EXECUTION_FIXTURES
Remove-Item Env:VITE_LIFEOS_F3_MODE
```

- 常规首轮恢复小视口首屏、习惯兼容进度条和历史审计关闭后再操作。业务断言继续验证内容、失败反馈、重试及数据结果。旧版 B1D-001 使用非上海时区浏览器，服务端已进入周一，默认工作日仍为周日。本轮继续保留失败断言和证据。新版对应跨日回归通过。[延期记录](DEV_RECOVERY_02.md#已复现业务问题)
- 实际 Chromium 验收按 `node .e2e/f-ui-02/review.mjs layout|daily|planning|records` 分四次执行。布局验证两个部署模式的子项顺序、刷新和高亮。其余阶段核对三档页面和文档溢出，并用真实合成数据操作。手工浏览器证据与自动化计数独立。
- 仍待人工逐页审核，任务完整反向关联、搜索及更多筛选维度、受门禁限制的创建和数据包功能后续单独授权。按影响选测，未执行后端全量、DEV-RECOVERY-02 完整矩阵及正式视觉快照更新。

## 本机验收

- [新版人工验收](http://127.0.0.1:15732/dashboard) 与 [兼容任务验收](http://127.0.0.1:15733/tasks) 使用不同的本机隔离库。两者账户信息保存在 Git 忽略目录的 `frontend/.e2e/f-ui-02/review-access.txt`。同时打开两个模式时，分别使用普通与无痕窗口隔离刷新 Cookie。
- 实例从仓库根目录通过 `backend/scripts/dev_isolated.py` 启动。新版配置 `f-ui-02-review`，前／后端端口 15732／18732，进程内现有模式开关为 `core` 与快照 `v3`。兼容配置 `f-ui-02-compat`，端口 15733／18733，沿用默认模式及快照。两个入口与代理健康页均返回 200。前端自动化使用各轮独占 SQLite v17。[隔离开发启动说明](../../../README.md#隔离开发环境)

实例停止后，可在两个不同的 PowerShell 窗口分别从仓库根目录恢复。当前验收数据随对应 profile 保留。

```powershell
# 新版验收
$env:VITE_LIFEOS_F3_MODE = 'core'
$env:VITE_LIFEOS_SNAPSHOT_API = 'v3'
.\backend\.venv\Scripts\python.exe -B backend/scripts/dev_isolated.py --profile f-ui-02-review --frontend-port 15732 --backend-port 18732

# 另开 PowerShell 运行默认兼容验收实例
.\backend\.venv\Scripts\python.exe -B backend/scripts/dev_isolated.py --profile f-ui-02-compat --frontend-port 15733 --backend-port 18733
```
