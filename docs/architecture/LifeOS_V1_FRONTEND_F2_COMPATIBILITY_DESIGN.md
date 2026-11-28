# LifeOS V1.0 F2 兼容底座技术设计

审计日期 2026-11-19。F1 已通过审核，F2-A 设计待审批，F2-B 尚未启动。基线为 `feature/auth`、HEAD `e9c3764` 的实际工作区，含既有未提交代码。当前后端源码要求 SQLite v14，本轮以静态核验为证据。

## 1. 范围与冻结边界

F2-B 交付版本化客户端、错误和恢复流程、D1 兼容读写、上海业务日入口、缓存失效和隔离测试底座。六态任务、Goal／Plan、安排及回收等完整页面沿 F1 的 F3–F5 实施。F2-B 先为现有页面接入必要的兼容能力，新增领域客户端按契约验证。创建收据补充是单独审批的后端依赖。

遵循冻结的三类计划身份、Task 去重、计划执行／截止／实际完成分离、Habit 定向撤销、历史冻结、至少 30 天保留及主动回收、周期槽保护。产品规则由冻结规格定义，当前线协议以 Router、Schema 和 Service 为据。 [F1 审计](../audits/LIFEOS_V1_FRONTEND_AUDIT.md) · [产品规格](../../LifeOS%20产品规格.md) · [兼容设计](LifeOS_V1.0_DATA_MODEL_API_COMPATIBILITY_DESIGN.md) · [API 契约](../BACKEND_API_CONTRACT.md) · [路线图](../context/DEVELOPMENT_ROADMAP.md)

## 2. 实际接口与线格式

### 2.1 传输与旧入口

下文路径均相对 `/api`。私有业务使用当前会话 Bearer，账号由服务器确定。浏览器沿用同源代理与 Refresh Cookie。客户端按端点声明接受成功码、响应头和正文，204 要求空响应。以下 `?` 指可省略，`null` 指显式空。日期为有效 `YYYY-MM-DD`，事件时间与存储微秒按 DTO 区分。

| 实际入口 | 请求及成功响应 | F2-B 边界 |
| --- | --- | --- |
| `POST /auth/login`、`/auth/register`、`/auth/refresh`、`/auth/logout`，`GET /auth/me` | 登录用 username/password，可选 cookie_session/remember_me，200 返回 access_token/token_type/user。注册用 username/nickname/password/confirm_password，201 返回用户。refresh 用 Cookie，200 返回会话授予值。refresh/logout 可带 session_id，logout 也可带 Bearer 退出凭据，成功 204。me 200；用户为 id/username/nickname。 | 沿用会话、挑战和跨标签页协调。保留 X-LifeOS-Session 与 X-LifeOS-Logout 的专用语义。 |
| `GET/POST /tasks`、`PATCH/DELETE /tasks/{id}` | GET 返回数组。POST 必填 title，priority 默认 medium、status 默认 todo，due/note 可空。PATCH 至少一项，due/note 可清空，title/priority/status 不可空。200/201 返回 id/title/priority/status/due/note/created_at/updated_at，status 为 todo/doing/done。DELETE 204 软删。 | 保留旧 DTO 和创建重放。集合无法表达时整次 409，当日可联动 Habit 的旧完成 PATCH 也返回 409。 |
| `GET/POST /plans`、`PATCH/DELETE /plans/{id}` | GET 支持 date 或成对 start_date/end_date。POST 用 date/title/time?，201。PATCH 接 title/time/done 的更改，time 可清空，200。响应为 id/date/title/time?/done，空 time 省略。DELETE 204 软删。 | 保留旧日程身份、勾选与旧 Habit 边。 |
| `GET/POST /habits`、`GET/PUT/DELETE /habits/{h}` | 列表支持 include_rules/plan_id。创建 201，接受必填 name、可选 note/status/frequency_kind/weekly_target/effective_from/createdAt。PUT 用规则字段与可选生效日，200。Habit 为 id/name/createdAt 及可选 note/status/current_rule/scheduled_rule。DELETE 204，受草稿规则约束。 | 保留既有创建与旧计划反查。`GET /habits/{h}/plans` 返回旧日程 ID 数组，按日程 ID PUT/DELETE 返回 204。 |
| `GET /habits/{h}/rule`、`GET/POST /habits/{h}/rules`、`PATCH /habits/{h}/rules/{effective_from}`、`POST /habits/{h}/{archive,restore}` | 单日规则以 date 查询，200；规则列表 GET 200；规则 POST 用规则字段与可选 effective_from，201；PATCH 用 name/note/status/frequency_kind/weekly_target 的变更，200；归档／恢复用可选 effective_from，201。规则对象含 effective_from/name/note/status/frequency_kind/weekly_target/created_at。 | 旧 Habit 归档／恢复指规则生效，与回收站恢复语义各自保留。 |
| `GET /habits/{checkins,stats,weekly-progress}`、`PUT /habits/{h}/checkins/{day}` | 区间用 start_date/end_date。打卡数组项为 habitId/date/completed，include_incomplete=true 会含取消记录与 created_at/updated_at。PUT 用 {completed} 并返回打卡结果。统计为 {days,completion}，日项 {date,items,completion}；周分段项为 habit_id/week_start/start_date/end_date/partial/rule_changed/rule/target/done/completed_dates。 | B1 复用，v2 手动打卡的来源回执独立。 |
| `GET/PATCH /me/preferences` | PATCH 用 {week_start: 0 或 1}，200 返回 week_start/updated_at；GET 同形状。 | 保留专用解码，周起始只控制 History 月历。 |
| `GET /daily-brief`、`POST /daily-brief/retry` | GET 200，POST 无正文或空对象，无查询参数，200 或 202。返回 brief_date/timezone/status/server_time/fetched_at/published_at/manual_retry_available/unavailable_reason/items，status 为 ready/pending/unavailable。条目含 id/category/title/summary/content/source_name/source_url/published_at/display_order。 | 保留专用解码和服务端上海日期。 |
| `/history/snapshots` | 旧 D1 入口使用 v1 线格式，见第 4 节。 | 保留 v1 适配和旧摘要校验。 |

