# LifeOS V1.0 F1 前端现状审计与 API 映射

审计日期 2026-11-19。F1 报告已交付，待评审。F2–F5 为实施提案，待批准。

## 1. 基线与结论

- 实际分支为 `feature/auth`，HEAD 为 `e9c3764`，暂存区为空。审计以含既有修改与新增文件的工作区为准。后端源码的目标版本为 SQLite v14。真实开发库最近一次核验为 v5，本轮未连接或核验。后端联合验收记录的 276/276 和追加专项 9/9 均为既有隔离验证。[项目状态](../context/PROJECT_STATUS.md) · [第六批联合验收](LIFEOS_V1_BACKEND_INTEGRATION.md)
- 现有前端已经具备账户、业务请求、按会话隔离的 Store、失败核对、桌面和窄屏工作台，以及习惯、旧日程、三态任务、D1 v1 和周起始日的完整旧入口。复用这些基础能力，按实体身份和 API 版本增量接入。
- 当前生产 API 配置只使用旧入口。v14 要求新增目标、长期计划、阶段、六态任务、联动命令、周期、安排、历史投影和回收工作流。直接替换响应类型会同时破坏统一任务列表、总览、月历和旧快照。
- 产品行为以冻结规格和技术设计为准。当前可接范围以实际注册路由、Schema、服务和测试为据。发现的差异保留为实施条件。Goal 导航、Settings 批次和 B1D-001 延期沿用既有决议。[冻结产品规格](../../LifeOS%20产品规格.md) · [兼容设计](../architecture/LifeOS_V1.0_DATA_MODEL_API_COMPATIBILITY_DESIGN.md) · [API 契约](../BACKEND_API_CONTRACT.md) · [路线图](../context/DEVELOPMENT_ROADMAP.md)

## 2. 现有前端架构与功能

### 2.1 页面、组件与数据流

`main.js` 初始化 Pinia、Vue Router、API 会话提供者及任务 Store。`App.vue` 和 `AppLayout.vue` 提供 Ant Design Vue 配置、页头、侧栏和路由出口。业务页懒加载，导航从工作区路由配置派生，未知路径回总览。共用弹窗、卡片、表单外壳、徽标、进度、空态、读取故障和写入恢复提示可以复用。[应用入口](../../frontend/src/main.js) · [路由](../../frontend/src/router/index.ts) · [布局](../../frontend/src/layouts/AppLayout.vue) · [通用组件](../../frontend/src/components/common/)

| 入口 | 已实现的工作区行为 | V1.0 接入差距 |
| --- | --- | --- |
| `/login`、`/register` | 访客路由共用 `LoginView` 和 `AuthDialog`。注册、登录、表单校验、提交锁、浏览器密码管理与自动登录。 | 新私有详情路由需纳入安全回跳匹配。 |
| `/dashboard` | 欢迎区、工作日切换、Habit／旧日程／到期 Task 卡片及快捷写入、混合完成率。Daily Brief 单独加载与降级。 | 改用日投影，分列计划执行、到期、实际完成和 Habit，增加长期计划摘要。 |
| `/habits` | 规则预约及管理、暂停和归档恢复、日打卡与取消、历史补记及时间审计、七日图表、周目标分段和旧日程关联。 | 长期 Plan／Phase、直接 Goal 和 Task 关系、来源状态及联动影响需接入。 |
| `/plans` | `PlansView` 和 `PlanFormCard` 管理旧每日条目。按工作日读取，支持标题和时间、清空时间、独立勾选及删除。 | 保留旧日程区，新增 Task 安排。长期 Plan／Phase 使用独立资源。 |
| `/tasks` | `TaskList`、`TaskFormCard` 提供三态筛选、按截止日分组、优先级、逾期提示、增改删和快速勾选。 | 六态、日期拆分、详情与关系、动作收据、周期入口、影响预览。 |
| `/history` | `MonthCalendar` 按偏好排布星期，`DayDetailPanel` 可看实时及 D1 v1 冻结详情。可补存非未来日期，重复或失败后读回核对。 | v2 日历史、v1/v2/v3 分版阅读、事件筛选、进度采样与未知知识状态。 |
| `/settings` | 真实账号摘要、按账号持久化周一／周日起始、保存核对和退出确认。 | 数据管理仅有现有边界，回收站入口待定。 |
| 其余规格模块 | 工作区没有 Goal、长期 Plan、周期或回收站路由，也没有独立健康、成长、分析页面。 | 健康、成长及完整 Analytics 需各自的路线和契约，本次 F2–F5 提案只映射已提供的 v14 核心能力。 |

页面证据见[视图目录](../../frontend/src/views/)和[组件目录](../../frontend/src/components/)。

### 2.2 Store、Composables、类型与客户端

