# F-UI-01 全局导航、公共布局与任务主页面

## 授权与范围

- 2026-11-25，用户验收 DEV-RECOVERY-02，接受 B1D-001 延期并要求保留失败断言及视觉候选。用户批准 F-UI-01 实施。方案 B、UI-FINAL-02 以及原 API 发布范围继续生效。
- 用真实任务主页面验收全局导航、公共布局、颜色、组件和已有操作。保留目标与计划原业务页面。具备独立的 v17 人工验收环境后停在审核点。
- 分支 `feature/auth`，HEAD `e9c3764`。保留已有工作区改动和空暂存区。

## 设计输入

本地 Figma MCP 对正式文件的上下文和截图请求均返回未连接。实施和比对采用 UI-FINAL-02 审阅包中的 Page 1 正式节点树及 `8:403`、`49:689`、`51:314` 原尺寸截图，结合 UI-FINAL-01 中延用的 `43:379`、`51:628`、`51:661`。沿用清单画面中的单列、方案 B 和正式响应式约定。[正式实施索引](UI_IMPLEMENTATION_INDEX.md)

## 实施与复用

- 共用 `AppLayout`、`AppSidebar`、`AppHeader`。全局 token 同时作用于现有 Ant Design Vue 主题。侧栏 1280px 档为 208px、1440px 和 1920px 档为 228px，折叠态 72px。一级导航依序为总览、习惯、每日计划、任务、目标与计划、历史记录、设置。`/tasks` 与其详情只高亮「任务」。`/goals`、`/long-term-plans` 及其详情高亮「目标与计划」与相应二级入口。兼容部署的「目标与计划」显示为未开放。沿用原路径和登录回跳守卫。
- 共用 `TaskWorkspace`、`SectionCard`、`DataLoadNotice`、`EmptyState`、`BaseModal`、`EditorFormCard`、`WriteRecoveryNotice`、`TaskFormCard`、`TaskV2Editor` 和既有操作 Store。新增 `TaskFilterMenu` 复用 Ant Design Vue Popover。既有列表、状态、创建恢复、写入版本冲突和 API 归属沿用原实现。
- 新版任务名以真实 ID 打开详情，使用 URL 保持筛选和页码。完成选项、详情动作和回收交互保留原流程。简洁创建仅在既有可用路径开放。待接入的搜索、日期、优先级、所属计划筛选、计划内创建及 Task 到 Plan 全量反查留在后续批次。

## 真实操作与步骤

| 操作 | 实测步骤与边界 |
| --- | --- |
| 兼容任务创建 | 点「新建任务」、输入名称、点「创建任务」，3 步。名称自动聚焦，高级字段按需展开。真实 POST 返回 201，三档均验证 40 字符名称、默认无截止日及列表即时更新 |
| 状态筛选 | 点常用状态 1 步，打开「筛选」并选状态 2 步。兼容模式按当前列表筛选并显示真实计数，新版高级筛选使用 API 六种状态 |
| 兼容任务完成 | 点行内完成控件 1 步。完成／取消完成后读取真实状态。原有删除确认保留 |
| 快捷编辑 | 从行的悬停或键盘焦点打开「编辑」、改值、保存，3 步。沿用现有字段校验，确认新版 PATCH 带当前 revision，保存及关闭后返回列表 |
| 新版任务详情 | 点任务名 1 步，详情使用真实身份。显式返回恢复筛选、分页及该条目焦点。浏览器前进、后退、刷新可访问原 URL |
| 目标与长期计划 | 点「目标与计划」进入目标，再点「长期计划」切换。详情深链接与列表使用相同一级归属。原相关的管理和关系流程继续经过现有页面 |
| 写入异常 | 失败显示原草稿或重试入口。结果未知时从当前弹窗或页面查回原请求，保留账号归属、幂等键、版本检查和原有危险操作确认 |

## 视觉对照

截图是 Chromium 连接隔离 v17 实例的实际页面。本地证据目录为 `frontend/.e2e/f-ui-01/`，不纳入 Git，也不替换正式视觉基准。

| 视口 | 实测侧栏 / 清单宽度 / 行高 | 页面截图 |
| --- | --- | --- |
| 1280 × 800 | 208 / 997 / 66 px。末行可纵向滚动到达，侧栏固定 | [实际截图](../../../frontend/.e2e/f-ui-01/tasks-1280x800.png) |
| 1440 × 900 | 228 / 1115 / 66 px。清单左上角约 (252,169)，冻结稿约 (251,168) | [实际截图](../../../frontend/.e2e/f-ui-01/tasks-1440x900.png) |
| 1920 × 1080 | 228 / 1360 / 66 px。清单在内容区域居中 | [实际截图](../../../frontend/.e2e/f-ui-01/tasks-1920x1080.png) |

