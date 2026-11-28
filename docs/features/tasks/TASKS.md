# Tasks 开发任务台账

## F-INT-02B 新版任务创建

- 2026-11-28 用户明确批准普通任务创建、已有习惯关联、经确认的即时完成及必要前后端契约变更。实施限定任务工作区与现有 V2 Task 创建接口。任务、关系、完成事件、打卡来源及收据纳入同一事务，入口按后端能力检查开放。沿用原版任务协议及其他创建门禁。
- 已通过隔离专项，待人工验收。后端 36/36，Node 65/65，浏览器覆盖 25 个不同用例，另有最终 UI 定向复验 4/4。类型检查及构建通过。固定验收环境已更新，业务数据前后只读核对一致。
- Node 首轮失败专项、变更范围、测试及验收入口见 [F-INT-02B 实施记录](../desktop-ui/F_INT_02B.md)。

## F-UI-02 最新 Page 1 任务工作区

- 2026-11-27 用户批准八页高还原实施。任务归入「目标 → 任务」，保留独立路由与详情深链接。兼容版使用有／无截止日期分组及名称单字段创建。新版接入六状态筛选、详情编辑和关联核对，创建、搜索及更多筛选维度的接入边界见规格。[需求](REQUIREMENTS.md) · [设计](DESIGN.md#tasks-d006-桌面任务工作区)
- 浏览器截图、键盘操作、历史和返回状态、真实任务编辑与删除、发布门禁及人工验收入口见 [F-UI-02 执行报告](../desktop-ui/F_UI_02.md)。

## F-UI-01 冻结方案 B 的任务主页面

- 2026-11-25 已获实施授权并完成隔离验证，待人工审核。`TASKS-R008` 和 `TASKS-D006` 按 UI-FINAL-02 更新，任务成为一级入口。保留真实任务状态、编辑和原发布范围。既有数据、来源关系、写入和恢复契约仍按原规格。
- 任务截图、键盘与操作步数、两套回归结果、尚待接入的功能及本机验收入口见 [F-UI-01 执行报告](../desktop-ui/F_UI_01.md)。下节为上一版视觉工作的历史证据。

## TASKS-T008 Figma 桌面任务工作区

- 2026-11-24 获准将 Figma `38:3` 接入现有 Vue 任务页，并复用既有目标、长期计划和任务契约。[需求](REQUIREMENTS.md) · [设计](DESIGN.md#tasks-d006-桌面任务工作区)
- 已实现，待人工视觉审核。Figma MCP 当时无已连接文件，采用已导出的 1440 × 900 PNG。既有 F3 发布门禁保留，真实数据库未访问。
- TypeScript 检查、Vite 构建通过，Node 测试 62/62。两套原 Playwright runner 分别在 v9、v15 夹具版本校验处停止，未运行用例。用现有 Playwright 和本机 Chrome 在独立 v17 SQLite 验证三档桌面布局、键盘筛选、完成、完整表单与快速创建、编辑、删除、刷新，以及 F3 标签、历史导航和任务详情。
- 屏幕截图位于前端被 Git 忽略的 `.e2e/figma-workspace-kY7amd`，不作为自动视觉基准。
- 复验时 Figma MCP 能列出原稿，但设计上下文和截图请求均超时，继续使用同一 Frame 的导出 PNG。校准统计卡列宽和任务清单间距，筛选胶囊展示真实计数。TypeScript 检查、Vite 构建、Node 62/62 通过。独立 v17 Chrome 复验通过三档桌面、计数联动、legacy 核心写操作及 F3 导航。现有两套 Playwright runner 仍在旧版 SQLite 夹具启动处中止，截图更新至 `.e2e/figma-workspace-qF32Os`，待人工视觉审核。

当前后端第六批已验证，等待用户验收。以下编号整理各批交付及证据。

## B-FIX-01 后端正确性与事务稳定性

- 本批依据用户批准的 P1-01、P1-02 修复范围执行。目标涉及 Phase、Plan、Goal 的完成资格传播，以及正常业务请求的活动时间写入。
- 上层根据下级当前完成依据判断资格，独立保留用户明确确认的结果。进度、提议和完成确认仍分开计算。请求 Session 在响应发送前退出，随后由既有中间件记录活动。真实外部写锁继续按原契约记录失败日志，后续请求可恢复写入。
- 修复前五项永久回归均失败，修复后专项 5/5、受影响模块 96/96，隔离全量 281/281（既有 276 项和新增 5 项），失败和跳过均为 0。测试使用临时 SQLite，沿用 v14、现有 API 与 D1 版本格式。真实开发库指纹一致，待人工验收。[资格回归](../../../backend/tests/test_v2_integration.py) · [会话回归](../../../backend/tests/test_auth_sessions.py)

## TASKS-T007 V1.0 后端第六批 API 联合验收

- 用户确认第五批通过，授权以 SQLite v14 集成现有实体和 API。
- Goal／Milestone、长期 Plan／Phase 和 Task v2 增加读写及生命周期入口，补齐关联查询和每日待办视图。旧 Task 在存在可联动 Habit 时要求通过新版入口显式选择。
- 隔离全量 276/276，新增 9/9，失败和跳过均为 0。无新迁移，真实库和前端未操作。流程及剩余发布条件见[联合验收记录](../../audits/LIFEOS_V1_BACKEND_INTEGRATION.md)。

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
- **实际结果与遗留**　2026-11-11 C1 验证双账号与失败恢复。2026-11-12 全量 Node 15/15、隔离 Chromium 71/71 见[项目状态的历史业务验证](../../context/PROJECT_STATUS.md#验证与已知缺口)。C1 当时的新增无幂等键，现由 [REL-004](../create-idempotency/TASKS.md) 处理；跨设备恢复不在范围内。

写入结果不明时的新增核对流程、Dashboard 快捷操作和本轮验证见 [WRITE-T001](../write-recovery/TASKS.md)。测试运行方式、隔离数据库和报告保留策略见 [E2E 手册](../../../frontend/docs/E2E_TESTING.md)。报告是本地测试产物，缺失时依赖原记录或重新验证。

## 2026-11-15 侧栏保存说明

侧栏文案按现有行为明确任务保存在当前账号，重新登录可查看。总览选中其他日期时，任务空态改用「当日」。本次只调整展示，Tasks 验收记录沿用原结论。[桌面专项和截图](../desktop-ui/TASKS.md)

## 2026-11-15 同账号缓存验证

FIX-001 完成提交后通知本地其他标签页重新读取任务。焦点校验兼顾未发通知的写入，并限制请求频率。此批的浏览器验证证据见[问题台账](../../audits/FRONTEND_RELIABILITY.md)，原有验收结论沿用。

## TASKS-T005 V1.0 后端第二批兼容修复

- 状态为已验收。2026-11-19 用户授权旧 Task API 和 D1 的最小适配，并确认后端第二批通过。该批迁移版本为 v11，真实库迁移另行授权。
- 旧 Task 请求映射到 `life/outcome`，完成、重开与软删除复用同一审计事务。旧客户端遇到无法完整表达的扩展状态返回 409。旧 done 基线保留未知完成时刻。
- D1 v1 按保存时的正文读取。`/api/v2/history/snapshots` 保存 v2，并在可完整表示时一并冻结旧投影。对缺少完整历史安排证据的过往日，计划完成率保留未知。两版共用账号与日期唯一键。
- 在 `backend` 运行 `python tests/run_isolated.py`。后端 237/237，含 v10 专项 12/12 和 v11 专项 9/9，无失败或跳过。上一轮 21 个未通过用例对应 24 条失败或错误，根因是旧创建入口写入已改为只读投影的 `status`。幂等测试现同时验证原响应重放、任务软删留档和重放不恢复。
- 验证入口为 [Task API](../../../backend/tests/test_task_api.py)、[创建幂等](../../../backend/tests/test_create_idempotency_api.py)、[D1 v1/v2](../../../backend/tests/test_history_snapshot_api.py) 和 [v11 迁移专项](../../../backend/tests/test_task_entities_v11.py)。[冻结兼容设计](../../architecture/LifeOS_V1.0_DATA_MODEL_API_COMPATIBILITY_DESIGN.md#7-api-版本及前端兼容)

## TASKS-T006 V1.0 后端第四批周期任务

- 状态为已验收。用户在第五批授权中确认第四批通过。第四批交付周期模板、执行及兼容联动。
- v13 追加模板、不可变规则版本和周期执行表。Occurrence 使用 Task 主键，同模板名义槽唯一。暂停和恢复通过上海日生效边界审计，批量同步保护已有执行历史及实例覆盖。已验证后台当日生成、显式生成与跨请求幂等。
- 在 `backend` 运行 `python tests/run_isolated.py`。最终后端隔离全量 260/260，原 247 项与新增专项 13 项全部通过，失败和跳过均为零。覆盖跨上海午夜、月末与闰日、并发生成、软删恢复、模板编辑保护及 Task/Habit/Plan/Arrangement/D1 兼容。
- 空库及 v5、v9、v10、v11、v12 升级和故障回滚均通过。含 49 条旧每日 Plan、2 个旧 Task、9 个 Habit、66 条打卡和旧每日 Plan 关联的 v12 隔离样本逐表核对，原结构与数据相同。外键与完整性检查通过。真实开发库未访问。
- [v13 专项](../../../backend/tests/test_recurrence_v13.py) · [周期任务 API 契约](../../BACKEND_API_CONTRACT.md#v10-周期任务)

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