| 层 | 当前职责与可复用资产 |
| --- | --- |
| 应用与 Auth | `app.ts` 保存侧栏与工作日期。路由守卫等待 Auth 恢复，登录回跳只接受工作台静态路径白名单。Access JWT 在内存，支持的浏览器通过 HttpOnly Refresh Cookie 恢复，用 Web Locks／BroadcastChannel 协调。缺相应能力时用短时内存会话。Bearer challenge 可续期并重发一次，临时续期失败保留会话。页面限制入口，后端负责认证、归属和授权。 |
| 业务 Store | `tasks.ts` 启动时加载三态任务，`habits.ts` 与 `plans.ts` 按月等维度缓存。三者通过会话代次、写锁及 `businessCacheSync.ts` 防迟到回写并支持同账号跨标签页或焦点刷新。`historySnapshots.ts` 按会话及日期缓存。`preferences.ts` 仅使用服务器已确认的偏好。 |
| 写入 | `sessionWriteLock.ts` 和 `createIntent.ts` 区分普通写不确定和旧创建意图。普通写通过 GET 核对，旧 Habits／Plans／Tasks 创建使用原 `Idempotency-Key` 与收据，在原意图下恢复。保留现有失败、锁定、重试和切号处理模式，新命令按各自收据契约接入。 |
| Composables | `useDailyRecord.ts` 聚合 Habit 服务器日统计、旧日程 `done` 和按 `due` 筛的三态任务，混合分子分母供 Dashboard／History 使用。`useHabitRead.ts` 按查询键、会话和缓存代次读取局部投影。`useWriteFeedback.ts` 共享写交互，`useDailyBrief.ts` 使用简报服务时钟、独立生命周期和手动重试。 |
| TypeScript | `types/index.ts` 混有表单、线格式及显示模型。旧 `Task` 将 `due/note` 归一为可选字段，`TaskResource` 使用显式 null。旧 `PlanItem` 是 `id/date/title/time?/done`。旧 `DailyRecord` 聚合三组数据，`HistorySnapshot` 固定 `schema_version: 1`。Habit 已有规则、日审计、周分段和可空完成率类型。 |
| API Client | `config/api.ts` 使用编码路径和同源 `/api`，由 Vite 代理到 FastAPI。 `utils/apiClient.ts` 统一 Bearer、超时、状态码、204、运行时 DTO 校验及旧写入核对。当前 `ApiError` 保留状态和消息，错误正文只取字符串 `detail`。 |
| 日期 | `date.ts` 有日历日期校验、日期运算和上海工具。但 `todayString()` 仍取设备日，驱动初始工作日、回到今天、月历今天及逾期默认值。Habit 补记上限、规则日期和快照保存资格使用上海日，部分事件时间也已按上海展示。 |

实现见[Store 目录](../../frontend/src/stores/) · [Composables](../../frontend/src/composables/) · [类型](../../frontend/src/types/index.ts) · [请求层](../../frontend/src/utils/apiClient.ts) · [API 路径](../../frontend/src/config/api.ts) · [日期工具](../../frontend/src/utils/date.ts) · [回跳守卫](../../frontend/src/router/workspaceGuard.ts)。

### 2.3 Mock、降级和测试数据

| 文件或位置 | 实际用途 |
| --- | --- |
| `src/data/mock.ts` | 导出旧 Habit／Plan／Task 构造器，源码与测试未发现消费者。旧原型遗留，列为废弃候选。 |
| `src/data/dailyBriefMock.ts` | 仅由 `tests/ui/daily-brief.spec.ts` 导入，构造独立 UI 测试的路由拦截响应。 |
| `src/data/dailyBriefFallback.ts` | `DailyBriefCard.vue` 运行时使用的本地笑话，未就绪或失败的局部降级。保留明确的降级语义。 |
| `stores/app.ts` 的 `setWeekStartsOn` | 开发日志包含 mock 字样，旧 Node 测试使用。线上 Settings 和 History 真正消费者使用 `preferences.ts`。 |
| `tests/workspace.test.mjs`、Playwright | 前者用模拟 fetch、认证响应与浏览器存储测试 Store 和 DTO。浏览器既有隔离 SQLite 夹具、真实 HTTP，也用响应拦截验证故障和畸形内容。 |

证据见[数据目录](../../frontend/src/data/) · [独立简报 UI 测试](../../frontend/tests/ui/daily-brief.spec.ts) · [Node 测试](../../frontend/tests/workspace.test.mjs) · [浏览器测试说明](../../frontend/docs/E2E_TESTING.md)。

## 3. 当前 v14 API 映射

表中 `/v2`、`/v3` 和未带版本的路径均省略统一 `/api` 前缀。GET 和写入按账号归属。旧线格式保留独立解析器，新增 DTO 以工作区注册路径及 Schema 为准。[路由总表](../../backend/app/routers/api.py)