[路由注册](../../backend/app/routers/api.py) · [认证](../../backend/app/routers/auth.py) · [旧 Task](../../backend/app/routers/tasks.py) · [旧 Plan](../../backend/app/routers/plans.py) · [Habit](../../backend/app/routers/habits.py) · [Habit DTO](../../backend/app/schemas/habit.py) · [偏好](../../backend/app/routers/preferences.py) · [简报路由](../../backend/app/routers/daily_brief.py) · [简报 DTO](../../backend/app/schemas/daily_brief.py) · [客户端](../../frontend/src/utils/apiClient.ts)

### 2.2 v2 核心资源和动作

普通 GET/PATCH 200，POST 创建 201。核心列表 `limit` 默认 50、范围 1–100，`offset` 默认 0、范围 0–1,000,000。新编辑体用 `expected_revision`（正整数）及有效变更字段。五个创建入口的实际无键行为与扩展提案见第 5 节。

| 实际接口 | 请求 | 响应及约束 |
| --- | --- | --- |
| `GET/POST /v2/tasks`、`GET/PATCH /v2/tasks/{t}` | 列表过滤 status/due/scheduled_date；POST {title,priority?=medium,note?,description?,due?,scheduled_date?,category_id?}，末五项可空。PATCH 提交改动及版本，状态通过动作修改。 | TaskV2 保留旧响应字段，status 为 not_started/in_progress/completed/skipped/on_hold/archived；另含 life/outcome/revision/description/scheduled_date/category_id/completed_at/completion_time_known/pending_confirmation/available_actions。life 为 not_started/in_progress/on_hold/archived，outcome 为 open/pending/completed/skipped。默认排除归档。 |
| `GET/POST /v2/goals`、`GET/PATCH /v2/goals/{g}` | 列表按 life/confirmation 过滤。POST {name,description?,time_type?=long,start_date?,target_date?,category_id?}；time_type 为 long/short/custom，start_date 省略或 null 时取上海业务日。PATCH 不可清空 name/time_type/start_date。 | 公共核心对象为 id/revision/name/completed_at/available_actions/life/confirmation/start_date/remind_on/confirmation_eligible/reminder_due，confirmation 为 active/pending/completed。Goal 再加 description/time_type/target_date/category_id/completed_on/needs_review。 |
| `GET/POST /v2/plans`、`GET/PATCH /v2/plans/{p}` | 列表支持 life/confirmation。POST {name,kind,start_date,end_date?,description?,category_id?,enable_phases?=false}，kind 为 staged/ongoing/temporary。PATCH 不接 enable_phases，不可清空 name/kind/start_date。 | 公共核心对象加 description/kind/end_date/category_id/default_phase_id。启用阶段时原子创建默认 Phase，创建结果返回其 ID，常规详情通过阶段列表确认归属。 |
| `GET/POST /v2/goals/{g}/milestones`、`GET/PATCH /v2/milestones/{m}`；`GET/POST /v2/plans/{p}/phases`、`GET/PATCH /v2/phases/{f}` | Milestone 创建 {name,description?,expected_on?}；Phase 创建 {name,start_date,end_date?,position?=0}。阶段列表支持 life。编辑体用版本与允许字段，父 ID 不可改。 | Milestone 为 id/revision/name/completed_at/available_actions/goal_id/description/expected_on/completed；Phase 为公共核心对象加 plan_id/end_date/position。 |
| `POST /v2/{goals,plans,phases,milestones}/{id}/actions` | {operation_id,expected_revision,action}；前三者 action 为 start/pause/archive/resume/evaluate/confirm/decline/snooze，仅 snooze 可传 remind_on；Milestone 为 confirm/reopen。 | 200 {event_id,id,revision,action,business_date}。GET 只读派生资格，evaluate 单独写入。 |
| `GET /v2/tasks/{t}/completion-options`、`POST /v2/tasks/{t}/actions` | GET 无正文。动作共用 action/operation_id/expected_revision。complete 必填 selected_habit_ids；reopen 必填 target_completion_id，undo_habit_ids 默认 []；restore-skip 必填 restored_life=not_started 或 in_progress；skip/start/hold/archive/resume 无额外字段。 | 选项为 task_id/task_revision/business_date/candidates/target_completion_id/target_type/completed_at/undo_options；候选为 habit_id/name/selected/eligible/reason，撤销项为 habit_id/effect/released。target_type 为 task.complete/legacy_baseline 或 null。提交结果 {event_id,task_revision,business_date,completed_at?,habit_results?}，联动项 {habit_id,status,business_date,reason}，status 为 generated/supported/reverted/retained。 |
| `GET /v2/operations/{operation_id}` | 路径 UUID v4，本人非迁移记录。 | 200 返回所提交命令的 result_json，按命令解析，404 表示查询时没有可见收据。模板时间线合成 ID 和迁移基线不作为命令收据键。 |
| `PUT /v2/habits/{h}/checkins/{day}` | {completed: bool,operation_id: UUIDv4}。 | 200 {operation_id,business_date,checkin,sources,released_source_ids}。checkin 为 habitId/date/completed/created_at/updated_at；来源为 source_event_id/kind/effect。取消释放当日有效来源，Task 保持完成。 |
| `GET /v2/plans/{p}/{tasks,habits}`、`/v2/goals/{g}/{plans,tasks,habits}`、`/v2/milestones/{m}/plans`、`/v2/tasks/{t}/habits` | 按集合读；PUT/DELETE 在集合后加目标 ID。PlanTask/PlanHabit PUT 为 {phase_id,expected_phase_id?}，phase_id 可空且必填。其他 PUT 无正文。 | 数组项为两端 ID、name/status；通用边与 PlanHabit 带 phase_id，TaskHabit 专用响应省略。写入 204。改旧边提供旧 phase_id（含 null），建立新边省略期望值。 |
| `GET /v2/categories` | 无正文。 | 200 [{id,name,system_key}]，system_key 可空，目前仅候选读取。 |

