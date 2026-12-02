# LifeOS V1.0 F3-A 核心业务页面技术审计与实施拆分

本文保留 F3-A 当时的能力、门禁与实施方案。后续 B-FIX-02 已实现创建收据，F-INT-02B／02C 又接入了独立 Task 和四类规划创建。目前的模式与门禁见 [现行应用架构](../ARCHITECTURE.md#模式状态与请求)和 [API 契约](../BACKEND_API_CONTRACT.md#现行接口导航)。本文的旧门禁描述按当时范围阅读。

2026-11-19（Asia/Shanghai）。状态为 **F3-A 待审批**。本文中的页面路径、文件清单和验收用例是后续批次方案。

## 1. 基线与前端真实状态

工作区为 `feature/auth`，HEAD `e9c3764`。后端路由取自含既有改动的工作区。用后端虚拟环境、`DATABASE_URL=sqlite:///:memory:` 和 `LIFEOS_ENV=test` 调用实际 FastAPI 应用的 `app.openapi()`，确认引擎指向内存。未执行 ASGI lifespan、HTTP 请求、迁移或业务测试。OpenAPI 给出注册路径和声明模型，动态字典、动作限制及业务错误另与 Router、Schema、Service 核对。产品规则和当前实现分别参照[产品规格](../../LifeOS%20产品规格.md)、[冻结设计](LifeOS_V1.0_DATA_MODEL_API_COMPATIBILITY_DESIGN.md)和[后端 API 契约](../BACKEND_API_CONTRACT.md)。

| 页面 | 当前实际功能、数据所有权与复用边界 |
| --- | --- |
| `/dashboard` | `DashboardView` 用 `useDailyRecord` 组合 Habit 月统计、旧日程及按 due 归日的旧 Task，并渲染 `HabitSummary`、`PlanSummary`、`TaskSummary`。`DailyBriefCard` 走独立 `useDailyBrief`，继续保留。卡片结构可复用，v2 的计划率和实际完成量须分别绑定服务端指标。 |
| `/plans` | `PlansView` 用旧 `plans` Store 加载每日独立日程、时间轴、创建、编辑、勾选及删除。`PlanFormCard` 保留旧日程语义。该页面当前没有长期计划、阶段或 Task Arrangement。 |
| `/tasks` | `TasksView`、`TaskList`、`TaskFormCard` 通过旧 `tasks` Store 做三态 CRUD、截止日分组、逾期及筛选。F2-B 已处理旧接口升级提示。复用布局和表单交互，六态页需独立 v2 模型及动作入口。 |
| `/habits` | `HabitsView`、`HabitManagement`、`HabitDayDetails`、`HabitWeeklyProgress`、`HabitWeekChart` 已有规则管理、日期补记及统计。`habits` Store 和 `useHabitRead` 持有定义、按月或区间读取、规则及打卡。目前页面写入仍走旧兼容入口，未接 v2 收据式操作与关联来源 UI。 |
| `/history` | `HistoryView` 保有月历、实时与冻结日详情、补存入口和周首日设置。`useDailyRecord` 仍服务旧月历；F2-B 的 `liveHistory` 只按需查选中日，`historySnapshots` 按日持有冻结读取及保存核对，`SnapshotDetail` 展示冻结版本。尚无通用审计时间线和进度趋势页签。 |
| `/settings` 与认证 | `SettingsView` 接入账号、会话及已确认的 `week_start`，由 `auth`、`preferences` Store 管理。`LoginView` 和路由守卫复用。尚无回收站入口。 |
| Goal、长期 Plan、回收站、Task 详情 | 当前没有相应业务路由。F2-B 已提供若干读写客户端和局部 Store 方法，详情、筛选、编辑与确认交互待接入。 |

现有壳层以 `AppLayout`、`AppHeader`、`AppSidebar` 和路由元数据为入口。通用 `SectionCard`、`DataLoadNotice`、`EmptyState`、`BaseBadge`、`BaseProgress`、`BaseModal`、`EditorFormCard`、`DateSwitcher`、`WriteRecoveryNotice` 复用。旧组件若绑定三态、due 或布尔勾选，应复用排版与交互，分别传入各自的视图模型。[页面](../../frontend/src/views) · [组件](../../frontend/src/components) · [路由](../../frontend/src/router/index.ts) · [组合函数](../../frontend/src/composables)

**F2-B 可直接复用。** `apiClient` 管理同源请求、认证续期、状态码和协议错误，`wire`、`wireSchemas` 校验版本化响应。五组客户端为 `planningApi`、`taskV2Api`、`recurrenceApi`、`historyV14Api`、`recycleBinApi`。`versionedCache` 提供会话内查询键、在途合并、失效与迟到守卫，`versionedWorkspace` 已包装详情、日计划、部分变更及恢复，`operationRecovery` 用原操作 ID 查收据。继续使用现有机制，新增领域门面和组件接线。`snapshotCapability` 默认 v1，在验证部署显式启用 v3。已确认 F2-B 的 Node 59/59、类型检查和构建通过、隔离后端 276/276、Chromium 6/6 和 D1 九组读取组合为历史证据。历史 v9／B1-D 仍 **BLOCKED**，原因是缺少匹配的可执行基线。[F1 审计](../audits/LIFEOS_V1_FRONTEND_AUDIT.md) · [F2 设计](LifeOS_V1_FRONTEND_F2_COMPATIBILITY_DESIGN.md) · [F2-B 验收](../audits/LIFEOS_V1_FRONTEND_F2B_ACCEPTANCE.md) · [后端联合验收](../audits/LIFEOS_V1_BACKEND_INTEGRATION.md) · [项目状态](../context/PROJECT_STATUS.md) · [路线图](../context/DEVELOPMENT_ROADMAP.md)

## 2. v14 API 能力矩阵

以下表格路径一律保留实际版本前缀，花括号表示 path 参数。`—` 为无 JSON 请求体。GET 默认 200，PATCH 和非创建命令以表中响应为准，204 无正文。通用恢复规则见 §5。后端使用动态字典时标明实际响应投影，类型名仅在确有 Pydantic 模型或注明前端 DTO 时使用。

### 2.1 Goal、Milestone、长期 Plan 与 Phase

| 实际 Method 与 Endpoint | 请求 → 响应 | 前端、错误与接入 |
| --- | --- | --- |
| `GET /api/v2/goals`、`GET /api/v2/plans` | `life?`、`confirmation?`、`limit?`、`offset?` → `GoalResource[]`／`PlanResource[]`，默认不含归档，默认 50 条，上限 100。 | `planningApi` 已有 DTO、客户端，新增各自分页列表 Store 门面和组件。检索错误保留筛选，404 详情为不可访问。 |
| `GET /api/v2/goals/{key}`、`GET /api/v2/plans/{key}`；`PATCH` 同路径 | GET 无体，PATCH `GoalEdit`／`PlanEdit`（含 `expected_revision`）→ 相应资源。 | 详情、编辑表单待接；409 重读 revision，422 映射字段，503 保留草稿。Goal `needs_review`、条件资格、待确认、提醒、可用动作取资源字段。 |
| `POST /api/v2/goals`、`POST /api/v2/plans` | `GoalCreate`／长期 `PlanCreate` → 201 对应资源。Goal 的 Plan 可空；Plan 可原子生成默认 Phase。 | F3-B 隐藏创建入口，收据独立验收后另行开放，见 §7。 |
| `GET/POST /api/v2/goals/{key}/milestones`、`GET/POST /api/v2/plans/{key}/phases`；`GET/PATCH /api/v2/milestones/{key}`、`GET/PATCH /api/v2/phases/{key}` | 子列表 limit/offset，Phase 支持 life。POST `MilestoneCreate`／`PhaseCreate` → 201；PATCH `MilestoneEdit`／`PhaseEdit` → 200；单条和列表为 `MilestoneResource`／`PhaseResource`。 | 已有读改 DTO，F3-B 只新增现有实体的行级编辑器。两个子资源的创建均关闭，见 §7。父项 404，版本 409，字段 422。 |
| `POST /api/v2/{collection}/{key}/actions`（`goals`、`plans`、`phases`）；`POST /api/v2/milestones/{key}/actions` | `CoreAction`（`start/pause/archive/resume/evaluate/confirm/decline/snooze`，仅 snooze 接收 `remind_on`）或 `MilestoneAction`（`confirm/reopen`），含 UUID `operation_id` 和 revision → `CoreReceipt`。 | 已有客户端。复用命令恢复，新增详情动作菜单；评估资格和真正完成分别展示，按 `available_actions` 开按钮。409 重读证据和 revision，未知结果查收据。缺后台批量评估调度。 |
| `GET /api/v2/goals/{key}/{target}`、`PUT/DELETE /api/v2/goals/{key}/{target}/{target_id}`（`plans`、`tasks`、`habits`）；`GET /api/v2/milestones/{key}/plans`、`PUT/DELETE /api/v2/milestones/{key}/plans/{target_id}` | — → GET `EdgeResource[]`，写 204。 | 复用 `planningApi.edges/link/unlink`，批次 B 新增关联面板，按边的真实 ID 引用现有记录。404 指端点无权或缺失，读回边集合处理未知写。 |
| `GET /api/v2/plans/{plan_id}/tasks`、`PUT/DELETE /api/v2/plans/{plan_id}/tasks/{task_id}`；`GET /api/v2/plans/{plan_id}/habits`、`PUT/DELETE /api/v2/plans/{plan_id}/habits/{habit_id}` | GET `EdgeResource[]`／`PlanLinkedHabit[]`；PUT `PlanHabitUpdate` 带 `phase_id?`、用于比较的 `expected_phase_id?`，DELETE 无体 → 204。 | 已有 `planningApi` 和 `setPlanTask`。Plan 侧持有关系键；仅列该 Plan 阶段，可解除阶段而保留关系。错 Plan 的阶段 422、旧边 409、跨账号 404。尚无通用 Task→Plan 反查 API。 |
| `GET /api/v2/{collection}/{key}/progress`（`goals`、`plans`） | — → `ProgressResource`，含 `completion`、`contributions`、`plan_context`、`habits`、版本。 | 已有客户端。新增进度和贡献明细组件，使用服务端结果。Goal 去重、独立里程碑与空 Plan 规则保持冻结，Habit 只作参考。零有效事项保留空态。 |

软删除、恢复及历史进度采样见 §2.4。证据为[核心 Router](../../backend/app/routers/core_api.py)、[核心 Schema](../../backend/app/schemas/core_api.py)、[核心服务](../../backend/app/services/core_api.py)、[关系服务的有效端点组合](../../backend/app/services/history_relationships.py)和[进度及关系 Router](../../backend/app/routers/history_records.py)。通用路径接收的枚举组合比实际支持的边更广，以服务校验为准。

### 2.2 Task、每日计划和周期

| 实际 Method 与 Endpoint | 请求 → 响应 | 前端、错误与接入 |
| --- | --- | --- |
| `GET /api/v2/tasks`、`GET /api/v2/tasks/{key}`、`PATCH /api/v2/tasks/{key}` | 列表 `status/due/scheduled_date/limit/offset` 皆可选，详情无体，PATCH `TaskEditV2` → `TaskResourceV2[]`／`TaskResourceV2`。 | 复用 `taskV2Api`，新增六态列表和按 ID 详情门面。六态为 `not_started/in_progress/completed/skipped/on_hold/archived`，细分 `life/outcome`，`completed_at` 可空且有 `completion_time_known`。Task 分类字段已支持读改，409 读回最新版本。 |
| `POST /api/v2/tasks` | `TaskCreateV2` → 201 `TaskResourceV2`。 | 受限创建。独立计划日、截止日、分类按 v2 DTO 表达，禁止把旧三态创建当 v2。 |
| `GET /api/v2/tasks/{task_id}/completion-options`；`POST /api/v2/tasks/{task_id}/actions`；`GET /api/v2/operations/{operation_id}` | 预读动态对象对应 `CompletionOptions` 前端 DTO。动作体为 `CompleteTask/ReopenTask/SkipTask/RestoreSkippedTask/TaskLifeAction` 判别联合 → `TaskActionReceipt`。操作 GET 为当前账号原收据动态对象。 | 已有校验和 `taskAction` 包装。动作面板按候选资格及当前 revision 展示默认勾选、重开默认保留与指定撤销。旧基线完成时间显示未知。结构化 422 保留候选理由，409 重读选项，503／断线用原 ID 查。普通编辑的 revision 仅防覆盖。 |
| `GET/POST /api/plans`、`PATCH/DELETE /api/plans/{plan_id}` | GET `date` 或 `start_date/end_date`；POST 旧 `PlanCreate` → 201，PATCH `PlanUpdate` → 200，读取／编辑为 `PlanResponse[]`／`PlanResponse`，DELETE 204。 | 旧 `plans` Store 与表单可继续用。创建有旧 REL-004 收据，409／410 按原键恢复；对象是独立旧日程。 |
| `GET /api/v2/daily-plan`；`GET /api/v2/arrangements`、`GET /api/v2/arrangements/{key}`、`POST /api/v2/arrangements`、`PATCH /api/v2/arrangements/{key}` | 日计划 `date,view=pending/all` → `DayPlan`（`tasks`、`legacy_plans`）；安排列表 `date` → `ArrangementResource[]`，详情及修改 → `ArrangementResource`；POST `ArrangementCreate` → 201，PATCH `ArrangementEdit`。 | 读改 DTO 已有，新增日计划分组、安排详情及改期组件。保留 Scheduled、Arrangement、Due、Completed At 四种不同事实。`all` 保留提前完成的未来安排，`pending` 排除。409 同日重复或版本冲突，核对原日和目标日。安排创建仍关闭，同日唯一约束没有收据。 |
| `GET/POST /api/v2/task-templates`、`GET/PATCH/DELETE /api/v2/task-templates/{template_id}`；`GET/POST /api/v2/task-templates/{template_id}/occurrences` | 模板读 `TemplateResource[]`／`TemplateResource`，POST `TemplateCreate` → 201，PATCH `TemplateEdit` → 动态模板或编辑结果，DELETE 204。实例 GET 动态数组，POST 可省略的 `GenerateOccurrences` → 动态 `{occurrences, created_task_ids}`；现有 TS 为 `Occurrence`、`TemplateEditResult`、`GeneratedOccurrences`。 | `recurrenceApi` 已有读改和生成。模板新增关闭。高级区显示范围、受保护实例和更新结果；生成按槽幂等，可查实例，模板编辑 409 重读原 revision，422 更正日期／范围。实例 Task 使用同一详情和动作入口。 |

旧 `GET /api/tasks` → `TaskResponse[]`，`POST /api/tasks` 用 `TaskCreate` → 201 `TaskResponse`，`PATCH /api/tasks/{task_id}` 用 `TaskUpdate` → 200 `TaskResponse`，`DELETE /api/tasks/{task_id}` → 204。现有页面接入三态与旧 REL-004 创建。存有无法表示的 v2 状态时旧读取可返回升级 409。v2 删除走 §2.4。证据为[旧 Task Router](../../backend/app/routers/tasks.py)、[Task Router](../../backend/app/routers/task_v2.py)、[Task Schema](../../backend/app/schemas/task_v2.py)、[日投影服务](../../backend/app/services/task_v2.py)、[周期 Router](../../backend/app/routers/recurrence.py)及[周期 Schema](../../backend/app/schemas/recurrence.py)。

### 2.3 Habit、分类、标签、子项和设置

| 实际 Method 与 Endpoint | 请求 → 响应 | 前端、错误与接入 |
| --- | --- | --- |
| `GET/POST /api/habits`、`GET/PUT/DELETE /api/habits/{habit_id}` | 列表支持 `include_rules`、`plan_id`；POST `HabitCreate`、PUT `HabitFields` → `HabitResponse`（POST 201），GET 单条／数组，DELETE 裸 204（符合草稿条件）。 | 现有 Habits 页面、Store 和旧创建收据接入。删除冲突展示现有打卡／引用限制；旧 `plan_id` 只指每日独立日程。 |
| `GET /api/habits/{habit_id}/rule`、`GET/POST /api/habits/{habit_id}/rules`、`PATCH /api/habits/{habit_id}/rules/{effective_from}`、`POST /api/habits/{habit_id}/archive`、`POST /api/habits/{habit_id}/restore` | 单规则 `date` 查询；POST 规则 `HabitFields`、PATCH `RuleChange`、归档／恢复 `EffectiveDate` → `RuleResponse` 或列表（新增、归档／恢复 201）。 | 已接入规则表单和生效日展示；422 处理未来日、频率等字段，409 刷新规则链。此 restore 是规则恢复，回收站恢复另有路由。 |
| `GET /api/habits/checkins`、`GET /api/habits/stats`、`GET /api/habits/weekly-progress`；`PUT /api/habits/{habit_id}/checkins/{checkin_date}` | 三个 GET 都用 `start_date/end_date`。打卡列表默认 `HabitCheckinResponse[]`，`include_incomplete=true` 时为 `AuditedCheckin[]`。统计为 `HabitRangeStats`／`WeeklyHabitProgress[]`。旧 PUT 用 `HabitCheckinUpdate`，返回写入后的旧打卡结果。 | 已接入旧独立打卡及周统计。B1 行为沿用；未来日或无有效规则的写入按后端提示处理。 |
| `GET /api/habits/{habit_id}/plans`、`PUT/DELETE /api/habits/{habit_id}/plans/{plan_id}`；`GET /api/v2/tasks/{task_id}/habits`、`PUT/DELETE /api/v2/tasks/{task_id}/habits/{habit_id}` | 无体，旧 GET `string[]`，v2 GET `TaskLinkedHabit[]`，写 204。长期 Plan 与 Habit 路由见 §2.1。 | 当前旧关联可用，Task 侧新增关联组件并复用 `planningApi`。404 重新选择有效对象，网络未知后读关系当前值。 |
| `PUT /api/v2/habits/{habit_id}/checkins/{day}` | `ManualCheckin`（`completed`、`operation_id`）→ 动态收据，对应前端 `ManualCheckinReceipt`，含 `checkin`、`sources`、`released_source_ids`。 | 已有 `taskV2Api.checkin` 和恢复包装。Task 定向撤销在 Task 动作中完成。新增按日来源结果显示，避免从“目前已打卡”推断来源，通用按日实时来源查询见 §7。 |
| `GET /api/v2/categories`；`GET/PATCH /api/me/preferences` | 分类 → `CategoryOption[]`；偏好 PATCH `PreferencesUpdate`，读写 `PreferencesResponse`。 | `planningApi.categories` 可复用到 Goal、Plan、Task 的主分类控件。设置页复用已确认周首日；422 保持旧值。自定义分类、标签、Task 子项均无对应已注册写接口。 |

证据为[Habit Router](../../backend/app/routers/habits.py)、[Habit Schema](../../backend/app/schemas/habit.py)、[Habit 联动 Router](../../backend/app/routers/habit_linkage.py)、[联动 Schema](../../backend/app/schemas/habit_linkage.py)、[打卡来源服务](../../backend/app/services/habit_checkins.py)及[偏好 Router](../../backend/app/routers/preferences.py)。

### 2.4 History、快照、审计和回收站

| 实际 Method 与 Endpoint | 请求 → 响应 | 前端、错误与接入 |
| --- | --- | --- |
| `GET /api/v2/daily-summary`、`GET /api/v2/history/events` | 摘要 `date` → `DailySummaryResource`。事件 `start_date/end_date`、可选 `subject_kind/event_type/cursor/limit` → `HistoryEventsResource`（含 `next_cursor` 和覆盖说明）。 | 日详情已按需读。事件有客户端，缺时间线、筛选及游标 UI。显示真实未知与覆盖起点，不能把未知显示为零。 |
| `GET /api/history/snapshots/{date}`、`GET /api/v2/history/snapshots/{date}`、`GET /api/v3/history/snapshots/{date}`；对对应不带日期的路径 `POST` | `HistorySnapshotCreate` → 201 对应 `HistorySnapshotResource`、`HistorySnapshotResourceV2` 或 `HistorySnapshotResourceV3`。GET v1 为 v1 正文／原投影，v2 读取原 v1/v2 或已存的 v2 兼容投影，v3 读原 v1/v2/v3；以现有 `SnapshotResource` 和保存数据为准。 | 已有 Store、版本化展示和失联按日核对。404 为无当日记录，406 为版本不兼容，真实重复保存 409 后读冻结值，未来日 422。只显示存储正文或存储投影。 |
| `GET/POST /api/v2/{collection}/{key}/progress-snapshots`（`goals`、`plans`） | GET `period=day/week/month`、`start_date/end_date` 可选 → `ProgressSnapshotResource[]`；POST 无体，采样当前上海日 → 201 同模型单条。 | 复用客户端，新增趋势组件和保存确认。重复 409 或未知写按日读样本，使用冻结 ID，源回收后仍可读。没有任意补取历史采样接口。 |
| `GET /api/v2/recycle-bin`、`GET /api/v2/{kind}/{key}/delete-impact` | 无体 → 动态列表／对象，前端 `RecycleItem[]`／`RecycleItem`，有 `eligible_at`、`can_*`、阻塞及引用摘要。 | 已有客户端，新增回收站页和删除影响组件。类型包括 Goals／Milestones／Plans／Phases／Tasks／Habits／Templates／Occurrences／Arrangements／Legacy Plans。 |
| `DELETE /api/v2/{kind}/{key}`、`POST /api/v2/recycle-bin/{kind}/{key}/restore`、`POST /api/v2/recycle-bin/{kind}/{key}/purge` | 删除／恢复无体，204；`PurgeRequest`（UUID v4 `operation_id`、`expected_revision`）→ 动态收据，对应 `PurgeReceipt`。 | 有客户端和删／恢复观察包装，待接完整 UI、最终回收收据恢复。满 30 天且服务端允许才开放明确确认操作；409 展示版本或仍存在的引用，未知提交按原操作 ID 查证。无批量或自动回收。 |

证据为[History Router](../../backend/app/routers/history.py)、[日摘要及审计 Router](../../backend/app/routers/history_records.py)、[History v14 Schema](../../backend/app/schemas/history_v14.py)、[回收站 Router](../../backend/app/routers/recycle_bin.py)和[回收服务](../../backend/app/services/recycle_bin.py)。

## 3. 页面与路由方案

| 页面与建议 URL | 交互形态、来源与导航 |
| --- | --- |
| Dashboard `/dashboard` | 主导航。保留简报和快捷入口，新增上海日摘要，用不同卡片呈现今日安排、到期、实际完成与 Habit。快捷完成跳到同一 Task 动作入口。 |
| Goals `/goals`、Goal Detail `/goals/:id` | 主导航「目标与计划」入口下的目标列表和可直达详情。默认显示进行中的目标与待复查标签。详情内嵌里程碑、关联、进度，低频编辑用抽屉／弹窗。独立 Goal 可正常阅读与编辑，创建入口关闭。 |
| Long-term Plans `/long-term-plans`、Plan Detail `/long-term-plans/:id` | 和 Goals 共用导航组，列表可互跳。详情展示阶段与本 Plan 的 Task/Habit 关系。未分阶段为普通组。关联已有实体优先，状态在各引用位置同步。 |
| Tasks `/tasks`、Task Detail `/tasks/:id` | 主导航和路由级详情。桌面宽屏可以列表旁显示详情，375px 独立详情页；从 Goal／Plan／当日安排访问同一 ID。详情提供现有 Task 的分类与关联编辑。来源带回跳，周期面板留给 F3-C。 |
| Daily Plan `/plans` | 保留旧书签及主导航名。分区展示新任务安排、未安排的到期提示及旧「独立日程」。改期与时间编辑使用局部弹窗，旧日程继续用现有表单。支持 `?date=YYYY-MM-DD`。 |
| Habits `/habits` | 主导航保留。独立打卡与周统计继续现有路径；规则和来源详情放既有管理面板，长期关联在长期 Plan 页管。 |
| History `/history` | 主导航保留。月历以现有范围读取为兼容视图，选中日才读 v14 日明细；冻结详情与实时详情独立，审计时间线按需进入。趋势从 Goal／Plan 详情进入，回收后可经保留的历史入口以冻结 ID 查询。 |
| Recycle Bin `/settings/recycle-bin`、Settings `/settings` | 设置内二级路由。回收站列日期、引用、恢复和明确的回收按钮，破坏性确认使用带焦点管理的弹窗。设置保留账号、会话、周首日。 |

导航仅列主入口和必要的列表分组。现有 `navItems` 和登录返回路径都依赖静态路径集合，新增详情后须分开维护导航项与认证允许的已匹配内部路由；保留 URL 编码、查询日期校验及现有安全重定向约束，验收深链、坏 ID、登录返回及外部跳转拒绝。375px 提供单列、整屏详情或可滚动弹窗，1440px 提供分栏和详情侧栏。键盘可完成关联选择、关闭弹窗并回到触发点，错误和待确认用内联提示。页面加载只取首屏所需数据。[现有守卫](../../frontend/src/router/workspaceGuard.ts)

## 4. Store、DTO 与跨模块数据流

- **按领域划分。** Goal、长期 Plan、Task v2 使用 §6.2 的薄领域 Store。现有 Habits、旧日程、偏好、认证继续持有各自领域。F2-B 查询缓存集中保存服务端响应。列表、进度和边是按查询键缓存的服务端投影。可操作的 Task 从同一详情键读最新 revision；边投影只提供 Task ID、只读摘要及当前 Plan 的 Phase。
- **边与来源。** Goal 管理 Goal→Plan/Task/Habit，Milestone→Plan 也由 Goal 领域管理；长期 Plan 管理 Plan→Task/Habit 及每条边的 Phase；Task 管理 Task→Habit。进入 Task 时保留已知来源，例如 `?from=goal&sourceId=…` 或 `?from=plan&sourceId=…`。来源是导航上下文；已验证边才能证明关联。只接受已匹配的 Goal／长期 Plan 路由及合法 ID，回跳用命名路由，直达时可回 Task 列表。禁止扫全量 Plan 或逐 Plan 请求反查，也禁止用本地缓存判断全量关系。仅当特定 Plan 的完整任务边集合成功返回且缺少该 ID，才能显示「与此计划无关联」。直达、请求未完成、失败或无完整反向 API 时显示「关联信息未知」；已知的部分来源仍可显示，并明确覆盖范围。Task 详情可选择一个 Plan 后查询该计划的关系。
- **Habit 来源。** 只展示完成选项、原操作收据或已记录的审计事件明确返回的 Task／操作／业务日来源。有关联只代表候选，完成结果只代表该日状态，均不可用于推断来源。缺按日总查询时，未覆盖的来源显示未知，带旧来源的记录也不可按空数组解释。F3-B 接入核心 Task 动作所需的完成候选和默认保留语义，独立打卡、来源页面和高级定向撤销留给后续批次。
- **每日与历史。** `DayPlan` 驱动当前安排交互，`daily-summary` 驱动日指标，实际完成数使用真实事件。改期同时失效旧日和新日安排、计划、日摘要和事件。后端计算 Goal 去重及历史计划率，前端只格式化、解释及显示来源。进度样本与 D1 走独立冻结查询键，按账号、资源／日期、版本和区间读取。新建样本只刷新它所属的样本索引。
- **Task 状态同步。** `taskId` 是各处唯一的导航和写入目标。Task 命令收据确认后，按现有 cache mutation 失效 Task、Plan、Goal、关系、进度、日投影和审计。Habit 结果命中时同时失效 Habit 及其日期。关系和回收按受影响族失效，反向日期不全时用现有族级失效，不猜测完整日期。通知使用 `businessCacheSync` 现有跨标签页脏信号。
- **会话与未知。** 保留 `auth.sessionId` 隔离，换号或退出时清列表、缓存、未完成请求的挂载结果和组件草稿，不接受旧会话响应。交互可先显示请求中、保留输入或选中项；完成、撤销、恢复、最终回收及快照的业务结果等待服务端确认。旧缓存可以标记过期待刷新。复用 F2-B DTO，详情来源和未知状态使用页面视图模型。F3-B 不引入创建客户端或创建表单。

[现有缓存](../../frontend/src/stores/versionedCache.ts) · [命令与关系包装](../../frontend/src/stores/versionedWorkspace.ts) · [收据恢复](../../frontend/src/stores/operationRecovery.ts) · [冻结缓存](../../frontend/src/stores/historySnapshots.ts) · [业务 DTO](../../frontend/src/types)

## 5. 错误与恢复规则

| 情况 | 页面行为与恢复依据 |
| --- | --- |
| 401／403／404 | 延续认证续期及路由守卫。失去会话回到登录，必要时按允许的深链恢复。权限不足显示不可执行，404 表示当前账号不可读取。D1 的 404 表示无可读当日数据，操作查询的 404 只表示当前未查到收据。 |
| 409 | 先按准确端点识别旧 Task 升级、D1 已存、版本冲突、重复安排或阻塞引用。读回当前值和 revision，保留输入供用户对比，再决定是否发新命令；D1 读回已有冻结记录。 |
| 406／410 | D1 406 展示升级，避免重复保存。旧创建及未来已验证的创建收据 410 表示过期，停止当前提交恢复，核对后由用户明确开启新意图。普通命令收据当前没有同样的 TTL 契约。 |
| 422 | 映射字段错误、错误阶段或所选 Habit 原因，保留其余输入。显示结构化 `detail`，不可把它当成提交成功。 |
| 503／超时／断网／响应协议异常 | 先提示结果待核对。可识别命令按相同账号、原 `operation_id` 查询，用户触发时才使用原载荷重放。D1 或进度样本按日期读回。普通编辑、关系和恢复读回只表示当前值，未证明原请求成功。旧创建沿用原键和等价载荷；无可核查收据的关闭入口不启用。 |

## 6. 实施批次及验收

文件路径按前端目录列出，审批后依获批范围实施。各批复用 v14 独占隔离夹具和单 worker，后端扩展另用独立夹具。F3-B 的确切命令和证据见 §6.3，后续批次增补专项验证，保留原回归结论。各批禁止改后端、真实库、迁移、依赖和产品规则。 [现有 E2E 指南](../../frontend/docs/E2E_TESTING.md) · [v14 已有回归](../../frontend/tests/e2e-v14/compatibility.spec.ts)

| 批次与目标 | 前置及文件边界 | 验收、交付与失败回退 |
| --- | --- | --- |
| **F3-B 核心实体**。Goal、Milestone、长期 Plan／Phase 与六态 Task。 | F3-A 审批、F2-B 基线和隔离预置实体。实施权限、逐文件清单及专项验收统一见 §6.1～§6.3。 | 交付列表、详情、编辑、合法动作和现有实体关系。回滚关闭新入口或写入，保留兼容读取。 |
| **F3-C 日常执行**。安排、Habit 关联打卡、周期。 | 依赖 Task 共用详情及 Plan 关联。允许改 `views/PlansView.vue`、`HabitsView.vue`、`TaskDetailView.vue`、`components/habits/HabitManagement.vue`、`stores/versionedWorkspace.ts`、`stores/versionedCache.ts` 及相关 `taskV2Api/historyV14Api/recurrenceApi`。预计新增 `components/plans/ArrangementEditor.vue`、`components/tasks/TaskCompletionPanel.vue`、`TaskTemplatePanel.vue`、`tests/e2e-v14/daily-execution.spec.ts`。 | 同日来源去重、跨日两安排、提前完成保留历史、due 不入计划分母、改期刷新两日；两个 Task 贡献同日 Habit、默认保留和定向撤销保护独立打卡、主动取消后不复活；测跨午夜、月末／闰日、暂停不补及模板保护实例。交付日页面和执行面板。失败时关闭执行写面板，保留 v2 投影与原收据核对。 |
| **F3-D 历史与安全**。审计、趋势、冻结阅读和回收。 | 依赖 B 的名称和稳定 ID、C 的事件与日期投影。允许改 `views/HistoryView.vue`、`SettingsView.vue`、`router/index.ts`、`router/workspaceGuard.ts`、`stores/liveHistory.ts`、`historySnapshots.ts`、`versionedWorkspace.ts` 及 `historyV14Api`、`recycleBinApi` 接线。预计新增 `views/RecycleBinView.vue`、`components/history/AuditTimeline.vue`、`ProgressTrend.vue`、`components/common/DeleteImpactDialog.vue` 和 `tests/e2e-v14/history-recycle.spec.ts`。 | 保持 D1 三版本九组合，核验迟到完成不改前日、新采样不改旧样本、源回收后快照仍可读、月历不逐日请求。测 30 天前拒绝、期满仍有引用拒绝、恢复保持 ID、显式回收与同 ID 收据重放。交付时间线、趋势及回收站。失败时停止新删／回收提交，保留查询和冻结解码。 |
| **F3-E 整体联调**。Dashboard 及发布验收。 | 依赖 B～D 的查询、恢复和冻结兼容验收。允许改 `views/DashboardView.vue`、`components/dashboard/{HabitSummary,PlanSummary,TaskSummary}.vue`、`composables/useDailyRecord.ts`、涉及接线的 `stores/businessCacheSync.ts` 与现有测试支撑。预计新增 `tests/e2e-v14/core-workflow.spec.ts`，据批准记录联合验收证据。Daily Brief 内容来源独立保留。 | 验证 Goal→Plan/Phase→Task→安排→完成→Habit→History→回收流程；校验旧 409、新旧 406、同账号跨标签页同步、两账号隔离、断线收据、刷新恢复、跨上海业务日及 375px／1440px。交付发布验收记录和能力清单。失败时撤回整体入口或关闭新写，继续读现存 v2/v3 数据；禁止用历史 v9 工件冒充重跑。 |

### 6.1 F3-B 权限与回滚

| 功能 | F3-B 权限 |
| --- | --- |
| Goal | 允许列表、详情、编辑、查询进度和生命周期命令。 |
| Milestone | 允许读取、编辑、确认、重开。 |
| 长期 Plan | 允许列表、详情、编辑、查询进度和生命周期命令。 |
| Phase | 允许读取、编辑和生命周期命令。 |
| Task | 允许六态读取、编辑及服务端允许的状态命令。 |
| 关联 | 允许对已存在的实体走 §2 中已注册的写路径，Plan 侧可以变更本 Plan 的 Phase 或只解除本边。 |
| 创建 | Goal、长期 Plan、Task、Milestone、Phase、Arrangement、周期模板一律关闭。七条实际路径和收据验收条件见 §7。 |
| 后续批次 | Task 子项和标签暂不实现。安排与周期执行、独立打卡与来源管理、审计与回收站 UI、Dashboard 改造另属后续批次。 |

用独占 v14 夹具预置完整数据，新增用例启动页面时实体已经存在。F3-B 页面隐藏创建入口，若保留禁用控件则在点击前说明原因，表单快捷键、空态、关联选择器和深链均不能发出创建请求。不得借用旧 API 创建新实体，也不得借助 Mock、LocalStorage 或前端直接写库。现行旧兼容模式及原六条回归继续运行；F3 模式不把旧创建作为降级选项。创建收据另立后端任务，F3-B 无权开放。发现未支持操作时记录路径、响应、受影响用例和最小后端依赖；其余独立功能继续完成。

**实施与回滚配置。** 拟在现有 `config/api.ts` 增加前端部署配置 `VITE_LIFEOS_F3_MODE`，默认 `legacy` 保留原 `/tasks` 及其升级提示，隔离验收用 `core` 挂载六态列表、详情和许可范围内的写入。`read` 保留相同 v2 路由和 D1 v2/v3 读取，仅停用 F3 写。上线回滚先切 `read`，必要时隐藏新菜单，保留可读深链。创建不受模式开启影响。回滚和发布均不接触真实开发库。

### 6.2 F3-B 文件清单与唯一数据所有权

以下 `src/`、`tests/` 均相对 `frontend/`。按下列文件实施。领域 Store 保存筛选、加载与领域动作编排，`versionedCache` 保存查询响应，组件保存当前交互和未提交草稿。同一 Task 的可编辑数据只用 `['task','detail',id]`。列表、Plan／Goal 边投影和进度只作查询显示，命令成功或确认收据后失效并重读，不在各 Store 人工修改实体副本。

| 文件 | 状态 | 具体职责 |
| --- | --- | --- |
| `src/stores/goals.ts` | 新增 | Goal、Milestone 的分页／筛选、详情、编辑、生命周期和边。读用 `versionedWorkspace.goal`、`planningApi.goals/milestones/milestone/edges/progress`，写用 `editGoal/editMilestone/action/link/unlink`。复用 `['goal','detail',id]`，新增 `['goal','list',filterKey]`、`['goal','milestones',goalId,filterKey]`、`['goal','milestone',id]`、`['edges',edgeKind,id]`、`['progress','goal',id]`。 |
| `src/stores/longTermPlans.ts` | 新增 | 长期 Plan 与 Phase 的筛选、详情、编辑、生命周期、PlanTask／PlanHabit 和整体进度。读用 `versionedWorkspace.plan/planTasks` 及 `planningApi.plans/phases/phase/edges/progress`，写用 `editPlan/editPhase/action/setPhaseEdge/unlink`，PlanTask 复用 `setPlanTask`。用 `['plan','detail',id]`、`['plan','list',filterKey]`、`['plan','phases',planId,filterKey]`、`['plan','phase',id]`、`['edges','plan-tasks',planId]`、`['edges','plan-habits',planId]`、`['progress','plan',id]`。 |
| `src/stores/taskV2.ts` | 新增 | 承担 Task 列表筛选、单实体详情、编辑及动作；`taskV2Api.list/edit/options`，详情和命令复用 `versionedWorkspace.task/taskAction`。通过 `planningApi.edges/link/unlink` 管理 Task→Habit。列表 `['task','list',filterKey]`，详情 `['task','detail',id]`，Habit 边 `['edges','task-habits',id]`；完成选项在操作前重新读取。 |
| `src/stores/versionedWorkspace.ts` | 现有，修改 | 保留现有缓存键与 Task 动作包装；公开／复用 `observeWrite` 支持 PATCH 和边的读回，核心命令使用 `operationRecovery` 与 `CoreReceipt` 校验。命令确认后失效相应族。不增加领域列表、筛选或实体状态。 |
| `src/stores/tasks.ts`、`src/stores/index.ts` | 现有，保留 | 旧 Task Store 继续服务 `TasksView`、Dashboard、旧 `useDailyRecord` 及启动订阅，新领域 Store 直接导入，保留旧导出。 |
| `src/stores/versionedCache.ts`、`src/stores/operationRecovery.ts`、`src/stores/businessCacheSync.ts`、`src/stores/auth.ts` | 现有，保留 | 使用既有键族、会话代次、跨标签页通知与原 ID 恢复。筛选键用规范的查询参数序列化，前缀遵循现有失效策略；分类选项共享 `['plan','categories']`，由 `planningApi.categories` 读取；命令页不得另建收据队列。 |
| `src/utils/planningApi.ts`、`src/utils/taskV2Api.ts`、`src/utils/apiClient.ts`、`src/utils/wire.ts`、`src/utils/wireSchemas.ts`、`src/types/planning.ts`、`src/types/taskV2.ts` | 现有，保留 | 已有读改、关系、动作与 DTO 足够。复用协议校验和 `CoreReceipt`／`TaskActionReceipt`。如实测需补类型，先记录实际缺口及受影响契约并确认文件边界。 |
| `src/config/api.ts`、`src/router/index.ts`、`src/router/workspaceGuard.ts`、`src/components/layout/AppSidebar.vue` | 现有，修改 | 接入 §6.1 模式、路由分组、登录回跳和详情页导航高亮。保留旧约束，详情直达使用已匹配命名路由校验。 |
| `src/views/GoalsView.vue`、`src/views/GoalDetailView.vue`、`src/views/LongTermPlansView.vue`、`src/views/PlanDetailView.vue` | 新增 | 页面负责筛选、详情布局、明确关联范围、进度展示以及现有实体的编辑草稿；Goal 与 Plan 页面分别调用其领域 Store。 |
| `src/views/TaskV2ListView.vue`、`src/views/TaskDetailView.vue` | 新增 | 六态列表、详情面板、状态展示、分类、操作选项和来源回跳。独立保留旧 `TasksView`。Task 表单保存载入草稿时的 revision，409 后保留草稿；用户确认合并后才采用新 revision。 |
| `src/components/planning/PlanningRelationPanel.vue`、`src/components/planning/PlanningProgress.vue`、`src/components/tasks/TaskV2Editor.vue`、`src/components/tasks/TaskActionPanel.vue` | 新增 | 依次承担已存在实体的选取及已确认／未知状态呈现、服务端进度贡献展示、现有 Task 的 PATCH 表单、服务器驱动的动作与确认。Plan、Phase、Milestone 等编辑在详情中复用通用表单壳。 |
| `src/components/common/EditorFormCard.vue`、`src/components/common/BaseModal.vue`、`src/components/common/DataLoadNotice.vue`、`src/components/common/WriteRecoveryNotice.vue`、`src/components/common/BaseBadge.vue`、`src/components/common/BaseProgress.vue` | 现有，保留 | 复用表单、焦点管理、错误、恢复及状态显示。 |
| `src/views/TasksView.vue`、`src/components/tasks/TaskList.vue`、`src/components/tasks/TaskFormCard.vue` | 现有，保留 | 仅在旧兼容模式继续作为现有入口，保留原行为与原回归。F3-B 不挂载旧创建表单。 |
| `tests/workspace.test.mjs`、`tests/e2e/fixtures/v14_database.py` | 现有，修改 | 追加前端边界、模式、状态及缓存断言。仅在 `core` 测试配置下，于既有目录、SQLite 版本和归属检查通过后预置独占数据，并复验外键和完整性；原本的空库回归保留。 |
| `tests/e2e-v14/core-pages.spec.ts` | 新增 | 双账号、真 API、六态、关系、冲突、创建门禁、深链及响应式验收。 |
| `tests/e2e-v14/compatibility.spec.ts`、`tests/e2e/fixtures/v14_run.mjs`、`playwright.v14.config.ts` | 现有，保留 | 原六条断言不改。现有 runner 透传环境变量并接受 spec 文件名，继续单 worker。 |
| `src/views/PlansView.vue`、`src/views/HabitsView.vue`、`src/views/HistoryView.vue`、`src/views/SettingsView.vue`、`src/views/DashboardView.vue`、`src/stores/historySnapshots.ts`、`src/stores/liveHistory.ts`、`src/utils/historyV14Api.ts`、`src/utils/recurrenceApi.ts`、`src/utils/recycleBinApi.ts` | 暂不处理 | 保留 F2-B 现有读写及快照行为，分别留给 F3-C／D／E。后端、真实库、迁移、依赖和本批外配置也在实施范围之外。 |

### 6.3 F3-B 六态矩阵和统一验收

列表与详情按 `status` 展示六态，保留原始 `life`、`outcome` 和 `pending_confirmation` 各自含义。动作区以最新详情 `available_actions` 为准，未知动作不执行。下表是对隔离夹具和当前后端响应的断言，不能写成前端状态转换表。每行先验证列表过滤、详情、允许及禁止按钮，再通过真实命令和重读检验结果。

| 夹具与可见态 | 预期服务端许可与场景 | 通过条件 |
| --- | --- | --- |
| `not_started`，`life=not_started/outcome=open` | `start`、`hold`、`archive`、`complete`、`skip`；执行 `start`。 | 显示未开始；无 `resume/reopen/restore-skip`；原 ID 更新为进行中。 |
| `in_progress`，`life=in_progress/outcome=open` | `hold`、`archive`、`complete`、`skip`；执行 `complete`，按最新选项提交。 | 显示进行中；无 `start/reopen`；重读完成态和真实完成时刻。 |
| `completed`，`life=in_progress/outcome=completed` | `hold`、`archive`、`reopen`；用独立夹具分别验证真实完成和旧完成基线。 | 无再次完成按钮；旧 `completed_at=NULL` 且 `completion_time_known=false` 显示「完成时间未知」，不使用创建／更新时间替代。使用当前目标事件或旧基线身份重开后，原 ID 的 `outcome=open`。 |
| `skipped`，`life=in_progress/outcome=skipped` | `hold`、`archive`、`restore-skip`；用恢复目标 `not_started` 验证。 | 显示已跳过；无完成／重开按钮；恢复使用原跳过记录，重读未开始与 `outcome=open`。 |
| `on_hold`，`life=on_hold/outcome=open` | `resume`、`archive`、`complete`、`skip`；执行 `resume`。另测 `life=on_hold/outcome=completed` 时显示暂停，操作许可由服务端给出 `reopen`。 | 恢复后一条 Task，开放结果仍为 `open`；已完成变体的 `outcome` 不因暂停展示而丢失。 |
| `archived`，`life=archived/outcome=completed` | 只有 `resume`；执行后 `life=in_progress`。 | 归档过滤及详情显示已归档，无完成、跳过、重开按钮；恢复后仍为完成结果，原 ID 不变。 |

核心操作用真实响应中的 `revision` 与操作 ID；完成／重开从 `completion-options` 取当次上下文。完成交互呈现服务端提供的 Habit 候选、可用性与默认勾选，重开默认保留打卡。专项定向撤销和独立打卡页面按 F3-C 交付。

| 验收项 | 通过标准 |
| --- | --- |
| 共享实体与进度 | 一个 Goal 关联两个长期 Plan，二者共享 Task 且各有不同 Phase，两页的 `task_id` 和状态相同。以仅该 Task 计权的夹具验证完成后两 Plan 各 1/1，Goal 仍 1/1。修改一个 Phase、再解绑一侧，另一 Plan 的边、Phase、进度及 Task 本体均保留；跨 Plan 指定错误 Phase 被拒。 |
| 409 草稿保护 | 两会话编辑同一 Task，第二次用旧 revision 触发真实 409。界面保留未保存的内容，重新读取 revision 及当前数据，用户比较并显式选择后才能重新提交；不自动覆盖。 |
| 来源与未知 | 从 Goal、长期 Plan 到 Task 可回跳正确来源。成功读取指定 Plan 的完整边可确认与该计划无关联；直达／失败仍显示全量关联未知。网络断言未扫全量 Plan 或逐 Plan 反查。Habit 来源只展示真实证据，保持未知分支。 |
| 创建门禁 | 七条路由的创建入口在 `core` 模式不可用，覆盖菜单、空态、快捷入口和详情按钮。网络断言七条创建 POST 和旧救济性创建 POST 均为零，合法状态和关系命令仍可执行。 |
| 双账号与深链 | 至少两个账号。登录后直达 `/tasks/:id` 和 `/goals/:id` 能保留内部目标；切换账号清除敏感读结果、草稿与缓存，跨账号访问不可见，迟到读不污染新会话。 |
| 布局与键盘 | 1440px、375px 均完成浏览、筛选、编辑、关系及命令确认；弹窗焦点可达、关闭返回触发点，详情移动端可返回且无横向溢出。 |
| Node、类型、构建 | `npm test` 原有及新增测试全通过，`npm run type-check` 零错误，`npm run build` 成功。 |
| Playwright 与兼容 | 默认 `legacy` 配置执行 `npm run test:e2e:v14 -- compatibility.spec.ts` 原测试 **6/6**；显式设置 `VITE_LIFEOS_F3_MODE=core` 执行 `npm run test:e2e:v14 -- core-pages.spec.ts` 新增用例全通过。原有 API、快照及错误恢复能力保持。 |
| 跳过与数据安全 | 失败、跳过为 0；确实无法执行单列阻塞及未验证范围，不得判通过。不删除、弱化断言或跳过失败用例。两套浏览器验证均使用 runner 独占 SQLite，记录实际隔离证据。 |

每次交付列明实际命令、每套测试总数／通过／失败／跳过、修改及新增文件、尚未实现项与原因、回滚步骤及 Git 操作前后完整对比。[Task 状态服务](../../backend/app/services/task_v2.py) · [生命周期动作实现](../../backend/app/services/core_api.py) · [v14 隔离数据库夹具](../../frontend/tests/e2e/fixtures/v14_database.py)

## 7. 后端缺失能力和发布门禁

| 优先级与状态 | 能力缺口及影响 | 最小后端补充与前端门禁 |
| --- | --- | --- |
| **P0 · 部分实现，阻塞七条创建的开放** | `POST /api/v2/tasks`、`POST /api/v2/goals`、`POST /api/v2/plans`、`POST /api/v2/arrangements`、`POST /api/v2/task-templates`、`POST /api/v2/goals/{key}/milestones`、`POST /api/v2/plans/{key}/phases` 已注册，均无可靠创建收据。里程碑从 Goal 子集合创建，`POST /api/v2/milestones` 未注册。 | 独立后端任务可复用 F2 §5 的收据框架，子资源签名绑定父 ID。逐条验同键并发首发／重放、原 DTO 与收据头、异载荷 409、过期 410、跨账号隔离和原子回滚。每条在独立验收并另行批准启用前保持关闭。安排同日唯一、模板槽幂等和动作收据均不能替代创建收据。 |
| **P1 · 未实现** | Task 子项、父任务由子项触发待确认、标签读写都缺现行 API。Task 的 `pending_confirmation` 不能视为已有子项交付。 | 独立设计并批准子项持久化、单层关系与父待确认触发，以及标签和实体关联契约。影响 Tasks、Goals、长期 Plan 的完整首期验收。实际支持的主分类保持可用。 |
| **P1 · 部分实现** | Plan 侧 Task 关系可读写，缺 Task→Plan 的完整反查。Habit 来源可从选项、写收据和审计核对，缺供任意 Habit 日来源面板使用的明确聚合读接口。 | 如要求完整反查或来源面板，增加账号范围的分页反查及只读按日来源投影。已有选择器和操作结果可先接，未提供的数据标为未知，不能通过扫 Plan 或扫描打卡推断补齐。完整反查或来源页面若为正式发布所需，应先交付后端查询。 |
| **P2 · 已实现读选与写引用，管理未实现** | Task 分类真实支持 `category_id` 创建、编辑、显式置空及读取；现有分类列表提供选项。自定义分类新增、改名和归档缺路由。设置已实现周首日，其他设置仍按产品范围单独排期。 | 批次 B 可交付已有分类选择及清空。另批准分类管理 API、名称唯一性、归档及错误回归。七条门禁仍适用于相应的创建。 |
| **P2 · 部分实现／待验证** | Goal/Plan 显式 `evaluate` 和提醒字段已实现，未见批量或后台待确认调度。通用审计纠错和完整 v14 月摘要未交付。扩展状态与 D1 写入的生产切换仍需联合验收。 | 使用详情内的手动评估和现有周／月趋势，月历沿兼容视图按需读取，未来批量摘要由服务端提供。先发布读兼容前端，再验证数据能力开关和回退路径。 |

## 8. 验证记录与审批节点

现有 Node 覆盖传输、D1 错误、上海日期、跨日失效、冻结隔离与收据恢复。v14 Playwright 已覆盖三版本 D1、两种视口、按需读取、换号／换标签页及提交后丢响应的命令恢复。F3 仍缺真实页面上的 Goal／Plan／Phase 操作、六态、安排交互、周期、进度贡献、完整回收流程和联合体验证据；按 §6 补端到端用例。[Node 测试](../../frontend/tests/workspace.test.mjs)

F3-A 原始验证包括静态源码核对与内存 OpenAPI。修订轮复核工作区源码、客户端、Store 与现有测试断言，验证范围为文档，仍待 F3-A 审批。F3-B 按 §6 的文件、权限和验收范围另行确认。[审批与维护流程](../context/CONTEXT_MAINTENANCE.md)

| Git 工作区（展开未跟踪文件） | 操作前 | 操作后 |
| --- | --- | --- |
| 分支与 HEAD | `feature/auth` / `e9c3764` | `feature/auth` / `e9c3764` |
| 暂存文件 | 0 | 0 |
| 已跟踪的未暂存修改 | 78 | 78 |
| 未跟踪文件 | 232 | 233，仅新增本计划 |