| 资源 | v14 已注册的接口与关键契约 | 前端现状与接入 |
| --- | --- | --- |
| Goal／Milestone | `GET/POST /v2/goals`，`GET/PATCH /v2/goals/{g}`，`GET/POST /v2/goals/{g}/milestones`，`GET/PATCH /v2/milestones/{m}`。各自 `POST …/actions`，里程碑独立 `confirm/reopen`。Goal 关联 `…/{plans,tasks,habits}`、Milestone 关联 `…/plans` 可 GET、按目标 ID PUT/DELETE。 | 零接入。新增目标清单／详情、里程碑、关系选择和独立确认。Goal 仅需名称创建。分别显示 life、confirmation、needs_review、提醒与可用动作。 [核心路由](../../backend/app/routers/core_api.py) · [关系路由](../../backend/app/routers/history_records.py) |
| 长期 Plan／Phase | `GET/POST /v2/plans`；`GET/PATCH /v2/plans/{p}`；`GET/POST /v2/plans/{p}/phases`；`GET/PATCH /v2/phases/{f}`；生命周期 `POST …/actions`。Plan 创建必填名称、类型和起日，启用阶段时原子创建默认阶段。`…/tasks`、`…/habits` GET，按目标 ID PUT/DELETE。 | `/plans` 前端只接旧 `/api/plans`。长期对象建独立 Store 和详情，按边维护 `phase_id`，变更已有阶段用 `expected_phase_id`，null 表示直接归属。关联和解除只影响指定的边。 [核心 Schema](../../backend/app/schemas/core_api.py) · [关系路由](../../backend/app/routers/history_records.py) · [PlanHabit 路由](../../backend/app/routers/habit_linkage.py) |
| Task | `GET/POST /v2/tasks`、`GET/PATCH /v2/tasks/{t}`，`GET …/completion-options` 和 `POST …/actions`。列表按 `status/due/scheduled_date`、`limit/offset`，默认排除归档。PATCH 单独处理字段，用 `expected_revision`。动作带 UUID v4 `operation_id`，可通过 `GET /v2/operations/{id}` 查收据。 | 旧 Store 全量列表、三态 PATCH。新 DTO 含 `life/outcome/status/revision`、可空执行和截止日、描述、分类、完成时间和值是否已知。用服务端可执行动作联动列表、详情、总览、Plan 和 Goal。 [Task 路由](../../backend/app/routers/task_v2.py) · [Task Schema](../../backend/app/schemas/task_v2.py) · [动作 Schema](../../backend/app/schemas/habit_linkage.py) |
| Daily Plan／Arrangement | `GET /v2/daily-plan?date=…&view=pending\|all` 用 Task ID 合并计划日和当日安排，带 `sources/arrangement_id/time/pending` 和独立 `legacy_plans`。安排 `GET/POST /v2/arrangements`、`GET/PATCH/DELETE /v2/arrangements/{a}`。POST 用 `task_id/arrangement_date/time`，PATCH 用 revision。 | 没有安排。复用原日程页面外壳，展示独立旧日程及共享任务安排。安排的日期、时间和删除只作用于 Arrangement，完成命令作用于 Task。 [日计划实现](../../backend/app/services/task_v2.py) · [安排及关系](../../backend/app/routers/history_records.py) |
| Habit | 现已接旧 `/habits` 列表／CRUD、`/checkins`、`/stats`、`/weekly-progress`、规则和归档恢复、旧 `/habits/{h}/plans`。v14 新增 `/v2/plans/{p}/habits`、`/v2/goals/{g}/habits`、`/v2/tasks/{t}/habits` 读取及按目标写边，`PUT /v2/habits/{h}/checkins/{day}` 用操作 ID 返回来源结果。 | 保留规则、统计、旧关系与日历史组件，新增长期关联和来源视图。关联由各父资源路径维护，现有 Habit 页关联列表仅能表达旧日程。 [Habit 路由](../../backend/app/routers/habits.py) · [联动路由](../../backend/app/routers/habit_linkage.py) |
| Task Template／Occurrence | `GET/POST /v2/task-templates`、`GET/PATCH/DELETE …/{template_id}`、`GET/POST …/{template_id}/occurrences`。读取不触发生成，POST 显式生成，后台按上海业务日生成。编辑回复实际修改和保留的 Task ID 与计数。 | 零接入。建模板清单、频率表单、编辑范围与结果，实例复用 Task 详情和动作。Occurrence 的 `task_id` 是统一执行 ID。通用 Task DTO 当前没有模板和槽位字段，从模板实例投影取得这些信息。 [周期路由](../../backend/app/routers/recurrence.py) · [周期 Schema](../../backend/app/schemas/recurrence.py) · [实例映射](../../backend/app/services/recurring_tasks.py) |
| 实时 History／Audit／进度 | `GET /v2/daily-summary?date=…`；`GET /v2/history/events` 用起止业务日、可选类型、游标；`GET /v2/{goals,plans}/{id}/progress`；`GET/POST …/progress-snapshots`，趋势支持 day/week/month。 | 现有月历与日详情复用，换成服务端统计。新增事件筛选、读游标、审计详情和进度贡献／采样页。识别 `unknown/observed/recorded`，当前进度与历史采样各自缓存。 [历史路由](../../backend/app/routers/history_records.py) · [历史 DTO](../../backend/app/schemas/history_v14.py) |
| D1 快照 | `GET {prefix}/history/snapshots/{date}`、`POST {prefix}/history/snapshots`，prefix 为空、`/v2` 或 `/v3`。POST 只传日期，账号与日期跨版本唯一。 | 只接空前缀。新客户端优先 GET v3，按响应 `schema_version` 解码；新建走 v3。实时失败时仍能读已存快照。 [快照路由](../../backend/app/routers/history.py) · [版本服务](../../backend/app/services/history_snapshots.py) |
| Recycle Bin | `GET /v2/recycle-bin`、`GET /v2/{kind}/{id}/delete-impact`、`DELETE /v2/{kind}/{id}`、`POST /v2/recycle-bin/{kind}/{id}/restore` 或 `…/purge`。软删和恢复成功 204，回收返回收据。 | 旧 Tasks／Plans 删除只有确认与列表移除，Habits 删除限草稿。缺影响查询、恢复、回收、保留期与引用解释。 [回收路由](../../backend/app/routers/recycle_bin.py) · [回收服务](../../backend/app/services/recycle_bin.py) |
| Settings／Auth／Daily Brief | `GET/PATCH /me/preferences` 使用 `week_start` 0/1 和 `updated_at`。Auth 沿用 `/auth/{login,register,me,refresh,logout}`；Daily Brief 沿用 `GET /daily-brief`、`POST /daily-brief/retry`。 `GET /v2/categories` 仅列可选分类。 | 旧接口已接，保留周起始仅影响 History 月历。主题、日期格式、密码修改、数据导出与备份恢复等暂无这批对应 UI／契约。分类只按可选读接口接入。 [偏好路由](../../backend/app/routers/preferences.py) · [认证路由](../../backend/app/routers/auth.py) · [简报路由](../../backend/app/routers/daily_brief.py) |