[核心路由](../../backend/app/routers/core_api.py) · [核心 DTO](../../backend/app/schemas/core_api.py) · [Task 路由与 DTO](../../backend/app/routers/task_v2.py) · [Task Schema](../../backend/app/schemas/task_v2.py) · [联动路由](../../backend/app/routers/habit_linkage.py) · [联动 Schema](../../backend/app/schemas/habit_linkage.py) · [联动服务](../../backend/app/services/habit_linkage.py) · [打卡服务](../../backend/app/services/habit_checkins.py) · [关系服务](../../backend/app/services/history_relationships.py)

### 2.3 v2 日投影、周期、历史和回收

| 实际接口 | 请求 | 成功响应与约束 |
| --- | --- | --- |
| `GET /v2/daily-plan` | date 必填，view=pending 默认，可选 all。 | 200 {date,tasks,legacy_plans}；任务项 {task,sources,arrangement_id,time,pending}，sources 为 scheduled/arrangement。按 Task ID 去重，旧日程独立。 |
| `GET/POST /v2/arrangements`、`GET/PATCH/DELETE /v2/arrangements/{a}` | 列表需要 date；POST {task_id,arrangement_date,time?}。PATCH {expected_revision,arrangement_date?,time?}，日期不可空，time 为 null 或 HH:mm。 | {id,task_id,arrangement_date,time,revision} 或数组；DELETE 204。没有独立 done。同日有效唯一，冲突 409。 |
| `GET/POST /v2/task-templates`、`GET/PATCH/DELETE /v2/task-templates/{t}` | POST {title,frequency,anchor_date,description?,note?,priority?=medium,end_date?}，frequency 为 daily/weekly/monthly/yearly。PATCH {scope,expected_revision,boundary_task_id?,expected_task_revision?,…更改项}。scope 为 current/current_and_generated_unfinished/future；前两者必须给边界 Task。仅 current 可接执行版本、scheduled_date、due；state 只作无边界 ID 的独立 future 操作。 | Template 为 id/revision/title/description/note/priority/frequency/anchor_date/end_date/state/deleted_at，state 为 active/paused/archived。状态切换返回模板本身，其他编辑为 {template,modified_task_ids,preserved_task_ids,modified_count,preserved_count,occurrence?,effective_on?}。DELETE 204。 |
| `GET/POST /v2/task-templates/{t}/occurrences` | GET 只读。POST 可选 {start_date?,end_date?}，默认 start_date 为上海当日，默认 end_date 为 start_date，含首尾最多 366 天。 | GET 数组；POST 200 {occurrences,created_task_ids}。实例含 task_id/template_id/slot_key/template_revision/rule_snapshot/instance_overridden/revision/life/outcome/scheduled_date/due/completed_at/deleted_at/title/description/note/priority。completed_at/deleted_at 为 UTC epoch 微秒或 null，实例操作以 task_id 为键。 |
| `GET /v2/daily-summary` | date 必填，未来日 422。 | 200 {source,formula_version,date,coverage_started_at,habits,recorded_task_completions,actual_completion_count,completions,knowledge,planned_tasks,due_tasks,arrangements,task_paths,task_plan}。habits 为 {date,items,completion}；actual_completion_count 为 {value,knowledge,reason}，completions 项为 event_id/task_id/title/completed_at。task_plan 为 {done,total,rate,unknown_count,reason}，允许 null。历史任务、安排和路径可能为 null。 |
| `GET /v2/history/events` | start_date/end_date 必填，subject_kind/event_type/cursor 可选，limit 默认 50、1–100。 | 200 {items,next_cursor,coverage}；item 为 event_id/subject_kind/subject_key/event_type/business_date/recorded_at/actor_kind/actor_user_id/before/after/result/related_event_id/knowledge，knowledge 为 unknown/observed/recorded。游标不透明，同筛选续页。 |
| `GET /v2/{goals,plans}/{id}/progress`、`GET/POST …/progress-snapshots` | 当前进度无正文；采样 GET 可用 start_date/end_date/period=day/week/month；POST 无正文，取当前上海日。 | {kind,id,name,life,confirmation,formula_version,timezone,completion,contributions,plan_context,habits}。冻结再含 snapshot_id/as_of_date/captured_at/schema_version；读取为数组、保存 201，同日重复 409。周月选期间最后采样，支持源对象已回收后的读取。 |
| `GET /v2/recycle-bin`、`GET /v2/{kind}/{id}/delete-impact`、`DELETE /v2/{kind}/{id}`、`POST /v2/recycle-bin/{kind}/{id}/{restore,purge}` | 查询、软删、恢复无正文；purge 用 {operation_id,expected_revision}。kind 为 goals/milestones/plans/phases/tasks/habits/task-templates/occurrences/arrangements/legacy-plans。 | 查询项含 kind/id/name/revision/deleted_at/eligible_at/can_purge/can_soft_delete/can_restore/references/blockers/restore_warnings，deleted_at 为 UTC 微秒或 null，eligible_at 为上海时间或 null。删除和恢复 204，purge 200 {operation_id,kind,id,purged,occurrence?}。 |