三档均验证工作区与长标题行的横向溢出，另验证 375px 的任务表单、弹窗与键盘导航。[冻结任务图](../../../frontend/.e2e/f-ui-01/figma-tasks.png) · [简洁创建](../../../frontend/.e2e/f-ui-01/tasks-create-1440.png) · [快捷编辑](../../../frontend/.e2e/f-ui-01/tasks-row-edit-1440.png) · [新版编辑](../../../frontend/.e2e/f-ui-01/tasks-core-edit-1440.png) · [新版筛选](../../../frontend/.e2e/f-ui-01/tasks-core-filter-1440.png) · [目标与计划高亮](../../../frontend/.e2e/f-ui-01/planning-navigation-1440.png)

- 清单主体、内边距、行高、选中与完成样式按冻结图校准。页面以运行数据、现行排序、截止日期和任务字段渲染，使用项目现有线性图标、系统字体和真实账号信息。兼容版本保留「待开始」和无截止日说明。尚未读取任务总数的新版分页接口，其快捷筛选省略计数。
- 创建弹窗沿用 480px 宽的公共弹层，保留键盘焦点环及「高级设置」。新版编辑弹窗按 520px 宽度与双列顺序布局，日期仍使用浏览器原生控件。兼容编辑采用 560px 宽度，保留实际可保存的字段与控件。筛选弹层采用各模式实际可执行的状态与简明的不可用文案。
- 清单页底部保留可折叠的工作日期，供既有选日流程使用。任务详情复用独立路由，冻结的详情抽屉和完整来源位置恢复进入后续 UI 批次。目标及长期计划只验证公共布局、导航和旧业务兼容。

## 自动化验证

所有命令从 `frontend/` 执行，浏览器回归使用单 worker、独占 SQLite v17 和正式 FastAPI。表格保留首轮和复验两个口径，收集数量按各自报告记录。

| 命令或范围 | 收集 | 通过 | 失败 | 跳过 | 退出及证据 |
| --- | ---: | ---: | ---: | ---: | --- |
| `npm run test` | 62 | 62 | 0 | 0 | 0，[Node 日志](../../../frontend/.e2e/f-ui-01/npm-test.log) |
| `npm run type-check`、`npm run build` | — | — | — | — | 均为 0，[类型](../../../frontend/.e2e/f-ui-01/npm-type-check.log) · [构建](../../../frontend/.e2e/f-ui-01/npm-build.log) |
| 常规 Playwright 首轮 | 69 | 63 | 6 | 0 | 1，[HTML](../../../frontend/playwright-report/run-7FHcEE/index.html) · [JSON](../../../frontend/test-results/run-7FHcEE/report.json) |
| 常规 Playwright 定向复验 | 22 | 22 | 0 | 0 | 0，[HTML](../../../frontend/playwright-report/run-ea2NBT/index.html) · [JSON](../../../frontend/test-results/run-ea2NBT/report.json) |
| 新版 core pages，首轮 → 复验 | 3 → 3 | 2 → 3 | 1 → 0 | 0 → 0 | 1 → 0，[首轮](../../../frontend/playwright-report/run-v14-tBEzw9/index.html) · [复验](../../../frontend/playwright-report/run-v14-tC6xoN/index.html) |
| 新版 read pages，首轮 → 复验 | 1 → 1 | 1 → 1 | 0 → 0 | 0 → 0 | 0 → 0，[首轮](../../../frontend/playwright-report/run-v14-sOptwD/index.html) · [复验](../../../frontend/playwright-report/run-v14-iNGNys/index.html) |
| 新版 core workflow，首轮 → 复验 | 5 → 5 | 4 → 5 | 1 → 0 | 0 → 0 | 1 → 0，[首轮](../../../frontend/playwright-report/run-v14-qD7cHz/index.html) · [复验](../../../frontend/playwright-report/run-v14-Zw1pYi/index.html) |
| 编辑与筛选视觉校准后重跑 core pages | 3 | 3 | 0 | 0 | 0，[HTML](../../../frontend/playwright-report/run-v14-Hjynb6/index.html) · [JSON](../../../frontend/test-results/run-v14-Hjynb6/report.json) |
| `node .e2e/f-ui-01/review.mjs` | — | — | — | — | 0，独立实际浏览器测量、写入和截图，[实测日志](../../../frontend/.e2e/f-ui-01/review-validation-final.log) |

常规收集和复验命令如下。

```powershell
node tests/e2e/fixtures/run.mjs functional/tasks.spec.ts functional/workspace.spec.ts functional/desktop-ui-round1.spec.ts functional/create-idempotency.spec.ts functional/reliability-round1.spec.ts functional/write-recovery.spec.ts responsive/workspace.spec.ts
node tests/e2e/fixtures/run.mjs functional/tasks.spec.ts functional/workspace.spec.ts functional/create-idempotency.spec.ts functional/write-recovery.spec.ts responsive/workspace.spec.ts smoke/login.spec.ts --grep 'tasks |Tasks|切号不继承|写入恢复 1280px|dashboard 正常渲染|受保护页面|回到原页面|忽略外站跳转'
```