核心列表需要处理默认 50、最大 100 的页大小和稳定排序。Goal／Plan／Phase 通过 `life=archived` 读取归档，Task 请求 `status=archived`。Goal、Plan、Phase 的 GET 只派生资格；`evaluate` 写待确认，`confirm` 由用户触发。进度用服务端贡献明细，On Hold 计分母，Skipped／Archived 排除；Goal 按 Task ID 去重，独立 Milestone 和用户确认的空 Plan 按冻结规则计权，Habit 为参考。分母为空给出无可统计项。[联合测试](../../backend/tests/test_v2_integration.py) · [进度服务](../../backend/app/services/progress_history.py)

## 4. 兼容风险与当前差异

| 优先级 | 风险与今后验收规则 |
| --- | --- |
| P0 · 旧 Task 409 | `readTask` 只接受 `todo/doing/done`。后端对活动集合中任何无法投影为三态的 Task 整表返回 409。旧 PATCH 首次完成遇到当日可联动 Habit 也会 409。当前保留旧数组，但读取失败会阻塞依赖该列表的聚合；写入 409 经通用核对路径可能丢失升级语义。需要独立升级状态，旧缓存可提示过时，防误写和假零值。切换前保持旧客户端可表达的数据与动作，验证入口提示；已有扩展数据时回退旧包仍会遇到 409。 [旧任务路由](../../backend/app/routers/tasks.py) · [旧三态投影](../../backend/app/models/task.py) |
| P0 · 六态与完成联动 | 展示 `not_started / in_progress / completed / skipped / on_hold / archived`，另保留 `life/outcome` 和 `pending_confirmation`。根据 `available_actions` 提供 start／hold／archive／resume、complete／reopen、skip／restore-skip。完成前读取候选、服务端业务日及 revision，默认勾选合资格 Habit，可逐项取消。重开以 `target_completion_id` 指向当前事件或迁移基线，默认空 `undo_habit_ids` 保留打卡，显式选择只释放本次来源。用收据展示 generated／supported／reverted／retained；Habit 页独立取消后 Task 保持完成。 [联动服务](../../backend/app/services/habit_linkage.py) · [动作 DTO](../../backend/app/schemas/habit_linkage.py) |
| P0 · 身份与统计 | 旧每日 Plan、长期 Plan、Arrangement 各有 ID。Task 统一按 Task ID 归一，每个 Plan 关联边自己持有 Phase；跨 Plan 的 Phase 非法。Scheduled Date 和 Due Date 可各自清空，Arrangement Date 属安排，Completed At 是实际 UTC 事件时间，迁入 done 可能未知。用 `daily-plan` 驱动执行清单，`daily-summary` 驱动统计。只到期不入计划分母，提前完成的未来安排保留，迟到完成不回写过去计划率。同日 Scheduled＋Arrangement 去重，跨日保留安排 ID。 [任务投影](../../backend/app/services/task_v2.py) · [实时日历史](../../backend/app/services/daily_history.py) |
| P0 · D1 406 与真实重复 409 | v1 GET 对可用投影返回冻结 v1；无兼容投影返回 406。v2 GET 可读 v1/v2，读 v3 时返回保存时的 v2 投影；v3 GET 读实际 v1/v2/v3。v2 冻结任务日期及结果投影，v3 增 `daily_history/task_paths/path_knowledge`。不得按当日实时资源重算旧正文。旧 Store 对首次保存 406 走结果核对，GET 404 后会允许重试。需把 406 作为确定的版本不兼容，409 仅在 D1 重复语义下查回原快照，超时／损坏响应保留提交未确认状态。新建是否可用按日期和快照状态判断，解开当前对旧三态实时加载成功的耦合。 [快照 Schema](../../backend/app/schemas/history_snapshot.py) · [前端 Store](../../frontend/src/stores/historySnapshots.ts) |
| P0 · 冲突、未知写入与幂等 | 现有公共传输只读取字符串 detail。v2 联动 422 可能含 `message/habit_results`，回收 409 可含 `blockers/references`。需区分升级、版本／状态／安排／引用冲突、重复快照、校验失败及未知提交，保留草稿并按资源查询最新版本。命令失败后先查 `operations/{id}`，重发时同 ID 同 payload。普通 PATCH、关系、软删和恢复依各自读取核对。旧创建 24 小时协议和 409/410 继续沿用；已核对的 v2 Task、核心实体、安排、模板创建路由未接入该协议，不能直接套用自动重发，相同字段也不足以确认是哪次创建。401 续期和 503／断网分开，404 仅在明确资源语义下呈现缺失。 [客户端传输](../../frontend/src/utils/apiClient.ts) · [操作收据路由](../../backend/app/routers/habit_linkage.py) · [API 契约](../BACKEND_API_CONTRACT.md) |
| P1 · 上海日期 | 日历日保持 `YYYY-MM-DD`，事件时间按上海显示。现有设备日与上海日混用，跨午夜时 `isToday` 和表单默认值也缺统一响应式时钟。新 v2 流程传明确上海业务日，遵循 B1D-001 已批准的旧入口延期范围。跨上海午夜、跨周、浏览器非上海时区和迁移未知时间列入预期用例；扩大旧入口修复范围须确认。周起始偏好继续仅作用于月历。 [日期工具](../../frontend/src/utils/date.ts) · [路线图](../context/DEVELOPMENT_ROADMAP.md) |
| P1 · 周期写入范围 | 四频率 `daily/weekly/monthly/yearly`。按模板及槽位识别，同一实例作为统一 Task 完成；基于服务端的原锚点、短月月底、非闰年 2/28、暂停后不补发。三种 scope 中 `current` 用边界 Task ID，接入时带 `expected_task_revision`，并保留实例覆盖；批量只修改未来、未开始、无覆盖的匹配实例。页面刷新不触发 POST。模板和实例版本分别校验。Occurrence 投影的时间字段与 Task 详情格式不同，见下一节。 [周期 Schema](../../backend/app/schemas/recurrence.py) · [周期实现](../../backend/app/services/recurring_tasks.py) |
| P1 · 删除、恢复和最终回收 | 先查询影响及引用，区分归档、软删、恢复、最终回收。长期 Plan 有引用时须先归档，Habit 软删仍限满足条件的草稿。用后端 `can_soft_delete/can_restore/can_purge/eligible_at`；满 30 天仍可能被引用阻塞。恢复同 ID，注意安排同日竞争和旧日程关联恢复条件。回收走独立确认、revision 与操作收据，无自动或批量物理回收。历史和快照按独立证据展示。 [回收服务](../../backend/app/services/recycle_bin.py) |
| P1 · 缓存连锁 | 现有同账号跨标签页同步按模块工作。共享 Task 动作后需失效相关任务列表、Plan／Goal 关系与当前进度、Habit 日期统计、安排及实时 History；跨日改期需覆盖原日与新日。已确认快照保留原内容，会话切换仍清理私人缓存。月历现有月级缓存不能简单改为 28–31 个并发日请求，先按需加载并单独评审月级读取策略，避免回到浏览器猜算历史。 [业务缓存同步](../../frontend/src/stores/businessCacheSync.ts) · [旧日记录聚合](../../frontend/src/composables/useDailyRecord.ts) |