对服务端未完全约束的审计子对象，校验对象形状及展示必需字段，保留扩展字段。日投影以服务端的计划分母、事件归属和知识状态为准。 [Task 日投影](../../backend/app/services/task_v2.py) · [历史路由](../../backend/app/routers/history_records.py) · [日统计 DTO](../../backend/app/schemas/history_v14.py) · [实时历史](../../backend/app/services/daily_history.py) · [进度](../../backend/app/services/progress_history.py) · [周期路由](../../backend/app/routers/recurrence.py) · [周期 Schema](../../backend/app/schemas/recurrence.py) · [周期投影](../../backend/app/services/recurring_tasks.py) · [回收](../../backend/app/services/recycle_bin.py)

## 3. 错误体系与恢复

提议在 `apiClient` 保存请求上下文、HTTP 状态、有效头、传输失败类别及经校验的 detail。领域适配器用方法、端点契约和明确的正文／头信号映射恢复操作。现有 `{detail: string}` 继续兼容。联动 422 的 detail 可为 {message,habit_results}，逐项为 habit_id/status=rejected/reason。回收 409 的 detail 可为 {message,blockers,references}。无全局业务 code，未知 409 保留通用冲突并刷新已知对象。日志和广播避免业务正文、凭证及私人标识映射。

| 情况 | 读取处理 | 写入恢复与重试 |
| --- | --- | --- |
| 401 认证／会话 | 当前 Bearer challenge 才共享一次续期；登录失败、Refresh Cookie 失效和临时故障分支保留。 | 明确认证拒绝可用同会话重发安全操作，提交未确认按收据或对象核对。换号时丢弃原响应。 |
| 404 资源缺失 | 仅按已确认端点语义判缺失，区分路由不支持、代理错误或越权隐藏。 | 确定拒绝时刷新对象；收据 404 仅证明这次读取无可见收据，可沿用同操作重放。普通 GET 查不到不能证明原请求永远未提交。D1 按独立日期唯一键规则处理。 |
| 406 版本不兼容 | D1 旧端点显示需要新版，已确认 v3 可用时通过 v3 读。 | v1 首次保存不可投影时确定拒绝，不走超时核对，不重试旧版。 |
| 409 冲突 | 旧 Task 列表无法投影时保留已有缓存，标记过时并显示升级。 | D1 重复才查询已存快照；版本／状态／边冲突读最新对象，保留草稿，重确认后使用新版本；创建同键异体冻结原意图；回收阻塞刷新影响。旧完成联动拒绝显示升级，Auth 409 用专用逻辑。安排同日相撞不认定为本次创建成功。 |
| 410 已过期 | 当前为 REL-004 有键创建定义的语义，拟议扩展沿用。 | 标记原键无法重放，读取当前列表供人工判断。开启新键需明确的新创建意图。 |
| 422 校验 | 筛选、日期或游标先纠正。 | 明确拒绝时保留草稿，联动候选失败重读选项和业务日。存在未知前次提交时，本次 422 无法反证前次未写。 |
| 503／其他 5xx | 允许受控重读，保留已确认值并提示。 | 仅明确的已知写锁拒绝可标未执行。其余保留未知提交，按收据、原幂等键或读回核对。遵守 Retry-After（存在时），避免自动循环。 |
| 网络中断、超时、畸形响应或错误成功码 | 分别呈现连接、超时或协议失败，保持最近确认数据。 | 有副作用的请求保留待核对。命令查操作收据，有键创建按原意图重放，D1 查询日期。PATCH、软删、恢复与关系写查询目标对象、边或回收站；只能证实当前值时不能归因原请求。 |

状态机至少区分待发送、在途、确定拒绝、已确认、提交未确认、核对失败、可按原意图重放及需人工处理。每次命令生成一次 UUID v4；重放原 action、版本与参数。经核验的收据确认该操作；更新 UI 前读回当前态，避免回放覆盖后来编辑。命令改参数或用新 revision 需要明确的新意图。相同会话续期保留意图，切号同步清理进程内状态。旧会话的成功、错误及 finally 都不可更新新会话。若要支持刷新恢复，仅按账号及操作类型保留操作 ID、目标引用和载荷指纹，回到同一账号先查收据。缺失原参数时禁用重放，等待按原意图重建或人工处理。

F2-B 识别旧 Task 409 的字符串 detail「此任务状态需要新版客户端处理」「该任务须在新版客户端确认联动习惯」。D1 只将快照 POST 的「当天已保存历史快照」分类为已知重复，将旧 GET/POST 对应的「此历史快照需要新版客户端读取」「此日期需要新版客户端保存快照」分类为版本不兼容。已配置的快照 GET 在收到「当天没有已保存的历史快照」时进入 missing。代理生成的 HTML、陌生 detail 与请求路径错误继续按通用读取或协议错误处理。 [前端传输](../../frontend/src/utils/apiClient.ts) · [会话实现](../../frontend/src/stores/auth.ts) · [写锁](../../frontend/src/stores/sessionWriteLock.ts) · [旧 Task 拒绝](../../backend/app/routers/tasks.py) · [D1 错误](../../backend/app/routers/history.py) · [后端校验错误](../../backend/app/routers/common.py) · [命令事务](../../backend/app/services/core_api.py)

## 4. D1 快照三版本矩阵