新版各组在独立 PowerShell 进程使用 `node tests/e2e/fixtures/v14_run.mjs core-pages.spec.ts`，分别设置 `VITE_LIFEOS_F3_MODE=core` 和 `read`。跨模块组使用 `node tests/e2e/fixtures/v14_run.mjs core-workflow.spec.ts`，设置 `VITE_LIFEOS_F3_MODE=core` 和 `LIFEOS_F3_WORKFLOW_FIXTURES=1`。[运行器说明](../../../frontend/docs/E2E_TESTING.md#当前-schema-的兼容与-f3-验收)

首轮常规失败涉及自动化表单名称、弹窗内外的迟到创建和恢复提示、已完成任务的无截止日展示，以及侧栏新折叠尺寸。保留原收据、写入、账号隔离及数据状态断言，更新与交互和可访问名称变化对应的定位，专测补回原行为。新版一项更新空态名称，另一项等待旧页面路由切换完成再发起硬导航。登录、刷新、深链接、回退、跨模块 Task 身份和只读门禁均有复验覆盖。按影响范围选测，沿用 DEV-RECOVERY-02 未受影响的验证结论，本轮未运行 334 项后端全量、DEV-RECOVERY-02 全矩阵或正式视觉快照更新。B1D-001 的已批准延期和失败证据按原样保留。[历史恢复报告](DEV_RECOVERY_02.md)

## 人工验收与恢复启动

- [任务创建与编辑](http://127.0.0.1:15730/tasks) 对应 `.lifeos-dev/f-ui-01-tasks/`，端口 15730 / 18730，使用兼容 API。
- [新版任务详情与编辑](http://127.0.0.1:15731/tasks) 和[目标与计划](http://127.0.0.1:15731/goals) 对应 `.lifeos-dev/f-ui-01-planning/`，端口 15731 / 18731。仅在本机验收进程选用现有新版模式。
- 两个实例已启动并保留。合成验收账号可在本机忽略目录 `frontend/.e2e/f-ui-01/review-access.txt` 读取。两个人工库分别持久化，具备 v17 开发标记 `0x4C4F4445`，均已通过外键、完整性和前端代理健康核验。自动化测试使用独立 `0x4C4F4532` 库。
- 同时验收时，请在普通窗口与无痕窗口分别登录，避免同一主机名下不同端口共享刷新 Cookie。
- 从仓库根目录按 [隔离开发环境](../../../README.md#隔离开发环境) 启动。在新的 PowerShell 窗口复用对应 profile 和端口即可保留验收数据。

```powershell
# 任务创建和编辑
.\backend\.venv\Scripts\python.exe -B backend/scripts/dev_isolated.py --profile f-ui-01-tasks --frontend-port 15730 --backend-port 18730

# 目标、长期计划和新版任务，在另一窗口启动
$env:VITE_LIFEOS_F3_MODE = 'core'
$env:VITE_LIFEOS_SNAPSHOT_API = 'v3'
.\backend\.venv\Scripts\python.exe -B backend/scripts/dev_isolated.py --profile f-ui-01-planning --frontend-port 15731 --backend-port 18731
```

## 变更文件

- 路由与公共外壳（`frontend/src/`）`router/index.ts`、`layouts/AppLayout.vue`、`components/layout/AppSidebar.vue`、`components/layout/AppHeader.vue`、`components/tasks/TaskWorkspaceNav.vue`、`assets/styles/variables.css`、`stores/app.ts`。
- 任务与公共表单（`frontend/src/`）`views/TasksView.vue`、`views/TaskV2ListView.vue`、`views/TaskDetailView.vue`、`components/tasks/TaskWorkspace.vue`、`components/tasks/TaskFormCard.vue`、`components/tasks/TaskList.vue`、`components/tasks/TaskV2Editor.vue`、新增 `components/tasks/TaskFilterMenu.vue` 和 `components/tasks/TaskWriteNotices.vue`、`components/common/BaseModal.vue`、`components/common/EditorFormCard.vue`。
- 测试（`frontend/tests/`）`e2e/functional/create-idempotency.spec.ts`、`e2e/functional/desktop-ui-round1.spec.ts`、`e2e/functional/reliability-round1.spec.ts`、`e2e/functional/tasks.spec.ts`、`e2e/functional/workspace.spec.ts`、`e2e/functional/write-recovery.spec.ts`、`e2e/responsive/workspace.spec.ts`、`e2e-v14/core-pages.spec.ts`、`e2e-v14/core-workflow.spec.ts`。
- 规格及台账（`docs/`）`context/PROJECT_STATUS.md`、`features/desktop-ui/TASKS.md`、`features/desktop-ui/DEV_RECOVERY_02.md`、本报告、`features/tasks/REQUIREMENTS.md`、`features/tasks/DESIGN.md`、`features/tasks/TASKS.md`。

## 后续验收与接入

| 后续阶段 | 待接入和验收 |
| --- | --- |
| F-UI-02 | 其余主页面按冻结稿分批适配。继续复用公共外壳、视觉 token 和导航 |
| F-UI-03 | 任务详情抽屉、完整来源位置恢复、关系直达、搜索与更多筛选条件。新版创建、计划内创建单独核对契约和发布条件 |
| F-UI-04 | 联合验收、视觉基准审批及真实环境接入前置条件 |

本轮停在人工审核节点。真实开发库未访问。后端业务契约、迁移、Figma 和发布门禁沿用当前状态。下一开发批次等待独立授权。