### 4.1 产品、设计与当前接口交付边界

- 冻结规格要求 Task 一层子项及其父任务待确认、扁平标签、共享分类等。v14 第六批明确未交付 Task 子项、标签关系、自定义分类写入、通用审计纠错和后台待确认调度；分类当前仅 GET，正文中出现的 `/tasks/{id}/steps` 或标签写路由属于目标设计。前端可以接入明确用户动作和现有纠错命令。删除向导中的多对象逐项处理应基于独立授权命令设计，现有端点没有批量回收或级联删除协议。[目标设计](../architecture/LifeOS_V1.0_DATA_MODEL_API_COMPATIBILITY_DESIGN.md) · [联合验收边界](LIFEOS_V1_BACKEND_INTEGRATION.md)
- `/v2/tasks/{id}` 的 `completed_at` 是带时区的时间戳；Occurrence GET 中 `completed_at/deleted_at` 和回收查询 `deleted_at` 直接使用存储的 UTC epoch 微秒整数。秒、毫秒和微秒不可混解析。`eligible_at` 是上海时区时间。D1 的 schema_version、公式版本和 SQLite 版本分别判断。[Task 投影](../../backend/app/services/task_v2.py) · [实例投影](../../backend/app/services/recurring_tasks.py) · [回收查询](../../backend/app/services/recycle_bin.py)
- 旧日程仍有原 ID、勾选及 Habit 边。旧 Plan 兼容接口删除对外保持 204，内部改为软删；旧 Habit–日程关系与长期 PlanHabit 保持独立。历史对账基线记录 49 条旧日程、2 条独立 Task、0 条推断边，属于冻结对账样本，本轮未作实时库计数。B1-D 的旧日程归档缺口与 v14 长期 Plan 的归档接口对应不同资源。[兼容设计](../architecture/LifeOS_V1.0_DATA_MODEL_API_COMPATIBILITY_DESIGN.md) · [项目路线图](../context/DEVELOPMENT_ROADMAP.md)
- 现有日历史接口逐日查询，现有事件路由按区间返回审计事件。历史迁移观察点只证明当时可观察状态，不能还原完整过去。月历聚合与编辑审计覆盖先按已注册接口做原型、检查吞吐与覆盖，再决定是否需要独立的接口议题。[实时日历史](../../backend/app/services/daily_history.py) · [事件路由](../../backend/app/routers/history_records.py)