路径为 `{prefix}/history/snapshots`，GET 追加 `/{date}`，POST 仅接收 `{"date":"YYYY-MM-DD"}`。三条路径共用账号与日期唯一键。所有 DTO 共有 `id/date/created_at/schema_version`。GET 读取保存时正文或同一写事务冻结的旧投影。

| prefix | GET 已存 v1 | GET 已存 v2 | GET 已存 v3 | 首次 POST 合法日期 |
| --- | --- | --- | --- | --- |
| 空 | 200 v1 原正文 | 有 legacy_v1 则 200 v1，否则 406 | 有 legacy_v1 则 200 v1，否则 406 | 201 v1；旧三态无法完整投影则 406，零写入。 |
| `/v2` | 200 v1 原正文 | 200 v2 正文 | 200 冻结 legacy_v2，schema_version=2 | 201 v2；可投影时同时冻结 legacy_v1。 |
| `/v3` | 200 v1 原正文 | 200 v2 正文 | 200 v3 正文 | 201 v3；同时冻结 legacy_v2，可投影时冻结 legacy_v1。 |

- **v1**。record={date,habits,plans,tasks}。Habit 为 id/name/note?/createdAt/completed/streak；旧日程为 id/date/title/time?/done；Task 为 id/title/due/note?/priority/status，due 为本日，三态。summary={habits,plans,tasks,overall}，各为 {done,total,rate}，保留整型旧公式。
- **v2**。formula_version=1，record 保留 habits/plans，另有 due_task_ids/completions。Task 为 id/title/note/priority/life/outcome/due/scheduled_date/arrangement_date/arrangement_time/completed_at/completion_time_known。完成项为 event_id/task_id/title/business_date/completed_at。summary={habits,plans,task_plan,recorded_task_completions}，task_plan 含可空 done/total/rate/unknown_count/reason。历史计划归属可能未知。
- **v3**。保留 v2 record/summary，额外 task_paths/path_knowledge/daily_history。daily_history 是 source=frozen 的独立保存时日投影，含覆盖与多 Plan／Phase 关系。v3 日统计按冻结日投影展示，同时保存 v2 摘要原值。SQLite 版本、快照版本和公式版本独立。

GET 404 表示此账号在查询日无记录，GET 406 表示已存在但缺旧投影。POST 先检查未来日（422），再检查同日已有记录（409），之后才检查旧投影（首次 v1 不可表示时 406）。跨版本并发只有一个 201，其余 409。锁忙 503，异常存储或解码 500。

已确认 v14 的环境用 v3 GET/POST；GET 按返回 schema_version 解码，POST 201 校验为 v3。旧环境显式走 v1，普通 404、未知版本或代理异常不触发盲目降级。冻结缓存按会话、端点能力和日期隔离。History 使用 loading/missing/saving/checking/saved/incompatible/error。重复 409 后用 v3 查原快照，查询失败或 404 保留重复核对状态，只开放再查。超时或响应损坏后查询同日；有结果则显示原快照，权威 GET 确认无记录后才开放用户重试，同日唯一键保护迟到并发。406 提示升级或引导到已确认可用的 v3。已保存正文独立于实时聚合。v1 校验只使用同一冻结正文；所有版本均禁止用当前数据重算、升级或补写历史快照。

[快照路由](../../backend/app/routers/history.py) · [冻结服务](../../backend/app/services/history_snapshots.py) · [快照 Schema](../../backend/app/schemas/history_snapshot.py) · [现有快照 Store](../../frontend/src/stores/historySnapshots.ts) · [D1 设计](../features/history/DESIGN.md)

## 5. 创建幂等与未知提交

### 5.1 当前能力

| 实际入口 | 当前 201 与事务 | 防重边界 |
| --- | --- | --- |
| `POST /tasks`、`POST /habits`、`POST /plans` | REL-004。单个小写 UUIDv4 `Idempotency-Key`。带键返回 `Idempotency-Status: created/replayed` 及首发 DTO；无键保留兼容写入。 | 作用域为 user_id/operation/key。规范化 payload 加协议／操作名做 SHA-256。同键不同内容 409，过期 410，24 小时后可清理正文与指纹，保留复合键标记。 |
| `POST /v2/tasks` | 原子创建 Task，返回 TaskV2。 | 重复请求可创建多个 Task。后续动作收据与这笔创建无关。 |
| `POST /v2/goals` | 原子创建 Goal，按需默认起日。 | 重复可产生多条，跨上海午夜还可能取不同起日。 |
| `POST /v2/plans` | 原子创建长期 Plan，可一并创建默认 Phase。 | 重复可产生多条 Plan 与各自的阶段。 |
| `POST /v2/arrangements` | 原子创建 Arrangement，同 Task 同日已有有效安排时 409。 | 同日唯一限制不提供请求归属、首发 DTO 或重放；软删或改期后可再创建。 |
| `POST /v2/task-templates` | 原子创建模板、记录版本并尝试生成当日实例。 | 槽位约束保护同一模板的执行，重复创建可生成多个模板。 |

五条 v2 路由都未读取创建键，成功无收据头。提交未知后可查资源列表／日期供人工核对；同名、同日期或当前未找到均无法确认原请求。提议 F2-B 在 v14 配置保持这些创建入口关闭。若后续批准开放无收据提交，仍须单飞、保留未知状态且禁止自动重发。

Task 动作、手动打卡、核心生命周期和最终回收等使用正文 `operation_id`，通过审计收据重放，当前无 24 小时过期契约。不存在创建收据 GET。D1 使用领域唯一键加按日 GET；普通 PATCH 的 expected_revision 用于防覆盖。

