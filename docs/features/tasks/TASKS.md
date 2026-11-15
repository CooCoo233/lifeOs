# Tasks 开发任务台账

当前功能已实现，暂无已批准的 Tasks 业务任务。以下编号整理既有交付及其证据。C1 人工验收和后续自动化记录各自保留原时间和范围；新一轮验证单独记录。

状态使用 `待确认`、`可实施`、`进行中`、`已实现`、`已验证`、`已验收`、`阻塞`。当前运行中断或验证结果变化时更新条目及证据，历史结果注明时间。

## 审批证据记录

按[上下文维护流程](../../context/CONTEXT_MAINTENANCE.md#规格驱动开发)，走两道确认的任务须在台账中记录以下字段。同批任务可以引用同一份记录。依据应能在新对话中复核：记录用户确认的原意及来源，若有项目内的确认记录则链接。尚未获批的范围保持 `待确认`；范围或关键设计变化时，重新确认受影响部分。

### 第一阶段：需求与设计确认

- 确认日期：待确认
- 确认范围：待确认
- 已批准的技术方案：待确认
- 用户确认依据：待确认

### 第二阶段：任务与实施确认

- 确认日期：待确认
- 已批准的任务编号：待确认
- 实施范围：待确认
- 用户确认依据：待确认

历史 TASKS-T001 至 TASKS-T004 的两道审批详细信息均为「历史记录未留存」。历史验收和自动化证据按原范围保留，不用来推定审批日期或授权新工作。

## TASKS-T001 账户持久化与 API

- **状态与范围**　已验收（历史 C1 里程碑中的任务持久化；当前版本未重新人工验收）。
- **需求与设计**　[TASKS-R001、R003、R006](REQUIREMENTS.md) · [TASKS-D001](DESIGN.md#tasks-d001-表单与持久化接口)。
- **依赖与文件**　依赖 Auth 用户归属和 [SQLite v2 迁移](../../../backend/app/db/migrations.py)。涉及 [Task ORM](../../../backend/app/models/task.py)、[Schema](../../../backend/app/schemas/task.py)、[路由](../../../backend/app/routers/tasks.py)和[请求层](../../../frontend/src/utils/apiClient.ts)。
- **验收**　四种请求的状态码和字段符合契约，重启或重登可读回任务，跨用户访问隔离，省略字段保留而显式空值清除。
- **验证命令**　按下方[隔离后端测试入口](#隔离后端测试入口)执行 T001。用例见 [test_task_api.py](../../../backend/tests/test_task_api.py) 的 `test_create_read_edit_and_delete`、`test_explicit_status_transitions_and_utc_audit_times`、`test_list_order_is_creation_time_then_id` 和 `test_tasks_survive_relogin_and_application_restart`。
- **实际结果与遗留**　2026-11-11 后端定向 17/17、全量 57/57，见[原执行记录](../../BACKEND_API_CONTRACT.md#tasks-后端执行记录2026-11-11)；C1 人工验收见[路线图](../../context/DEVELOPMENT_ROADMAP.md#c-将-tasks-从会话功能推进到账户持久化)。V3 建档时只读确认实际库为 v2；当前程序要求 v3，真实库升级仍须独立授权。本次复跑见[项目状态](../../context/PROJECT_STATUS.md#验证与已知缺口)。

### 隔离后端测试入口

[run_isolated.py](../../../backend/tests/run_isolated.py) 使用项目虚拟环境，从 `backend/` 运行。可指定一个或多个测试模块或完整用例名，无参数发现全部后端测试。运行器在系统临时目录建立独立根目录，覆盖 `DATABASE_URL` 并先安装路径检查和连接包装器，再加载测试。标准 SQLite 连接（含内存和 SQLAlchemy）打开前拒绝根目录外的目标及硬链接，交给用例前安装授权器，拒绝 `ATTACH`、`DETACH`、`VACUUM INTO` 和重定向数据库目录的 PRAGMA。用例关闭会话和引擎，退出时删除临时目录。遇到错误或失败停止，并报告通过、失败或错误、跳过与实际执行数量。

安全专项使用[人工临时库样本](../../../backend/tests/test_isolated_sqlite.py)。这套保护针对本测试进程中受管理的 CPython SQLite 连接，防止测试误接真实库；不是 OS 沙箱，不限制 Python 文件 API、其他驱动、独立子进程或主动移除授权器的代码。

从仓库根目录启动 PowerShell。T001、单测、安全专项和全量可按需分别执行：

```powershell
Push-Location ./backend
try {
    # T001：迁移和 Tasks API
    & ./.venv/Scripts/python.exe -B tests/run_isolated.py test_migrations test_task_api
    # 单个用例
    & ./.venv/Scripts/python.exe -B tests/run_isolated.py test_task_api.TaskApiTests.test_create_read_edit_and_delete
    # SQLite 隔离安全专项
    & ./.venv/Scripts/python.exe -B tests/run_isolated.py test_isolated_sqlite
    # 全量后端
    & ./.venv/Scripts/python.exe -B tests/run_isolated.py
} finally {
    Pop-Location
}
```

## TASKS-T002 页面与日期控件

- **状态与范围**　已验证（历史 C1/C1.1 自动化）。
- **需求与设计**　[TASKS-R001、R002、R003、R004](REQUIREMENTS.md) · [TASKS-D001](DESIGN.md#tasks-d001-表单与持久化接口)、[TASKS-D002](DESIGN.md#tasks-d002-列表状态与排序)、[TASKS-D003](DESIGN.md#tasks-d003-日期与逾期展示)。
- **依赖与文件**　依赖 TASKS-T001 的持久化契约。涉及 [TasksView](../../../frontend/src/views/TasksView.vue)、[TaskList](../../../frontend/src/components/tasks/TaskList.vue)、[TaskFormCard](../../../frontend/src/components/tasks/TaskFormCard.vue)、[排序与逾期工具](../../../frontend/src/utils/tasks.ts)。
- **验收**　三态、优先级、筛选、分组与逾期显示符合需求。编辑能改期和清空，删除有确认，375px 下可通过键盘操作表单与弹窗。
- **验证命令**　在 `frontend/` 执行 `npm run test:e2e -- functional/workspace.spec.ts` 定向复核。用例见 [workspace.spec.ts](../../../frontend/tests/e2e/functional/workspace.spec.ts) 中「Tasks 三态筛选、排序、逾期和刷新后的状态持久化」「Tasks 新增校验、编辑字段、取消和确认删除，验证浏览器与 FastAPI 请求」「Tasks 和 Settings 在 375px 的表单、弹窗和键盘焦点」。
- **实际结果与遗留**　2026-11-11 C1.1 的全量 Chromium 49/49，覆盖选日、清空及桌面键盘和 375px 触屏。见[阶段记录](../../context/HANDOFF_HISTORY.md)及[当时的报告](../../../frontend/playwright-report/run-9coO8c/index.html)。视觉基准、真机及其他浏览器待人工验收，未获本轮授权。

## TASKS-T003 跨页日期联动

- **状态与范围**　已验证（历史 C1 自动化）。
- **需求与设计**　[TASKS-R002、R003、R005](REQUIREMENTS.md) · [TASKS-D003](DESIGN.md#tasks-d003-日期与逾期展示)、[TASKS-D004](DESIGN.md#tasks-d004-跨页聚合与快捷写入)。
- **依赖与文件**　依赖 TASKS-T001 的日期契约。涉及 [Tasks Store](../../../frontend/src/stores/tasks.ts)、[每日聚合](../../../frontend/src/composables/useDailyRecord.ts)、[统计](../../../frontend/src/utils/stats.ts)、[总览快捷完成](../../../frontend/src/components/dashboard/TaskSummary.vue)、[History 页面](../../../frontend/src/views/HistoryView.vue)和[详情组件](../../../frontend/src/components/history/DayDetailPanel.vue)。
- **验收**　改期时原日期扣减、新日期增加；清空后未安排且不进入当日统计。完成或撤销影响总览及历史实时数据，已保存的快照保持原内容。
- **验证命令**　按下方顺序执行。隔离 [API 用例](../../../backend/tests/test_task_api.py)验证闰日和跨月改期、清空及拒绝无效日期；[Node 用例](../../../frontend/tests/workspace.test.mjs) `task edits, completion and deletion update daily records without changing a saved snapshot` 验证 Store 日期归属和快照；[浏览器用例](../../../frontend/tests/e2e/functional/workspace.spec.ts)「Tasks 改期同步更新 Dashboard 和 History 原日期与新日期的统计及详情」验证两页联动及原日和新日变化。需要覆盖该文件全部用例时，仍可在 `frontend/` 执行 `npm run test:e2e -- functional/workspace.spec.ts`。
- **实际结果与遗留**　2026-11-11 C1 的 Node 7/7、Chromium 49/49，见[归档](../../context/HANDOFF_HISTORY.md)与[当时的报告](../../../frontend/playwright-report/run-sAZuui/index.html)。本次复跑见[项目状态](../../context/PROJECT_STATUS.md#验证与已知缺口)。快照断言在 Node；保存和查看快照的浏览器流程仍需另行验证，冻结语义待定。

从仓库根目录启动 PowerShell，先跑后端专项，再跑 Node、类型检查、构建和 Chromium 专项。浏览器命令用 `npm.cmd`，以便 PowerShell 完整传递 `--grep`：

```powershell
Push-Location ./backend
try {
    & ./.venv/Scripts/python.exe -B tests/run_isolated.py `
        test_task_api.TaskApiTests.test_due_dates_move_between_calendar_days_and_can_be_cleared `
        test_task_api.TaskApiTests.test_invalid_writes_return_string_detail_and_keep_stored_tasks
    if ($LASTEXITCODE -ne 0) { throw 'T003 backend tests failed.' }
} finally {
    Pop-Location
}

Push-Location ./frontend
try {
    npm test
    if ($LASTEXITCODE -ne 0) { throw 'Node tests failed.' }
    npm run type-check
    if ($LASTEXITCODE -ne 0) { throw 'Type check failed.' }
    npm run build
    if ($LASTEXITCODE -ne 0) { throw 'Build failed.' }
    npm.cmd run test:e2e -- functional/workspace.spec.ts --grep 'Tasks .* Dashboard .* History'
    if ($LASTEXITCODE -ne 0) { throw 'T003 E2E failed.' }
} finally {
    Pop-Location
}
```

## TASKS-T004 隔离并发与失败恢复

- **状态与范围**　已验证（历史 C1 联调和后续隔离回归）。
- **需求与设计**　[TASKS-R006、R007](REQUIREMENTS.md) · [TASKS-D005](DESIGN.md#tasks-d005-会话隔离与失败处理)。
- **依赖与文件**　依赖 TASKS-T001 的服务端用户边界与 Auth 会话。涉及 [Tasks Store](../../../frontend/src/stores/tasks.ts)、[Auth Store](../../../frontend/src/stores/auth.ts)、[请求层](../../../frontend/src/utils/apiClient.ts)、[写入锁](../../../frontend/src/stores/sessionWriteLock.ts)和[页面反馈](../../../frontend/src/composables/useWriteFeedback.ts)。
- **验收**　换号后清空旧数据，迟到读写不污染新会话。请求失败有反馈并保留草稿和原数据，重试后恢复。加载失败不显示虚假完成率。
- **验证命令**　在 `frontend/` 执行 `npm test` 和 `npm run test:e2e -- functional/tasks.spec.ts`。用例见 [tasks.spec.ts](../../../frontend/tests/e2e/functional/tasks.spec.ts) 的「Tasks 加载失败不冒充空列表或零完成率，重试验证响应」「Tasks 增改删失败保留草稿、原任务与删除确认」「Tasks 双账号隔离，退出重登可恢复，旧账号迟到的读取不会回写」。Node 用例见 [workspace.test.mjs](../../../frontend/tests/workspace.test.mjs) 的 `a late successful task write cannot repopulate the next session or release its write lock`，后端用例见 [test_two_users_cannot_read_update_or_delete_each_others_tasks](../../../backend/tests/test_task_api.py)。
- **实际结果与遗留**　2026-11-11 C1 验证双账号与失败恢复。2026-11-12 全量 Node 15/15、隔离 Chromium 71/71 见[项目状态的历史业务验证](../../context/PROJECT_STATUS.md#验证与已知缺口)。新增结果不明时仍无幂等键，跨设备刷新策略尚未确认。

测试运行方式、隔离数据库和报告保留策略见 [E2E 手册](../../../frontend/docs/E2E_TESTING.md)。报告是本地测试产物，缺失时依赖原记录或重新验证。

## 恢复中断任务

活动任务须在其条目保存以下接续字段。需两道确认时，已批准范围引用[审批证据](#审批证据记录)。当前无活动任务；下列示例仅用于 V3 模拟，不分配真实任务编号、不构成开发授权。

| 字段 | 模拟记录 |
| --- | --- |
| 对应需求与设计 | TASKS-R003、TASKS-D003，列表样式入口见 TASKS-D002 |
| 状态与批准范围 | 模拟进行中。假定只批准列表日期样式和相应用例验证 |
| 已完成工作 | 假定已完成列表日期样式调整，并定位窄屏用例 |
| 未完成工作 | 窄屏排版与键盘回归尚待复核 |
| 当前修改文件 | 模拟工作中为 `frontend/src/components/tasks/TaskList.vue`；本轮真实模拟没有修改该文件 |
| 最近验证结果 | 模拟只完成入口核对。未执行构建、键盘或浏览器验证 |
| 下一项允许执行的工作 | 模拟接手先核对 Git 与批准范围，再按 TASKS-T002 的入口检查窄屏与键盘；若需要改日期语义则暂停并重新确认 |