## 5. 文件级实施清单

路径除测试和文档行外均相对 `frontend/src/`。以下文件名为实施提案，随 F2 技术设计复核；既有文件本轮均未改。优先复用组件原有交互、真实旧协议和验证资产。

| 分类 | 路径 | 建议处理 |
| --- | --- | --- |
| 保留 | `App.vue`、`main.js`、`layouts/AppLayout.vue`、`components/layout/AppHeader.vue`、`components/layout/AuthDialog.vue`、`views/LoginView.vue` | 延用应用初始化、会话入口、页头及工作台外壳。 |
| 保留 | `stores/auth.ts`、`utils/authApi.ts`、`utils/authCoordinator.ts`、`stores/preferences.ts`、`views/SettingsView.vue` | 保留认证和 D2。若后续批准把回收站放进 Settings，仅调整其入口。 |
| 保留 | `components/common/BaseModal.vue`、`BaseBadge.vue`、`BaseProgress.vue`、`SectionCard.vue`、`EditorFormCard.vue`、`EmptyState.vue`、`DataLoadNotice.vue`、`WriteRecoveryNotice.vue` | 复用表单、确认、读错和写恢复外壳。 |
| 保留 | `components/plans/PlanFormCard.vue`、`stores/plans.ts`、`components/habits/HabitFormCard.vue`、`HabitDayDetails.vue`、`HabitWeekChart.vue`、`HabitWeeklyProgress.vue` | 保留旧日程与 B1 Habit 组件及数据通道，新增关系在独立界面扩展。 |
| 保留 | `composables/useHabitRead.ts`、`useWriteFeedback.ts`、`useDailyBrief.ts`、`utils/dailyBriefResponse.ts`、`components/dashboard/DailyBriefCard.vue`、`data/dailyBriefFallback.ts` | 延用会话安全的查询和交互模式与简报局部降级。 |
| 修改 | `config/api.ts`、`utils/apiClient.ts`、`types/index.ts`、`stores/index.ts` | 增加版本化通道及结构化错误，旧 DTO 原地兼容。增量导出新 Store。 |
| 修改 | `stores/sessionWriteLock.ts`、`stores/businessCacheSync.ts`、`utils/date.ts`、`stores/app.ts`、`components/common/DateSwitcher.vue` | 复用会话代次和写恢复，增加跨域失效和新业务日入口。旧日期消费者的扩大改动按已获批范围。 |
| 修改 | `views/TasksView.vue`、`components/tasks/TaskFormCard.vue`、`TaskList.vue`、`stores/tasks.ts`、`utils/tasks.ts`、`data/taskLabels.ts` | 接六态和共享 Task 缓存，增加 Scheduled／Due／实际完成和生命周期动作，提取可在计划、总览复用的任务交互。 |
| 修改 | `router/index.ts`、`router/workspaceGuard.ts`、`components/layout/AppSidebar.vue` | 按批准的入口接私有详情路由、导航及参数化安全回跳，验收游客、已登录、未知路径和侧栏响应式。 |
| 修改 | `views/PlansView.vue`、`views/HabitsView.vue`、`components/habits/HabitManagement.vue`、`stores/habits.ts` | 复用旧日程与习惯管理布局，接独立安排、长期关系和来源核对。 |
| 修改 | `views/DashboardView.vue`、`components/dashboard/TaskSummary.vue`、`PlanSummary.vue`、`composables/useDailyRecord.ts`、`utils/stats.ts` | 改实时数据入口，旧计算仅保留旧投影所需口径。计划任务、到期、实际完成和 Habit 分项展示。 |
| 修改 | `views/HistoryView.vue`、`stores/historySnapshots.ts`、`components/history/DayDetailPanel.vue`、`MonthCalendar.vue` | 快照分版，实时读后端，加载、未知、空和零分别显示。 |
| 新增 | `types/taskV2.ts`、`types/planning.ts`、`types/historyV14.ts`、`types/recurrence.ts`、`types/recycleBin.ts`、`utils/taskV2Api.ts`、`utils/planningApi.ts`、`utils/historyV14Api.ts`、`utils/recurrenceApi.ts`、`utils/recycleBinApi.ts` | v2/v3 DTO、运行时解码、操作收据、安排、关系、统计和回收读写；复用现有传输与错误底座。 |
| 新增 | `views/GoalsView.vue`、`GoalDetailView.vue`、`ProjectPlansView.vue`、`ProjectPlanDetailView.vue`、`TaskDetailView.vue`、`stores/goals.ts`、`stores/projectPlans.ts` | Goal 和长期 Plan 清单与详情、里程碑和阶段管理。Goal 是否独立导航列为审批项，先按视图职责规划。 |
| 新增 | `components/goals/GoalForm.vue`、`MilestoneEditor.vue`、`components/plans/ProjectPlanForm.vue`、`PhaseEditor.vue`、`PlanRelationEditor.vue`、`components/tasks/TaskCompletionDialog.vue`、`TaskReopenDialog.vue`、`components/plans/ArrangementEditor.vue`、`stores/arrangements.ts` | 编辑、关联、确认和移除按现有通用组件组合，阶段选择器以选定 Plan 限定，共享同一 Task 动作路径。 |
| 新增 | `views/TaskTemplatesView.vue`、`components/tasks/TaskTemplateForm.vue`、`OccurrenceEditScopeDialog.vue`、`stores/taskTemplates.ts` | 模板与实例列表、周期预览、编辑范围、保护说明及修改结果。 |
| 新增 | `stores/liveHistory.ts`、`components/history/SnapshotDetail.vue`、`AuditTimeline.vue`、`ProgressHistory.vue`、`views/RecycleBinView.vue`、`stores/recycleBin.ts`、`components/common/DeleteImpactDialog.vue`、`components/recycle/PurgeDialog.vue` | v1/v2/v3 版本展示、日历史、审计和采样，以及删除影响、恢复、最终回收。 |
| 修改／新增 | `frontend/tests/workspace.test.mjs`、`frontend/playwright.config.ts`、`frontend/playwright.b1d.config.ts`、`frontend/tests/e2e/fixtures/database.py`、`b1d_server.py`、`b1d_database.py`、`frontend/tests/e2e/functional/`、`frontend/docs/E2E_TESTING.md` | 明确旧基线和 v14 夹具选择，可新增独立 v14 夹具和核心流程用例，保留已有记录与快照兼容测试。 |
| 废弃候选 | `data/mock.ts`、`stores/app.ts` 内仅旧测试使用的 `weekStartsOn/setWeekStartsOn` | 核对消费者后下线原型入口。文件删除单独确认。 |
| 废弃候选 | `stores/tasks.ts` 的生产三态 toggle 和仅按 due 聚合，`useDailyRecord.ts` 的旧混合实时完成率 | v2 日投影切换通过后退出生产实时路径。旧 API 兼容解码、D1 v1 计算验证和原始用例继续保留。 |