[现有 REL-004](../../backend/app/services/create_idempotency.py) · [收据模型](../../backend/app/models/create_idempotency.py) · [Task 创建](../../backend/app/services/task_v2.py) · [核心创建](../../backend/app/services/core_api.py) · [安排创建](../../backend/app/services/history_relationships.py) · [模板创建](../../backend/app/services/recurring_tasks.py) · [命令收据路由](../../backend/app/routers/habit_linkage.py)

### 5.2 待批准的后端补充

复用 REL-004 存储和重放服务，增加与旧操作隔离的 `v2.tasks.create`、`v2.goals.create`、`v2.plans.create`、`v2.arrangements.create`、`v2.task_templates.create`。提议保持无键兼容，新前端只在已验证部署启用有键写入。使用独立部署能力配置，默认关闭。现有 `/health` 不证明幂等能力，启用前逐条验证上述入口及代理透传。若带键返回 201 却缺合法收据头，标记协议未确认并冻结意图。

- **请求及指纹**。单个小写 UUID v4 头，键按账号＋创建操作名隔离。使用验证后 DTO 的稳定 JSON（排序键、固定编码）与 `[协议版本, operation, validated_payload]` 计算 SHA-256。省略与显式默认在语义等价时归一，保留有差异的 null、日期与文本。Goal 未传起日以默认哨兵参与指纹，事务里才填当天，跨午夜重试仍匹配。非法头或请求体 422。
- **事务及重放**。写事务先查原收据，再处理当前资源约束。未命中才执行原创建与响应序列化，业务结果和收据原子提交。将五个创建的写入体交给外层事务调用，`BEGIN IMMEDIATE` 只开启一次。默认 Phase、模板版本、实例及触发器副作用一起提交或回滚。首发、重放均为 201/JSON/no-store，收据头区分 created/replayed。即使目标后来编辑、软删或回收，同键同指纹也返回原 JSON。不同内容且未过期 409；先检查过期，按既有规则 410。窗口由服务端 UTC 计，清理后也不能复用旧键。
- **最小 Schema 依赖**。v14 的收据表 CHECK、SQLAlchemy 模型和版本校验只允许三个旧操作名。建议另增一个数据库版本，仅重建收据表以扩展 CHECK，逐行保留旧 JSON、指纹和过期标记，保留外键、复合 PK、清理部分索引和 nullable 约束。旧迁移及 v14 校验继续可复现，扩展版本复验全部历史结构保护。未经审批不能改 v14 的已知定义或借用旧操作名。扩展版独立夹具和 v14 对照轨并存。
- **前端恢复**。按账号＋协议＋操作隔离锁。首次发送前保留键、本地指纹、必要日期和阻塞原因，可沿用 sessionStorage，不落盘表单正文。刷新后需重新输入并验证等价表单。断网、超时、无效响应后保留原键及等价载荷，由用户触发重放。读回列表供核对；拿到收据后再查当前列表／详情，避免复活已删对象。冲突、过期或协议未确认时冻结原意图；重开新键只能是明确的新提交。旧 REL-004 操作名、TTL、响应头和既有客户端恢复保留。

[客户端意图](../../frontend/src/stores/createIntent.ts) · [写入状态](../../frontend/src/stores/sessionWriteLock.ts) · [REL-004 设计](../features/create-idempotency/DESIGN.md) · [版本校验](../../backend/app/db/migrations.py)

## 6. 上海业务日与缓存一致性

### 6.1 日期入口

在 `utils/date.ts` 增量提供 `shanghaiBusinessDate(instant)`、业务日日历运算、上海事件时间格式化。用 `Intl.DateTimeFormat.formatToParts` 及 `Asia/Shanghai` 取得有效年月日；日期比较、加减与显示以明确业务日为起点。纯日历运算可用 UTC 日历作中间表示，避开设备午夜和 DST。设备日期供现有本地入口使用；上海业务日是 `YYYY-MM-DD`；UTC 时间表示绝对事件，按每个接口解码 ISO 或微秒。严禁截断 UTC 时间戳充当业务日。缺少事件证据显示未知。

