# Tasks 技术设计

以下为当前实施设计。[需求规格](REQUIREMENTS.md)负责用户行为，[任务台账](TASKS.md)负责实施与证据。HTTP 字段、状态码及错误正文以 [Tasks API 契约](../../BACKEND_API_CONTRACT.md#tasks前后端已接入)和实际路由、Schema 为准。

## TASKS-D001 表单与持久化接口

**对应** TASKS-R001、TASKS-R003、TASKS-R006。实施与证据见 [TASKS-T001](TASKS.md#tasks-t001-账户持久化与-api)、[TASKS-T002](TASKS.md#tasks-t002-页面与日期控件)。

- [TasksView.vue](../../../frontend/src/views/TasksView.vue) 管理编辑、确认删除和反馈。[TaskFormCard.vue](../../../frontend/src/components/tasks/TaskFormCard.vue) 管理草稿、标题与日期校验和 DatePicker。表单提交通过 [Tasks Store](../../../frontend/src/stores/tasks.ts) 进入 `tasksApi`，校验通过的服务端响应才应用到 Store。
- [路径配置](../../../frontend/src/config/api.ts)和[统一请求层](../../../frontend/src/utils/apiClient.ts)发送同源请求，业务路由带 Bearer。GET 返回 200 和任务数组，POST 返回 201 和任务对象，PATCH 返回 200 和更新后的对象，DELETE 返回 204 无正文。请求不接受归属或审计字段。PATCH 省略字段保留现值，`due: null` 或 `note: null` 清除对应字段。
- [路由](../../../backend/app/routers/tasks.py)使用 [Schema](../../../backend/app/schemas/task.py) 和请求级数据库会话。创建时由服务端填充归属与 UTC 审计时间；更新和删除在 SQL 条件中同时限定资源和用户，提交后返回。列表按 `created_at`、`id` 排序，包含未安排任务。
- [ORM](../../../backend/app/models/task.py) 映射 `tasks`。字段为 UUID 字符串主键 `id`、`users.id` 外键 `user_id`、`title`、`priority`、`status`、可空 `due`（DATE）和 `note`（TEXT）、`created_at` 与 `updated_at`。组合索引为 `(user_id, due)`，状态与优先级各有枚举 CHECK。公开响应不含 `user_id`；审计时间按 UTC 输出。

## TASKS-D002 列表状态与排序

**对应** TASKS-R002、TASKS-R004。见 [TASKS-T002](TASKS.md#tasks-t002-页面与日期控件)。

[TasksView.vue](../../../frontend/src/views/TasksView.vue) 根据 Store 数据筛选、分组和排序。[TaskList.vue](../../../frontend/src/components/tasks/TaskList.vue) 展示行、优先级、状态、日期和操作按钮，向页面发送操作事件。[compareTasks](../../../frontend/src/utils/tasks.ts) 比较完成状态、截止日和优先级。完全相同的排序键沿用当前数组顺序，重新加载时源列表采用后端排序。修改视觉样式时先看列表的 `task-row__date`；修改输入控件时看表单的 `task-form__date` 和 `task-due-popup`。

## TASKS-D003 日期与逾期展示

**对应** TASKS-R003、TASKS-R004。见 [TASKS-T002](TASKS.md#tasks-t002-页面与日期控件)、[TASKS-T003](TASKS.md#tasks-t003-跨页日期联动)。

DatePicker 与 [日期工具](../../../frontend/src/utils/date.ts)使用日历日期字符串，后端 [WorkDate](../../../backend/app/schemas/common.py) 校验并写入 DATE。DatePicker 清空转为空草稿，Store 再映射为 `null`。逾期使用 [isTaskOverdue](../../../frontend/src/utils/tasks.ts) 与浏览器本地今天比较。Tasks 页每分钟和窗口聚焦时刷新今天；History 当日详情渲染时用同一工具，查看快照时隐藏动态逾期。

## TASKS-D004 跨页聚合与快捷写入

**对应** TASKS-R002、TASKS-R005。见 [TASKS-T003](TASKS.md#tasks-t003-跨页日期联动)。

[Tasks Store](../../../frontend/src/stores/tasks.ts) 的 `getTasksByDate` 用 `due === date` 选任务。[useDailyRecord](../../../frontend/src/composables/useDailyRecord.ts) 与习惯和计划数据合并，交给 [stats.ts](../../../frontend/src/utils/stats.ts)。[Dashboard](../../../frontend/src/views/DashboardView.vue)、[History](../../../frontend/src/views/HistoryView.vue) 共用该入口。总览的 [TaskSummary](../../../frontend/src/components/dashboard/TaskSummary.vue) 走 Store 的 `toggleTask`，与 Tasks 页发送相同的明确目标状态。History 的 [DayDetailPanel](../../../frontend/src/components/history/DayDetailPanel.vue) 显示当日任务，[History 快照](../history/DESIGN.md)另行读取服务端冻结的副本，任务改期只影响实时视图。

改日期统计口径时，要同步评估 Tasks Store 的日选择、Dashboard 完成率、History 月历及详情、快照兼容和测试；若改动仍沿用现有 `due` 日期字段，核对 API 查询、PATCH 和数据模型后记录是否需要改动。

## TASKS-D005 会话隔离与失败处理

**对应** TASKS-R006、TASKS-R007。见 [TASKS-T004](TASKS.md#tasks-t004-隔离并发与失败恢复)。

- Tasks Store 观察 [Auth Store](../../../frontend/src/stores/auth.ts) 的 `sessionId`。登录或恢复后加载，退出或换会话时同步清空列表、加载结果和旧锁。相同会话合并并发读取；通过会话版本丢弃迟到读写。[写入锁](../../../frontend/src/stores/sessionWriteLock.ts) 在 Store 层串行化写入，旧写入也不能释放新会话的锁。
- 请求层检查预期 HTTP 状态、任务结构、日期、UTC 时间和列表重复 ID，更新时还检查响应 ID。API 将空日期和备注映射为 UI 可选字段。后端鉴权失败为 401，参数失败为 422，非本人或不存在资源的更新、删除统一为 404。所有者来自后端认证上下文。
- `ready` 和 `loadError` 分开。聚合数据未就绪时不显示完成率。明确失败由 [useWriteFeedback](../../../frontend/src/composables/useWriteFeedback.ts) 提示；结果未知时按 [WRITE-D002](../write-recovery/DESIGN.md) 重读完整列表。创建遵循 [REL-004](../create-idempotency/DESIGN.md#rel-004-d004-客户端与上线顺序)：列表不能确认原创建是否失败，只能用原键恢复，回放后展示重新读取的当前数据。

## TASKS-D006 桌面任务工作区

- [TaskWorkspace.vue](../../../frontend/src/components/tasks/TaskWorkspace.vue) 复用公共页头、卡片和写入反馈，按 `8:403` 和兼容稿 `63:564` 呈现单列任务清单。[TaskWorkspaceNav.vue](../../../frontend/src/components/tasks/TaskWorkspaceNav.vue) 在一级「目标」下呈现「任务、目标、计划」。Router 继续使用原路径、登录回跳和实体详情 ID，侧栏按当前路由归属高亮。
- 兼容任务表单的高级区复用公共折叠过渡，收起后保存草稿。三个状态保留原文字，辅以浅蓝、浅黄和浅绿区分。「高」优先级增加小圆点。[交互细节整改](../desktop-ui/F_UI_02_DETAILS.md)
- 兼容新任务通过正常表单校验后，若状态为已完成，则先显示确认弹窗。返回修改保留草稿且不发写入请求。确认后把同一份输入交给原创建流程。普通创建、编辑与原操作恢复继续沿用各自流程。[公共表单控件整改](../desktop-ui/F_UI_02_CONTROLS.md)
- legacy 的状态胶囊使用账号完整列表计数，视觉单列保留原分组顺序和区域语义。新建默认只展示任务名称，高级字段折叠。编辑和恢复沿用原表单与 Store，保留草稿、写入确认、原键重放、截止日期和删除确认。
- F3 的六态筛选、分页及资源详情沿用已有 API，状态与分页以受约束的 URL 参数承载。直接返回清单恢复对应筛选和行焦点。core 的行级编辑复用 `TaskV2Editor`、版本冲突核对及查询缓存。F-INT-02B 在 core 且后端能力查询通过时开放独立任务创建，复用已审核的简洁与高级表单。read 隐藏新版写入口。搜索、日期、优先级和所属计划筛选显示暂不可用。[创建实现与验证](../desktop-ui/F_INT_02B.md)
- 详情按最终独立页 `65:1479` 展示任务属性、长期计划核对和习惯关联。确认与某计划有关系后可打开该计划。完整长期计划反查仍待接入。API 契约、关联语义及日期口径沿用原规格。[F-UI-02 执行台账](../desktop-ui/F_UI_02.md) · [F-UI-01 历史证据](../desktop-ui/F_UI_01.md)

## 历史决策与未来边界

- Tasks 表由 [SQLite 迁移 v2](../../../backend/app/db/migrations.py) 加入。本轮只读核对实际开发库仍为 v2，`tasks` 的字段、索引、外键和枚举约束与模型一致，主文件哈希未变。应用当前启动要求 v3，来自认证会话迁移。详见 [ADR 0001](../../adr/0001-sqlite-versioned-migrations.md) 和 [ADR 0002](../../adr/0002-cookie-refresh-sessions.md)。
- C1 历史归档描述的是当时的 Bearer 与 `/me` 恢复路径。当前初始化会话使用 Cookie `/refresh`，Tasks 业务请求仍用 Bearer。历史数据和验证按原阶段保留。见 [历史归档](../../context/HANDOFF_HISTORY.md)和[当前认证契约](../../BACKEND_API_CONTRACT.md#服务与认证)。
- 本轮写入恢复见 [WRITE-T001](../write-recovery/TASKS.md)。跨设备缓存刷新仍未纳入；冻结语义由 [History 规格](../history/REQUIREMENTS.md) 管理。