## 6. F1 到 F5 实施计划

建议依赖顺序为 **F1 审计 → F2 兼容底座 → F3 核心执行 → F4 扩展与历史 → F5 联合验收及发布评估**。F3、F4 各自按闭环分段验证。按项目流程分别确认设计和实施批次，后续仅执行已批准的阶段。[上下文维护流程](../context/CONTEXT_MAINTENANCE.md)

| 阶段 | 实施单元 | 验收与停止条件 |
| --- | --- | --- |
| **F1 · 审计** | 核对工作区、冻结规格、实际 v14 路由、现有 UI 与测试。提交本报告和待确认边界。 | 本报告覆盖映射、冲突、文件清单、测试证据；停在评审。 |
| **F2 · 契约与验证底座** | 先确认 v14 DTO、分版、结构化错误、条件写、三个 ID 族、上海业务日入口与缓存失效。保留旧会话和旧写恢复，新增 v2 命令收据模式。适配 v14 独立 Playwright 夹具、固定时间和单 worker。优先完成旧 Task 409 与 D1 406 升级提示、快照 v3 读 v1/v2/v3 的保护。 | Node 运行时边界覆盖 200/201/204、401、404、406、409、410、422、503、畸形和未知提交。隔离 v14 重跑关键旧路径和 D1 三版本，切号和跨标签页无污染。F2 验收前保持旧业务写入口可辨识。 |
| **F3 · 核心任务与规划** | 先接六态 Task、筛选分页、独立日期、详情、完成／重开与 Habit 来源；再接长期 Plan／Phase、Goal／Milestone、关联、确认及进度；接 Arrangement 至现有每日计划，再切 Dashboard 实时投影。Long Plan 与旧日程提供各自入口，Goal 导航由审批确定。 | 隔离 E2E 覆盖六态与可用动作，一个 Task 两 Plan 不同 Phase，两处状态同步、单边改阶段和解绑，Goal 去重；提前与迟到完成、同日双来源、跨日安排、重开默认保留与定向撤销。验收失败保留旧入口并查明原因。 |
| **F4 · 周期、History 和回收** | 接 Template／Occurrence 三种编辑范围；实现日详情、月历、D1 v3 保存及 v1/v2/v3 冻结阅读、事件和进度趋势；接删除影响、恢复和显式回收，按批准接 Settings 或其他入口。 | 证明月末／闰年／暂停恢复、实例并发及完成保护。验证覆盖前未知、跨日统计、冻结不随改名／改期／回收变化；保留期与引用 409、原 ID 恢复、同日竞争和回收重放。 |
| **F5 · 集成与发布门禁** | 在隔离 v14 跑 Node／type-check／build、Chromium 项目回归与 375px、768px、1440px 键盘和焦点验收；按联合用例 A–E 做浏览器到 API 的验证。记录未交付契约、人工验收、视觉候选批准和部署边界。 | 分别记录结果和缺口。先验证兼容前端及升级提示，再允许新增写能力。制定旧包回退、已有扩展状态及既有快照访问策略。真实库升级、备份、生产部署和视觉基准批准独立授权。 |