新 v2 视图的「上海今天」和选中日分别保存，初载、回到今天、上海日界和返回前台更新今天，用户显式选择的历史日保留。联动以服务器提供的 business_date 与收据为准，跨日候选变化后重读并重新确认。B1D-001 延期范围保留，现有 useAppStore.currentDate 和旧统计入口的设备日不做全局替换。只有获批切换的消费者改用业务入口。周起始选择只影响月历，Habit 周统计仍由服务端决定。验证 UTC 15:59:59／16:00:00、上海周日到周一、设备上海／UTC／洛杉矶三种设置。 [日期工具](../../frontend/src/utils/date.ts) · [当前工作日](../../frontend/src/stores/app.ts) · [服务端日界](../../backend/app/services/habit_rules.py) · [延期边界](../context/DEVELOPMENT_ROADMAP.md#v10-业务时区)

### 6.2 缓存键和失效

TaskV2 以 Task ID 归一，列表按筛选／页保存成员。Goal 和长期 Plan 的关系按父 ID 和边类型缓存，Phase 属于关系。Arrangement 用独立 ID 及日期索引，旧日程用旧 ID 和月份。实时日数据、D1 冻结、进度采样、审计区间分别建键。界面区分未加载、加载、失败、空、有值和未知，保留 null 与零的差别。

| 写入 | 最小失效范围 |
| --- | --- |
| Task 新建、字段改动、生命周期、删除／恢复 | Task 及列表页；引用它的 Plan／Phase、Goal 直接和间接关系、当前进度；旧／新 Scheduled 与 Due、已知安排日期和操作日的 Daily Plan／实时 History。 |
| 完成／重开／撤销 | 同上并刷新完成选项及审计。以收据 habit_results 的 business_date 失效 Habit 日、对应周与月，跨日重开覆盖原打卡日及本次动作日。默认重开保留打卡。 |
| Habit 打卡／取消／规则／归档／恢复 | 日、周、月统计与定义，以及与有效区间相交的实时日缓存。刷新有关 Task 候选、Plan／Goal Habit 参考。手动取消保留 Task 完成。 |
| Plan／Goal／Phase／Milestone 和任一关系写 | 实体、相应边、当前进度、提醒资格、Task 路径及实时历史。一个 Plan 的边变更只替换该边。 |
| Arrangement 新增／改期／删除／恢复 | 详情、旧／新日期安排、Daily Plan 和实时 History。恢复沿用 ID，遇相撞刷新目标日及回收信息。 |
| Template、实例写入和生成 | 模板与实例列表、受影响的 Task 和日期；使用返回的 modified/created_task_ids，随后核对当前对象。 |
| 软删／恢复／最终回收、写入采样 | 刷新回收列表、delete-impact、受影响关系及审计；新采样只刷新采样目录。已经加载的 D1 正文和历史采样内容冻结。 |

无法从响应知道完整反向关系或日期时，将已加载的对应查询族标为过时并按访问重取。缓存绑定会话代次、端点键及请求代次，同一查询共用在途请求，较旧结果与错误不覆盖新写入。切号清理私人缓存，迟到响应不能释放新锁。沿用跨标签页模块脏信号，只传通知，接收方用自己会话合并重读；失焦只标脏，聚焦时刷新可见查询。普通写核对失败保留草稿及最近确认值。

**月历建议**。v14 日摘要只查单日，事件列表不足以还原月汇总。初始和切月发 0 次整月逐日请求，只用已缓存的真实指标；点选并打开完整日详情触发所选日最多 1 次 `daily-summary`，同日并发去重。既有按日查 D1 保持独立。完整月热图如获确认，另评估服务端月摘要和指标语义。保留旧月历行为到方案获批。 [缓存同步](../../frontend/src/stores/businessCacheSync.ts) · [旧日聚合](../../frontend/src/composables/useDailyRecord.ts) · [单日查询](../../backend/app/routers/history_records.py)

## 7. 隔离测试架构与可量化验收

独立增加 v14 runner/config/fixtures。现有标准夹具硬验 v9，却调用当前工作区 `migrate(engine)`；B1-D 也硬验 v9，当前应用启动只接受当前 Schema。保留旧 runner、配置、种子及历史结果。旧 v9 与 B1-D 在另行提供的兼容源码快照和依赖上复跑。HEAD 不作为完整 v9 工件的证据，找不到匹配快照时如实列为环境阻塞。若收据扩展引入后续 Schema，扩展版测试单独建配套夹具，v14 对照继续使用已确认的 v14 工件。

- v14 runner 独占 `frontend/.e2e/run-v14-*` 和专属 loopback 端口，单 Chromium worker，关闭重用服务与基准更新。浏览器走真实 Vite 同源代理。两隔离账号、运行器生成凭证、固定场景，禁 dotenv 与真实简报供应商。先设置数据库地址及可信 Origin 再导入后端，核对文件独占、路径同一性、无链接、engine 目标、标记 `0x4C4F4532`、`PRAGMA user_version=14`、外键和完整性，之后监听。拒绝外部路径、已有库和不符版本。只对 runner 创建的隔离目标执行测试迁移。
- 每例使用已验证独立种子或新建测试账号，保持审计、历史冻结和外键约束。数据覆盖 v1/v2/v3、两账号、今日／昨日／覆盖前、同 Task 两个 Phase、两日安排、旧三态与迁移未知完成。禁止把数据文件、密码或 Token 写入交付证据。
- 测试时钟统一考虑浏览器、Habit、周期、D1 和实时历史，后两处服务直接使用 UTC datetime。普通流程可按测试启动固定一个上海日，跨日据接口用测试注入或符合实际 SQLite 触发器时钟的隔离数据，JWT 继续用真实时钟。具体可统一范围在实施前验证，保留无法统一的限制。分别注入提交前断开、提交后丢响应和协议损坏。

| 顺序 | 执行与覆盖 | 门槛 |
| --- | --- | --- |
| 1 · Node | frontend `npm test`，覆盖旧用例、版本解码、错误归因、D1 状态、重放、日期和缓存代次。 | 现有 52 项与新增全过。401/404/406/409/410/422/503、其他 5xx、断网、超时、损坏 JSON／头、非法 204 各有断言。 |
| 2 · TypeScript、Build | 依次 `npm run type-check`、`npm run build`。 | 退出 0。旧、新 DTO 精确分离，核对生产包与版本配置。 |
| 3 · 隔离 API | backend `.venv/Scripts/python.exe tests/run_isolated.py`，定向再全量。 | v14 已有 276 项及新增覆盖全部通过。3 种存储版本 × 3 GET 路径的 9 个组合均覆盖，另测无 v1 投影、缺失、未来、源变化、双账号。三版本同日并发恰 1×201，其余 409。 |
| 3a · 候选扩展 | 五个创建路由逐条验首发、重放、冲突、过期、账户隔离及故障回滚，同时回归旧三条。 | 每个接口同键至少 2 并发，恰一个新资源与收据，其余 201 原响应。默认 Phase 恰 1 个，每槽至多一个实例；同键异载荷 409，过期 410；失败无残留写入。迁移前后旧收据逐行一致、外键和完整性通过。 |
| 4 · Playwright | 拟议 `npm run test:e2e:v14`，真实同源检查旧 Task 409、D1 406/409/三版本、恢复、换号、跨标签页、窄屏和键盘。 | 至少两个账号、两标签页、375px 及 1440px，无意外失败或跳过。一次保存点击只发一次写，核对不重发；切月 0 次整月扇出，同日详情并发 1 次，冻结读值不变。 |
| 5 · 双轨回归 | 匹配工件上运行原 v9 与 B1-D，v14 及获批扩展各自验证。 | 记录命令、版本、通过／失败／跳过及获批例外。B1D-001 仍沿用旧延期边界，新上海日用例通过。视觉候选继续单独审批。 |

本轮仅静态核对，测试命令为后续实施。 [原测试说明](../../frontend/docs/E2E_TESTING.md) · [v9 夹具](../../frontend/tests/e2e/fixtures/database.py) · [B1-D 服务器](../../frontend/tests/e2e/fixtures/b1d_server.py) · [Node 用例](../../frontend/tests/workspace.test.mjs) · [后端隔离运行器](../../backend/tests/run_isolated.py) · [后端联合验收](../audits/LIFEOS_V1_BACKEND_INTEGRATION.md)

## 8. 批次、文件清单、停止与回滚

| 批次 | 计划文件 | 依赖与验收 |
| --- | --- | --- |
| F2-B 主批次 · 传输与读模型 | 修改 `frontend/src/config/api.ts`、`frontend/src/utils/apiClient.ts`、`frontend/src/types/index.ts`。在 types 下新增 taskV2.ts、planning.ts、historyV14.ts、recurrence.ts、recycleBin.ts，在 utils 下新增对应 *Api.ts。 | 旧协议保留，复用同一认证传输；新分版 DTO、结构化错误、成功状态验证。 |
| F2-B 主批次 · 恢复、日期、缓存和 D1 | 修改 `frontend/src/stores/{sessionWriteLock,createIntent,businessCacheSync,tasks,historySnapshots}.ts`、`frontend/src/utils/date.ts`、`frontend/src/views/HistoryView.vue`，新增 `frontend/src/stores/liveHistory.ts` 或等效日查询模块及 `frontend/src/components/history/SnapshotDetail.vue`。 | 兼容提示、恢复核对、上海日与缓存失效；既有会话、Habit、旧日程保留。月历交互调整依产品批准。 |
| F2-B 主批次 · 夹具与验收 | 新增 `frontend/playwright.v14.config.ts`、`frontend/tests/e2e/fixtures/v14_run.mjs`、同目录 v14_database.py、`frontend/tests/e2e-v14/compatibility.spec.ts`。修改 `frontend/package.json`、`frontend/tests/workspace.test.mjs`、`frontend/docs/E2E_TESTING.md`。 | 新 testDir 独立，避免旧 Playwright 收集新用例。既有 v9 和 B1-D 文件保留。 |
| 单独审批 · 后端收据 | 修改 `backend/app/services/create_idempotency.py`、`backend/app/models/create_idempotency.py`、`backend/app/db/migrations.py` 并新增独立迁移模块。接入 `backend/app/routers/{task_v2,core_api,history_records,recurrence}.py` 和 `backend/app/services/{task_v2,core_api,history_relationships,recurring_tasks}.py`；扩展 `backend/tests/test_create_idempotency_api.py`、同目录 test_migrations.py。 | 批准 Schema 及事务后才实施。后端、代理和新版测试先通过协议门槛，再启用 v2 创建能力。 |

主批次按「传输与错误 → D1 与恢复 → 日期和缓存 → 联合验证」在一个已批准批次交付，隔离夹具可与底座一同准备。按项目流程分别确认设计及实施批次。F2-B 若发现历史冻结破坏、跨账号污染、夹具目标不符或旧协议回归，停在门槛处处置。收据方案未批时维持 v2 创建关闭，主批次可完成 v14 读兼容与恢复底座。通过第 7 节门槛后交付证据，等下一阶段审批。

**回滚边界**。部署配置独立关闭新写入口，保留 v2/v3 读取能力及未确认提交的原身份。账号已有扩展 Task 或没有 v1 投影的快照时，旧包依然会收到 409／406；用兼容前端继续读取和引导。禁止降版保存或覆盖冻结内容。当前后端严格校验数据库版本，候选迁移后旧二进制不能直接连升级库。失败优先停止新写并恢复同版本可用服务；真实库、备份恢复及可能发生的写入对账另行批准。 [审批流程](../context/CONTEXT_MAINTENANCE.md) · [数据库运行手册](../DATABASE_RUNBOOK.md)

## 9. 产品建议与待确认项

以下建议等待确认后才安排导航、路由与 UI 验收。

- Goal 提供独立导航入口，并保留与 Habits & Plans 的关联浏览。
- 回收站放在 Settings 的数据管理区，周起始偏好继续仅影响 History。
- 月历按需读取，点击某日后加载完整日详情。整月指标与服务端聚合方案另行确认。

尚需确认五个创建入口的收据扩展及 Schema 版本、正式启用与降级配置、可复现的 v9/B1-D 工件、隔离 v14 跨午夜时钟覆盖。Task 子项、标签、自定义分类写入、通用审计纠错及后台待确认调度沿用当前未交付边界。 [第六批边界](../audits/LIFEOS_V1_BACKEND_INTEGRATION.md)

## 10. F2-A 本轮证据

实际核对 Router、Schema、Service、迁移校验、前端客户端、会话与写入恢复、日期函数及测试夹具。后端 276/276 与 F1 Node 52/52 为参考基线，本轮只执行源码与文档静态核对、链接及 Git 检查，未运行构建、真实 HTTP、Playwright 或迁移，未连接真实开发库。F2-A 完成后等待审批。