F2 审批需要决定 Goal 的入口、回收站位置、v2 创建结果不明时的可接受交互、月历数据读取策略及旧入口时区适配范围。Task 子项和标签等契约待补齐后另行安排。完成 F5 核心流程也须保留这些首期差距的验收状态。

## 7. 本轮验证与证据等级

| 检查 | 结果 |
| --- | --- |
| 静态核对 | 检查实际工作区路由、请求、Store、组件、各版本 DTO、有关后端服务及测试。基线使用工作区源码，HEAD 仅作为版本锚点。 |
| `cd frontend` 后 `npm run type-check` | 通过，退出 0。 |
| `cd frontend` 后 `npm test` | 通过，52/52，失败和跳过均为 0。Node v22.11.0，npm 10.9.0。测试使用系统临时目录和模拟 fetch。 |
| 浏览器夹具核对 | 现有测试覆盖登录和会话、业务 CRUD、并发／故障恢复、D1 v1、Settings、Habit B1、简报、窄屏及视觉候选。当前标准夹具调用工作区 `migrate(engine)` 后仍硬验 v9 文件头和 `PRAGMA user_version`；B1-D 专用服务器也指定 v9。这是静态发现的联调前置缺口。 |
| 构建、真实 HTTP、Playwright、后端联测 | 本轮未运行。构建会写产物，浏览器和后端隔离运行会建库或执行迁移。本轮仅引用已记录的后端联合验收和旧前端回归。 |

证据见[标准夹具](../../frontend/tests/e2e/fixtures/database.py) · [B1-D 服务器](../../frontend/tests/e2e/fixtures/b1d_server.py) · [Playwright 配置](../../frontend/playwright.config.ts) · [测试目录](../../frontend/tests/e2e/) · [后端版本检查](../../backend/app/db/migrations.py)。

F1 的实施证据和状态记录在本报告。工作区既有代码、规格、状态台账、数据库和 Git 暂存区保留。F2 待审核批准。
