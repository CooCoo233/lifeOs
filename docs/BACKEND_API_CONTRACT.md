# LifeOS 后端 API 契约与开发交接

审计日期：2026-11-11（Asia/Shanghai）。**「现有」**表示在当前工作区源码中已找到实现；**「建议」**表示待确认、尚未注册路由或接入前端。本文件是实施输入，不能替代开工前核对当前工作区和取得阶段授权。

## 1. 工作区、架构和证据

- 根目录由当前目录与 `git rev-parse --show-toplevel` 核对。分支 `feature/auth`，HEAD `e52f057`（登录接口完善）；前序为 `8b9120a`、`525a1ce`、`3e00bdb`、`99dda94`。审计开始时无暂存，50 个已跟踪文件有改动，40 个未跟踪文件（展开目录计数）。本契约依据工作区现状，单独检出 HEAD 无法复现。
- 前端为 Vue 3、TypeScript、Vite、Vue Router、Pinia、Ant Design Vue。`frontend/src/views` 和 `components` 调用 Store；[API 路由常量](../frontend/src/config/api.ts)和[统一请求客户端](../frontend/src/utils/apiClient.ts)负责同源 `/api`；[Vite 配置](../frontend/vite.config.js)代理至后端，开发默认 8000，`live` 模式要求配置 `LIFEOS_PRODUCTION_API_TARGET`。部署应保留同源 `/api`，不能把 Vite 的开发代理当生产服务。
- 后端为 Python 3.11+、FastAPI、Pydantic v2、SQLAlchemy 2、SQLite；PyJWT 签发、校验令牌，pwdlib 哈希密码。入口 [main.py](../backend/app/main.py) 挂载 [API 路由](../backend/app/routers/api.py)；[认证依赖](../backend/app/dependencies.py)解析 Bearer 身份；认证逻辑在 `app/services/auth.py`，Habits、Plans 目前直接由 Router 使用 SQLAlchemy 会话。ORM 在 `app/models`，边界校验在 `app/schemas`，数据库初始化在 `app/db`。
- 第一轮只读审计仅读取开发库的 `sqlite_master`，确认原有 `users`、`habits`、`habit_checkins`、`plans` 四张业务表。后续实现 Tasks 模型和 API，并在独立获批阶段升级开发库至 v2。C1 用隔离库验证前端接入，未执行迁移。阶段测试见第 7 节，历史报告见[项目状态](context/PROJECT_STATUS.md)。
- 按[根规则](../AGENTS.md)启动。修改接口时查阅本契约与[模块索引](context/CONTEXT_INDEX.md)中的相关源码和测试。正式交接流程见[上下文入口](context/README.md)。

## 2. API 总表

前端「已接」表示业务页面通过现有请求层调用；「建议」路径仅用于评审。所有受保护路由都可能返回 `401`；正常业务失败见下面各表。`500` 是现有未处理异常的可能结果，统一 JSON 格式尚未实现。

| 模块 | 功能 | 方法 | 路径 | 当前前端 | 当前后端 |
| --- | --- | --- | --- | --- | --- |
| 服务 | 欢迎响应 | GET | `/` | 无业务调用 | 已实现 |
| 服务 | 存活探测 | GET | `/api/health` | 业务页无调用；E2E 使用 | 已实现 |
| Auth | 注册 | POST | `/api/auth/register` | 已接 | 已实现 |
| Auth | 登录 | POST | `/api/auth/login` | 已接 | 已实现 |
| Auth | 当前用户 | GET | `/api/auth/me` | Bearer API，可用于查询身份 | 已实现 |
| Auth | 恢复及续期 | POST | `/api/auth/refresh` | 初始化与 Bearer 续期 | 已实现 |
| Auth | 退出及撤销 | POST | `/api/auth/logout` | Settings 确认退出 | 已实现 |
| Habits | 查询习惯定义 | GET | `/api/habits` | 已接 | 已实现 |
| Habits | 新增习惯 | POST | `/api/habits` | 已接 | 已实现 |
| Habits | 编辑习惯 | PUT | `/api/habits/{habit_id}` | 已接 | 已实现 |
| Habits | 删除习惯 | DELETE | `/api/habits/{habit_id}` | 已接 | 已实现 |
| Habits | 日期范围内打卡 | GET | `/api/habits/checkins` | 已接 | 已实现 |
| Habits | 设置／取消当天打卡 | PUT | `/api/habits/{habit_id}/checkins/{checkin_date}` | 已接 | 已实现 |
| Plans | 查询单日或日期范围 | GET | `/api/plans` | 已接范围查询 | 已实现两种 |
| Plans | 新增计划 | POST | `/api/plans` | 已接 | 已实现 |
| Plans | 编辑／设置完成状态 | PATCH | `/api/plans/{plan_id}` | 已接 | 已实现 |
| Plans | 删除计划 | DELETE | `/api/plans/{plan_id}` | 已接 | 已实现 |
| Tasks | 查询任务 | GET | `/api/tasks` | 已接 | 已实现，需库版本 2 |
| Tasks | 新增任务 | POST | `/api/tasks` | 已接 | 已实现，需库版本 2 |
| Tasks | 编辑／改期／设置状态 | PATCH | `/api/tasks/{task_id}` | 已接 | 已实现，需库版本 2 |
| Tasks | 删除任务 | DELETE | `/api/tasks/{task_id}` | 已接 | 已实现，需库版本 2 |
| Dashboard／History | 实时统计、当日详情 | — | 复用已有资源请求 | 浏览器聚合 | 无专用端点，建议继续复用 |
| History | 按日查询快照 | GET | `/api/history/snapshots/{date}` | 已接入 | 已实现，启动要求库 v4 |
| History | 创建不可变快照 | POST | `/api/history/snapshots` | 已接入 | 已实现，启动要求库 v4 |
| Settings | 查看账户 | GET | 复用 `/api/auth/me` | 从已验证 Auth Store 读取 | 已实现 |
| Settings | 读取偏好 | GET | `/api/me/preferences` | 待接入 | 已实现 |
| Settings | 保存偏好 | PATCH | `/api/me/preferences` | 待接入 | 已实现 |

## 3. 已实现接口：兼容基线

约定：未列出的 path、query 或 body 表示不需要；写入有正文时使用 `Content-Type: application/json`。表中路径变量是 path 参数，其余查询参数单列。以下 JSON 是虚构的合法形状示例，令牌占位值不能用于实际请求。`204` 无响应正文，当前客户端对删除严格检查该状态码。

### 服务与认证

登录、续期和退出经统一请求层调用，路由守卫等待首次会话恢复。Settings 读取同一认证 Store。见 [API 客户端](../frontend/src/utils/apiClient.ts)、[认证 Store](../frontend/src/stores/auth.ts)和[后端路由](../backend/app/routers/auth.py)。

| 方法与路径 | JWT | Query | 请求 JSON | 成功响应 | 常见错误 |
| --- | --- | --- | --- | --- | --- |
| GET `/` | 否 | — | — | `200` `{"message":"Hello LifeOS"}` | — |
| GET `/api/health` | 否 | — | — | `200` `{"status":"ok"}`；只验证进程能响应，未查询数据库 | — |
| POST `/api/auth/register` | 否 | — | `username`、`nickname`、`password`、`confirm_password` | `201` User 公开对象 | `409` 用户名已存在；`422` 无效字段或两次密码不一致 |
| POST `/api/auth/login` | 否 | — | `username`、`password`、可选 `cookie_session`、`remember_me`，后两项默认 false | `200` `access_token`、`token_type:"bearer"`、`user`。Cookie 模式另外发 `Set-Cookie` | `401` 凭据错误；`403` 来源不可信；`422` 参数无效 |
| POST `/api/auth/refresh` | 否，使用 Cookie | — | 可选 `session_id` | `200` 同登录响应正文，轮换 Cookie | `401` Cookie 缺失或会话失效；`403` 来源不可信；`409` 并发轮换或会话不匹配 |
| POST `/api/auth/logout` | 优先使用带 `sid` 的 Bearer，或使用有效 Refresh Cookie | — | 可选 `session_id`，只校验目标是否一致 | `204` 确认目标已撤销并清除可安全清除的 Cookie | `401` 凭据缺失或无法验证；`403` 来源不可信；`409` 会话冲突；`503` 撤销未确认 |
| GET `/api/auth/me` | 是 | — | — | `200` User 公开对象 | `401` 缺失、无效或过期凭据，或用户／会话已不可用 |

```json
{"username":"demo_user","nickname":"示例用户","password":"example-only","confirm_password":"example-only"}
```

```json
{"username":"demo_user","password":"example-only"}
```

```json
{"id":42,"username":"demo_user","nickname":"示例用户"}
```

```json
{"access_token":"<JWT>","token_type":"bearer","user":{"id":42,"username":"demo_user","nickname":"示例用户"}}
```

- 后端用户名长度 1–50，按传入值精确查询；前端表单去除首尾空白，后端用户名 Schema 未统一去空白。昵称后端去空白、1–30 字符、允许重名；旧用户没有昵称时 `nickname` 回退用户名。注册响应需回显前端提交的规范化用户名和昵称，注册成功后切回登录表单，无自动签发。密码只要求非空并校验两次一致；不要把未来密码策略写成当前实现。
- JWT 使用 HS256，配置范围 1–30 分钟，默认 30 分钟。浏览器 Cookie 模式签发的 JWT 含 `sid`，API 同时校验会话归属、撤销和过期状态。撤销后旧 JWT 的新请求立即得到 Bearer `401`。无 `sid` 的历史和 CLI JWT 仍按原签发期限验证。
- Refresh Cookie 只通过 `Set-Cookie` 传递。正常模式的服务端空闲／绝对期限是 2／12 小时，Cookie 为会话 Cookie。自动登录的对应期限为 7／30 天，Cookie 的 `Max-Age` 每次按剩余绝对期限计算。仅成功且标记为活动的业务请求延长空闲期限。
- Cookie 登录、续期、退出要求精确的可信 `Origin`，由 `AUTH_TRUSTED_ORIGINS` 配置。旧客户端省略 Cookie 模式及 Origin 时仍可登录。所有认证响应设置 `Cache-Control: no-store`。Refresh 的缺失 Cookie 响应附 `X-LifeOS-Session: missing`；Refresh 的 `401/409` 和 Logout 的 `409` 均不设置 Cookie。Cookie 安全属性、跨标签页与部署约束见 [ADR 0002](adr/0002-cookie-refresh-sessions.md)。
- 退出用已验证 JWT 的用户及 `sid` 定位目标，或在该凭证不可用时使用可验证的当前 Refresh Cookie。`session_id` 与可信目标不一致时返回 `409`，无状态变更。退出使用事务，提交后才回传 `X-LifeOS-Logout: revoked` 或 `already-revoked`。已撤销会话仍须有可验证凭据才可确认幂等退出。旧 Bearer 和 Refresh Token 随服务端会话撤销而失效。
- 如果可信 Bearer 和 Cookie 指向不同会话，服务端只撤销 Bearer 指向的会话，返回带上述确认头的 `409`，保留另一会话的 Cookie。无确认头的 `409` 表示目标校验冲突。`401`、`403` 和 `503` 均不会清除 Cookie 或确认撤销。
- 前端先清除本标签页的登录状态。失败时记录本地退出和撤销未确认的诊断；本标签页刷新时不自动恢复，显式登录后清除标记。确认撤销后只广播目标会话的标识。同一会话的其他标签页退出，其他账号继续使用现有会话。

### Habits 与打卡

前端：[habits Store](../frontend/src/stores/habits.ts) 调用 `habitsApi`（[habitsApi.ts](../frontend/src/utils/habitsApi.ts) 转导出）；Habits 页、Dashboard、History 共用。后端：[habits Router](../backend/app/routers/habits.py)、[Schema](../backend/app/schemas/habit.py)。

| 方法与路径 | JWT | Query | 请求 JSON | 成功响应 | 常见错误 | 调用／Store |
| --- | --- | --- | --- | --- | --- | --- |
| GET `/api/habits` | 是 | — | — | `200` `Habit[]`，可空 | `401` | `list → loadMonth` 内部加载定义 |
| POST `/api/habits` | 是 | — | `{name,note?,createdAt}` | `201` `Habit` | `401/422` | `create → addHabit` |
| PUT `/api/habits/{habit_id}` | 是 | — | `{name,note?}`，未传、空或 null 的备注清除 | `200` `Habit` | `401/404/422` | `update → updateHabit` |
| DELETE `/api/habits/{habit_id}` | 是 | — | — | `204`，级联删除打卡 | `401/404` | `remove → removeHabit` |
| GET `/api/habits/checkins` | 是 | `start_date`、`end_date`，必填，含首尾 | — | `200` `HabitRecord[]`，只返回已完成行 | `401/422` | `listCheckins → loadMonth` |
| PUT `/api/habits/{habit_id}/checkins/{checkin_date}` | 是 | — | `{"completed":true}` 或 `false`，严格布尔 | `200` `HabitRecord`，回显实际设置的状态 | `401/404/422` | `setCheckin → toggleHabit` |

创建输入、创建／编辑响应、范围查询响应、取消打卡响应依次如下：

```json
{"name":"阅读","note":"每天十页","createdAt":"2026-11-01"}
```

```json
{"id":"8af0c5d4-244c-4ac7-a961-4a60a741944a","name":"阅读","note":"每天十页","createdAt":"2026-11-01"}
```

```json
[{"habitId":"8af0c5d4-244c-4ac7-a961-4a60a741944a","date":"2026-11-10","completed":true}]
```

```json
{"habitId":"8af0c5d4-244c-4ac7-a961-4a60a741944a","date":"2026-11-10","completed":false}
```

- 名称去空白后 1–30 字符，备注至多 60；没有备注时响应省略 `note`。`createdAt` 是业务日期：前端用浏览器当天，编辑不改。列表按 `created_on,id`，打卡按日期与习惯 ID 排序。Habit ID 目前是字符串路径参数，未知或其他用户的 ID 返回 `404`。
- 只在完成时存行，取消删除，缺行等同未完成；重复 PUT 同一值不翻转。范围前后颠倒、非严格日期均为 `422`。路由未限制打卡日期不得早于习惯创建日或晚于今天；新增限制必须与产品和前端协调。
- 习惯定义、实际打卡持久化；Pinia 按月份缓存请求，读取当月第一天前 364 日至月末（392–395 个日历日），支持跨月连续天数。不要把范围上限设为 31 天或 365 天。当前无统计 API。跨页面读取同一 Store，同次会话切账号清除缓存。

### Plans

前端：[plans Store](../frontend/src/stores/plans.ts) 使用 `apiClient.ts` 的 `plansApi`；Plans 页、Dashboard、History 共用。后端：[plans Router](../backend/app/routers/plans.py)、[Schema](../backend/app/schemas/plan.py)。

| 方法与路径 | JWT | Query | 请求 JSON | 成功响应 | 常见错误 | 调用／Store |
| --- | --- | --- | --- | --- | --- | --- |
| GET `/api/plans` | 是 | `date` 单日，或 `start_date` + `end_date` 含首尾，二选一 | — | `200` `PlanItem[]`，可空 | `401/422` | `list → loadMonth`；前端使用范围参数 |
| POST `/api/plans` | 是 | — | `{date,title,time?}`，`time` 可 null | `201` `PlanItem`，`done:false` | `401/422` | `create → addPlan` |
| PATCH `/api/plans/{plan_id}` | 是 | — | 非空子集 `{title?,time?,done?}`；`time:null` 清除，省略不改 | `200` 修改后的 `PlanItem` | `401/404/422` | `update → updatePlan`；`setDone → togglePlan` |
| DELETE `/api/plans/{plan_id}` | 是 | — | — | `204` | `401/404` | `remove → removePlan` |

```json
{"date":"2026-11-11","title":"复习","time":"09:30"}
```

```json
{"id":"e47bd100-7229-4b55-a5d8-56753046d9ab","date":"2026-11-11","title":"复习","time":"09:30","done":false}
```

```json
{"title":"复习笔记","time":null}
```

```json
{"done":true}
```

```json
[{"id":"e47bd100-7229-4b55-a5d8-56753046d9ab","date":"2026-11-11","title":"复习笔记","done":true}]
```

标题去空白后 1–40 字符；`time` 严格为 `HH:mm`，允许同日同时间多条，无时间时响应省略该字段、列表中排序靠后。服务端顺序为日期、是否无时间、时间、ID。新增使用当前工作日期；PATCH 不接受 `date`，也不接受 `title:null`、`done:null`、空对象或其他未声明字段；`done` 要求严格布尔值。重复提交同一 `done` 不会反转。其他用户的计划 ID 返回 `404`。

### Tasks：前后端已接入

现有调用链：页面／表单 → [tasks Store](../frontend/src/stores/tasks.ts) → [统一请求层](../frontend/src/utils/apiClient.ts) → FastAPI → SQLite；Dashboard、History 通过 [useDailyRecord.ts](../frontend/src/composables/useDailyRecord.ts) 使用同一 Store。新增使用服务端 ID，刷新恢复会话后重新加载，退出或换账号时清空旧账号的缓存。表单校验标题去空白后 1–40、备注最多 60，优先级 `high|medium|low`，状态 `todo|doing|done`；默认 `medium/todo`。完成按钮把未完成设为 `done`，已完成再点回 `todo`，表单可明确选择三态。待完成含 `todo/doing`；已安排组先未完成、再按截止日、优先级，未安排组先未完成、再按优先级。逾期只在未完成且截止日早于浏览器当地今天时显示；等于今天显示今天，`due` 为空单独分组，均不另设状态。

| 方法与路径 | Query | 请求 JSON | 成功响应 | 常见错误 | 前端接入位置 |
| --- | --- | --- | --- | --- | --- |
| GET `/api/tasks` | — | — | `200` `TaskResource[]`，可空 | `401` | `fetchTasks` 调用 `tasksApi.list`，供 Tasks、Dashboard、History 共用 |
| POST `/api/tasks` | — | `{title,priority?,status?,due?,note?}` | `201` `TaskResource` | `401/422` | `tasksApi.create → addTask` |
| PATCH `/api/tasks/{task_id}` | — | 非空子集 `{title?,priority?,status?,due?,note?}` | `200` 更新后的 `TaskResource` | `401/404/422` | `tasksApi.update → updateTask/toggleTask` |
| DELETE `/api/tasks/{task_id}` | — | — | `204` | `401/404` | `tasksApi.remove → removeTask` |

四条路由都需要 Bearer JWT，归属取自 `CurrentUser`。[Router](../backend/app/routers/tasks.py)／[Schema](../backend/app/schemas/task.py)／[模型](../backend/app/models/task.py)。以下分别是 POST 请求、201 响应、PATCH 请求、清除截止日的 PATCH 请求。GET `200` 返回该响应对象的数组，空列表为 `[]`；PATCH `200` 返回相同完整形状；DELETE `204` 无正文。

```json
{"title":"整理笔记","priority":"high","status":"todo","due":"2026-11-11","note":"第二章"}
```

```json
{"id":"2dd361cb-94df-49f5-8889-8a5e945c31c1","title":"整理笔记","priority":"high","status":"todo","due":"2026-11-11","note":"第二章","created_at":"2026-11-11T01:30:00Z","updated_at":"2026-11-11T01:30:00Z"}
```

```json
{"due":"2026-11-12","status":"doing","note":null}
```

```json
{"due":null}
```

- 服务端生成 UUID v4；默认 `priority=medium`、`status=todo`、`due/note=null`。标题去空白后 1–40 字符，备注去空白后最多 60，空备注归一化为 `null`。`due` 只接受严格 `YYYY-MM-DD` 或 `null`；不进行时区换算。请求拒绝未知字段，包括 `id`、`user_id` 和审计时间。响应不公开 `user_id`，固定返回可空的 `due/note` 和 UTC 的 `created_at/updated_at`（RFC 3339，`Z`）。
- GET 按 `created_at ASC, id ASC` 返回完整的本人集合，包含无截止日任务并设置 `Cache-Control: no-store`。未找到的字符串 ID 和属于他人的 ID 都返回 `404 {"detail":"任务不存在"}`。认证和参数错误沿用 `401` Bearer、`422 {"detail":"请求参数无效"}`。
- PATCH 省略字段保留原值，显式 `due:null` 或 `note:null` 清除，其他字段不可为 null，空对象返回 422。状态由客户端显式设置，重复相同状态不会翻转；每次成功 PATCH 刷新 `updated_at`，`created_at` 保持不变。没有任务状态变更历史。

#### C1 前端接入与回归

1. [config/api.ts](../frontend/src/config/api.ts) 加入列表和单项路径；[apiClient.ts](../frontend/src/utils/apiClient.ts) 复用 Bearer、超时、`requestJson`、`requestNoContent`，在 API 边界验证 Task DTO；[types/index.ts](../frontend/src/types/index.ts) 分开网络 DTO（`due/note: string|null`、UTC 审计字段）与现有 UI `Task`（可选字段），把响应 `null` 转成 `undefined`。PATCH 请求类型独立支持省略与显式 null。
2. [tasks.ts Store](../frontend/src/stores/tasks.ts) 添加带加载、错误、重试的单账户列表。CRUD 只使用后端 ID 和确认后的完整响应，不自动重试结果未知的 POST。退出或换账号时同步清空列表、读写状态，给读写捕获当前会话标记，取消或丢弃晚到的旧会话响应。复用现有请求层的过期 401 保护。
3. [TasksView.vue](../frontend/src/views/TasksView.vue) 和 [TaskFormCard.vue](../frontend/src/components/tasks/TaskFormCard.vue) 等待异步结果；清空 `due/note` 转换为 `null`，局部更新未触碰字段时省略。完成按钮计算明确目标状态再发 PATCH；复用当前分组、[compareTasks](../frontend/src/utils/tasks.ts) 排序和当地日期逾期规则。失败保留草稿和原数据。
4. [useDailyRecord.ts](../frontend/src/composables/useDailyRecord.ts) 把 Tasks 加入就绪、错误和重试，供 Dashboard 和 History 共用；`getTasksByDate` 仍仅匹配 `due === date`。联调验收移期后旧日期扣减、新日期增加；清除日期后不计入任何一天，仍显示在 Tasks 的未安排组。加载失败不可显示为 0%。
5. Playwright 通过隔离服务的真实 API 创建任务，覆盖刷新持久化、换账号、晚到请求和统计日期。重置夹具先删隔离库的 `tasks`，再删 `users`。既有会话任务不会自动导入。

### History：实时聚合与手动快照

现有 [HistoryView.vue](../frontend/src/views/HistoryView.vue) 将浏览月份游标与选中工作日期分开，月历和当日详情读取 `useDailyRecord`；数据未就绪时月历日率为 `null`。实时数据使用当前习惯定义和按日打卡、计划的 `date`、任务的 `due`。改变截止日、补录或删除会重算相应日期。[historySnapshots Store](../frontend/src/stores/historySnapshots.ts) 通过真实 API 保存、查询并按会话缓存服务端快照；刷新或重登后重新 GET。快照使用服务端冻结的条目和统计，不替换实时月历或当前详情，不显示动态逾期。

后端已实现以下接口，前端联调待独立批准。两个接口需要 Bearer Access JWT，响应返回 `Cache-Control: no-store`；无效或缺失认证返回 `401` 和 `WWW-Authenticate: Bearer`。

| 方法与路径 | Query | 请求 JSON | 成功响应 | 常见错误 | 前端接入位置（建议） |
| --- | --- | --- | --- | --- | --- |
| GET `/api/history/snapshots/{date}` | — | — | `200` `HistorySnapshotResource` | `404` 当日无本人快照；`422` 日期无效 | `historySnapshotsApi.get → historySnapshots`；选中日期时读取 |
| POST `/api/history/snapshots` | — | 仅 `{date}` | `201` `HistorySnapshotResource` | `409` 同用户同日期已存在；`422` 日期、字段无效或日期在未来 | `historySnapshotsApi.create → saveSnapshot`；手动点击 |

```json
{"date":"2026-11-11"}
```

```json
{
  "id":"1e763468-0fc3-43b2-82d2-3a09d5accdad",
  "date":"2026-11-11",
  "created_at":"2026-11-11T09:30:00Z",
  "schema_version":1,
  "record":{
    "date":"2026-11-11",
    "habits":[{"id":"8af0c5d4-244c-4ac7-a961-4a60a741944a","name":"阅读","createdAt":"2026-11-01","completed":true,"streak":2}],
    "plans":[{"id":"e47bd100-7229-4b55-a5d8-56753046d9ab","date":"2026-11-11","title":"复习","done":true}],
    "tasks":[{"id":"2dd361cb-94df-49f5-8889-8a5e945c31c1","title":"整理笔记","priority":"high","status":"todo","due":"2026-11-11"}]
  },
  "summary":{
    "habits":{"done":1,"total":1,"rate":100},
    "plans":{"done":1,"total":1,"rate":100},
    "tasks":{"done":0,"total":1,"rate":0},
    "overall":{"done":2,"total":3,"rate":67}
  }
}
```

- `record` 是创建时数据库中本人可查的完整 `DailyRecord` 副本，不包含所有者、令牌、动态逾期或任务审计时间。无内容的 `note`、`time` 省略，任务 `due` 必有且等于快照日期。习惯连续天数从选中日向前计，包含当天，最多 365 天，遇首个未打卡日停止。源记录删除后仍按保存的 JSON 返回。
- `date` 用严格的 `YYYY-MM-DD`，`created_at` 为 UTC 保存时间，`schema_version` 为 `1`。允许保存过去和今天，按服务端 Asia/Shanghai 工作日判断未来日期；合法未来日仍可 GET（没有就返回 404）。补存只冻结保存时资料，不能还原过去当时的状态。空快照的三个列表为空，四组统计均为 `{done:0,total:0,rate:0}`；非空完成率按完成数除以总数四舍五入，`overall` 按所有条目计数合并计算。
- 重复创建返回 `409`，已有记录不覆盖。无列表、自动生成、PATCH 或 DELETE。错误响应为 `{"detail":"…"}`，不应依赖文案做分支。SQLite 繁忙或锁超时返回 `503`，其他受控存储错误返回 `500`。前端遇到冲突或提交结果未知时先 GET 核对，查询失败与 `404` 分开显示。成功后使用服务端返回值，实时月历不使用快照。见 [D1 设计](features/history/DESIGN.md)。

## 4. Settings 后端契约

### Settings：用户偏好

Preferences API 已实现，前端接入待批准。两个接口都通过 `Authorization: Bearer <JWT>` 识别当前账号，成功响应带 `Cache-Control: no-store`。本期仅支持周起始日，`0` 为周日，`1` 为周一。

| 方法与路径 | Query | 请求 JSON | 成功响应 | 常见错误 | 前端接入位置（建议） |
| --- | --- | --- | --- | --- | --- |
| GET `/api/me/preferences` | — | — | `200`，无记录时返回 `{"week_start":1,"updated_at":null}`，读取不建行 | `401/500/503` | `preferencesApi.get` |
| PATCH `/api/me/preferences` | — | `{"week_start":0}`，只接受严格整数 0 或 1 | `200`，返回该次提交保存的完整偏好 | `401/422/500/503` | `preferencesApi.update` |

```json
{"week_start":0,"updated_at":"2026-11-12T04:00:00Z"}
```

- 首次 PATCH 插入，后续 PATCH 更新同一行。同账号并发写入以最后一次成功提交为准，每次成功保存都生成服务端 UTC 时间戳，RFC 3339 格式以 `Z` 结尾。已有记录的 GET 和成功 PATCH 使用相同的响应形状。
- PATCH 拒绝布尔、字符串、浮点数、null、缺少 `week_start` 及额外字段，包括 `user_id` 和 `updated_at`。无效请求为 `422`，无有效身份为 `401` 并附 `WWW-Authenticate: Bearer`。SQLite 锁超时为 `503`，其他受控存储失败为 `500`。错误正文沿用 `{"detail":"…"}`。
- 后续联调时按账号管理缓存。写入结果未知时先 GET 核对，账户资料继续使用 `/api/auth/me`。History 仅用周起始日决定表头顺序和月首占位。

## 5. 数据模型与迁移

主键延续现有兼容边界：用户是整数 PK，所有权 FK 同型；新的独立业务资源与 Habit、Plan 一致，由服务器生成 UUID 字符串。偏好用 `user_id` 主键，打卡继续用复合主键。不要为「统一」重写旧 ID，测试或旧数据里也可能已有非 UUID 形状的习惯／计划 ID。

| 模型／表 | 当前或建议字段 | 约束、查询与删除 |
| --- | --- | --- |
| `User / users`（现有） | `id Integer`、`username String(50)`、`nickname String(30) nullable`、`password_hash String(255)`、`created_at/updated_at DateTime` | 用户名唯一索引；昵称可重复；旧昵称为空使用用户名。仅返回公开字段。现有时间戳由 DB 默认生成、ORM 写入时更新；当前无删号 API，不能假设会自动清除所有子表。 |
| `Habit / habits`（现有） | `id String(36)`、`user_id Integer`、`name String(30)`、可空 `note String(60)`、`created_on Date` | FK → users，现有 `user_id` 索引；没有启用／归档字段；删除该行级联打卡。 |
| `HabitCheckin / habit_checkins`（现有，对应 TS `HabitRecord`） | `habit_id`、`checkin_date Date` | 复合 PK `(habit_id,checkin_date)`，FK → habits，`ON DELETE CASCADE`。行存在即完成，所有权通过 Habit 连接判断；无需冗余 `user_id` 或 `completed` 列。保持现有索引，实测范围查询需要时再加。 |
| `Plan / plans`（现有） | `id String(36)`、`user_id Integer`、`plan_date Date`、`title String(40)`、可空 `time String(5)`、`done Boolean` 默认 false | FK → users；现有 `(user_id,plan_date)` 索引；同日期、同时间不加唯一约束；按所有权硬删除，已有快照仍保存副本。 |
| `Task / tasks`（版本 2） | `id UUID 字符串`、`user_id Integer`、`title String(40)`、`priority String(6)`、`status String(5)`、可空 `due Date`、可空 `note Text`、UTC `created_at/updated_at` | FK → users，不级联删除；`(user_id,due)` 索引；枚举 CHECK 与 Schema 双校验；同日同标题可重复。按用户硬删除，不存 `overdue` 或日率。 |
| `HistorySnapshot / history_snapshots`（版本 4） | `id UUID 字符串`、`user_id Integer`、`record_date Date`、`schema_version Integer`、`payload JSON`（`record` 和 `summary`）、UTC `created_at` | FK → users（数据库删除账户时级联）；唯一 `(user_id,record_date)` 同时作为查找索引。不为 JSON 内源 ID 加 FK，无快照编辑／删除接口。 |
| `UserPreference / user_preferences`（版本 5） | `user_id INTEGER`、`week_start INTEGER`、`updated_at` UTC DATETIME，均非空 | `user_id` 同为 PK 和 FK → users，删除用户时级联。CHECK `week_start IN (0,1)`。默认周一由 GET 提供。 |

现有引擎每个连接启用 `PRAGMA foreign_keys=ON`。快照的用户外键级联是数据库约束，D1 没有增加删除账户的接口；其他资源的删除规则见各表。SQLite 的 `VARCHAR(n)` 本身不会约束长度，仍以 Schema 校验为准。

### 当前版本与部署顺序

| `user_version` | 识别与处理 |
| --- | --- |
| 0 | 通过表、列和关键约束识别空库、早期仅 `users` 的库或既有四表库；旧库缺 `nickname` 时追加可空列。其他表集合或不匹配结构拒绝升级。 |
| 1 | 原有四表基线：`users`、`habits`、`habit_checkins`、`plans`。旧数据不重写，昵称为空仍回退到用户名。 |
| 2 | 在版本 1 上新增 `tasks`、外键、枚举 CHECK 和 `(user_id,due)` 索引。 |
| 3 | 新增 `auth_sessions`、`auth_refresh_uses`，不更新原五张表。 |
| 4 | 仅新增 `history_snapshots`，不改原七张表。 |
| 5 | 仅新增 `user_preferences`，保留原八张表，含 History 快照。当前后端启动要求 v5，真实开发库仍为 v3。 |

[迁移模块](../backend/app/db/migrations.py)使用固定 SQL，在 `BEGIN IMMEDIATE` 内检查版本及结构、执行逐版变更和外键检查，最后一次提交；失败回滚整次升级，重跑已完成的版本不重复建表。应用启动只验证结构和版本；显式调用的 `init_db()` 委托同一迁移器，供既有隔离夹具使用。不存在由新增 ORM 模型触发的启动 `create_all()`。Playwright 的 `application_id` 与迁移版本独立。详见 [ADR 0001](adr/0001-sqlite-versioned-migrations.md)。

### 开发库升级和恢复（迁移操作手册）

当前开发库仍为 v3。以下为显式升级模板，使用前须另行批准并验证与 v3 匹配的回退应用及备份。当前迁移器会按顺序执行 v4 和 v5。

先停止使用该库的 FastAPI、种子脚本及其他写入者，确认应用指向目标库。在 `backend/` 执行以下 PowerShell 命令；`--database` 必须显式传入，已有库必需提供一个不存在的备份路径。备份含账号哈希和业务数据，应存放在受控目录，勿提交到 Git。

```powershell
$lifeosBackup = Join-Path $env:LOCALAPPDATA ("lifeos-before-v5-{0}.sqlite" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
& './.venv/Scripts/python.exe' -m scripts.migrate --database ./lifeos.db --backup $lifeosBackup
# 升级命令退出码为 0 后，单独执行只读校验，再启动新版应用。
& './.venv/Scripts/python.exe' -m scripts.migrate --database ./lifeos.db --check
```

CLI 先用 SQLite Backup API 复制并对备份执行 `quick_check`，然后才升级。新隔离库可通过 `--database` 指定不存在的文件（父目录需已存在，不传 `--backup`）。升级失败保持原版本与数据；保留备份并查明原因，不手工改版本号。若升级已提交、随后需要恢复，先停止写入并保全升级后的数据库（含未合并的日志），把备份复制到**另一个不存在的路径**；用与备份版本匹配的应用和 `DATABASE_URL` 验证原有业务数据和认证后，再经确认切换。备份不会包含升级后新增的快照或其他写入；本阶段不提供自动降级或覆盖原库的命令。

### Tasks 开工前的迁移决策（第一批只读评估，历史）

1. `main.py` 导入全部模型，再在启动时调用 `init_db()`；一旦注册 `Task`，现有全量 `create_all()` 就会自行建 `tasks`，绕过版本检查。建议先收窄旧初始化的建表范围，或将其整体纳入显式迁移入口；迁移未完成时，新版本应报出所需版本，不在启动时悄悄补表。`users.nickname` 现为可空兼容列，缺列时补列、旧值为空时 API 回退用户名；须确定由哪一个入口负责，保留旧用户 ID、哈希和回退行为。
2. 单 SQLite 文件、单一迁移入口和线性版本下，`PRAGMA user_version` 可用于记录版本。开发库先前只读检查为 `0`；`0` 不代表空库。迁移应区分空库、缺昵称的旧库、已有四表及未知／半成品结构；版本号不代替结构检查。`application_id` 是 Playwright 的独立隔离标记，不应复用。若后续需要多个迁移分支或跨数据库，再评估专用工具。
3. 建议先暂停业务写入，使用 SQLite Backup API 备份，并验证备份可打开。用同一个连接启用外键，在 `BEGIN IMMEDIATE` 内复核版本与结构、执行 DDL、检查外键并更新 `user_version`，一次提交；遇到锁冲突、结构不符或异常应中止，事务失败保留原版本。隔离副本须演练空库、旧库、有真实结构的样本、重复执行、未知版本和故障回滚，并核对原四表行数、主键、用户归属、密码哈希和完整性检查。加法迁移如兼容可先回退应用并保留新表；必要时恢复备份，先保全并核对迁移后产生的写入。部署与恢复方案获批后才能接触开发库。

## 6. 日期、权限、错误和统计

### 日期和时区

- 业务日期沿用 `YYYY-MM-DD`、Pydantic `WorkDate` 与 SQLAlchemy `Date`，数据库往返保持日历标签。对应 `created_on`、`checkin_date`、`plan_date`、`due`、`record_date`。不要用 `new Date("YYYY-MM-DD")` 再转 UTC、也不要用 `toISOString().slice(0,10)` 生成用户工作日。前端应复用 `utils/date.ts` 的本地日历函数。
- 计划时间 `HH:mm` 是可空的当地钟点，目前用 `String(5)` 保持 API 原样；不附时区、不和日期合成 UTC 时间戳。新审计时间使用 UTC，JSON 返回 RFC 3339（如 `2026-11-11T01:30:00Z`）；SQLite 不保留通用时区语义，应在应用层规范 UTC 的写读。旧 User 字段不改变 API（未公开）。
- 日区间含首尾。补录将打卡写入请求指定日期、计划创建到指定日期；不以服务器的 UTC「今天」替代，现有接口也没有未来日禁写规则。Task 改期改的是归属日期，未安排无日归属。逾期始终按浏览器当地今天显示。跨时区、跨午夜、闰日、跨月测试用不同 UTC 日期和当地日期的案例；跨设备「今天」的一致口径待产品决定，不预先增加用户时区字段。

### 认证和用户隔离

- 路由通过 `CurrentUser` 获取身份；查、改、删及范围查询都带用户约束，打卡通过所属习惯约束。新接口不能接受客户端的 `user_id`，旧 Auth／Habits 部分 Schema 可能忽略额外字段，但所有权仍取 JWT；是否统一拒绝旧请求额外字段是兼容性决策。
- 资源不存在或属于别人统一 `404`，避免泄漏资源存在；仅在身份有效且确有独立权限策略时用 `403`。凭据缺失、无效或过期 `401`，保留 `WWW-Authenticate: Bearer`。私有 GET 不缓存。禁止将密码、哈希、完整令牌、原始异常或他人 ID 暴露给客户端或日志。
- 双账号用真实签发的 JWT 检查：A 列表不含 B；A 不能用 B 的 ID 改删或打卡；同日快照各自拥有，读取 A 的日历不能得到 B 的副本；偏好写入 A 后 B 仍保持自己的值或默认。应断言失败后数据库中 B 的数据未变。生产需要独立密钥与配置校验，续期、撤销、多标签页与密码策略待确认。

### 兼容的错误格式

现有标准是 `{"detail":"可公开的字符串"}`，请求校验由 [common Router](../backend/app/routers/common.py) 转为静态 `422`，不回显输入。反序或缺少日期参数也已有 `422`。未处理异常尚无统一 JSON；前端只读字符串 `detail` 和 HTTP 状态，不能直接改成嵌套对象或 FastAPI 的字段错误数组。

建议新增稳定机器码 `code`，保留顶层 `detail:string`；如未来确需字段错误，另加可选 `errors`（只含安全字段名及稳定码，不含原始值、密码、上下文或堆栈）。UI 分支依赖状态码或 `code`，不匹配本地化文案。

```json
{"detail":"开始日期不能晚于结束日期"}
```

```json
{"code":"snapshot_exists","detail":"该日期已有历史快照"}
```

| HTTP | 建议 code 示例 | 用途／兼容 |
| --- | --- | --- |
| 400 | `invalid_operation` | 合法结构但违反新业务规则时才用；现有非法日期／组合仍为 422。目前没有明确需要在新 MVP 使用 400 的操作。 |
| 401 | `unauthorized`／`invalid_credentials` | 缺失或过期 JWT、登录失败；保留认证头和现有会话清理语义。 |
| 403 | `forbidden` | 已认证但受权限策略禁止；现有资源隔离仍以 404 隐藏。 |
| 404 | `not_found` | 对象不存在、非归属，或本人该日无快照。 |
| 409 | `username_taken`／`snapshot_exists` | 数据库唯一约束冲突；不能把所有完整性异常当重复。 |
| 422 | `validation_error` | 格式、枚举、日期范围、空 PATCH、类型校验；返回安全静态说明。 |
| 500 | `internal_error` | 统一安全通用消息，内部日志记录可追踪上下文但不记录敏感输入。 |

客户端目前只对 Auth 响应做基本结构校验，Habits／Plans 成功响应主要靠 TS 泛型；`AbortSignal.timeout(15000)` 限时，正文解析失败可能落入「响应无效」。后续应分清连接／超时、正文结构、业务拒绝与未知写入结果。写入断线可能已提交：同值 PUT／PATCH 可在确认语义后重放；普通创建 POST 不自动盲重试，先重读或由用户决定是否重试；幂等键和并发编辑覆盖规则另行确认。

### 统计分工

- 后端保存原始定义、实际打卡、计划、任务及不可变快照。Dashboard／History 的实时日率、分组完成数、逾期不新增独立统计接口。统一用 [useDailyRecord.ts](../frontend/src/composables/useDailyRecord.ts) 与 [stats.ts](../frontend/src/utils/stats.ts)，避免页面自己重新定义。History 月历是实时视图，不以快照补位。
- 当前日分母是所有当前习惯定义（包括业务日期早于习惯创建日）、该日计划、截止日恰等于当日的任务；完成数分别为打卡、`done=true`、`status=done`。总体率先合并所有条目的分子和分母再 `Math.round(done / total * 100)`，分母 0 得 0；未加载或失败不能当空数据。删除习惯会使实时历史分母变化。
- Habits 连续天数含所选日、最多 365 天；七日指标含所选日，对每日已取整的习惯完成率求平均再取整。快照若保存 `streak`，只在创建时按批准的同一规则算并冻结；其余快照统计如需展示，从冻结内容按该版本规则算，不查询当前源表。以后确有规模或跨端一致性需求再设计服务端统计，与前端共用语义样例。

## 7. 联调顺序、测试与验收

第一批兼容回归、Tasks 后端及 C1 前端联调已通过隔离测试；开发库在单独获批的阶段升级。未实施的后续工作仍需另行确认。

| 顺序／依赖 | 后端工作 | 前端工作 | API／数据库测试 | Playwright 联调验收 |
| --- | --- | --- | --- | --- |
| 1 · B：Auth 与错误兼容；无新功能依赖 | 锁定 register/login/me 的返回、鉴权及错误；评审生产密钥、未处理异常、过期和退出边界 | 请求层响应校验、重试提示及过期处理；评审多标签页，保留 Bearer 与现有恢复体验 | 注册与冲突、无效密码、token 缺失/过期/用户不存在、公开字段、401 认证头及错误脱敏 | 登录与刷新恢复、注册、凭据失败和过期、验证服务暂不可用、切账号后旧 401 不清除新会话 |
| 2 · B：Habits 与 Plans 回归；依赖 1 的兼容定义 | 保留当前表和接口，锁定日期、可空字段、204、归属与错误；仅修确认的缺口 | 延续月缓存和写入反馈；验证无数据、失败重试和迟到响应 | Habits 范围含端点、跨月连续天数取数、重复打卡与取消、级联；Plans 单日／区间、同时间、PATCH 省略与 null、重复完成；双账号与日期边界 | 实际登录下 CRUD／打卡、刷新保留、History 与 Dashboard 更新；模拟失败后可以重试且不显示虚假 0% |
| 3 · C：Tasks | 已实现并验证版本 2、Schema、四条路由、服务端 UUID、所有权与事务；开发库已升级 | 单一 Tasks Store 接 API，支持加载失败和写入状态，并加入每日数据准备条件；E2E 夹具通过 API 创建 | 已验证空与有数据的列表、CRUD、重启后保留、三态／优先级、空值／省略、改期与清除、双账号、迁移空库与旧库 | 已验证筛选、排序、逾期、刷新持久化及 Dashboard、History 月历和当日详情的日期联动 |
| 4 · D：History 快照；依赖 2、3 及快照语义批准 | 增加快照表、按日 GET／创建 POST、事务一致读、唯一冲突及冻结内容 | 读写快照与实时日历分离，区分无记录、错误和冲突，读取保存结果 | 同日并发仅一条 201、另一条 409；双账号同日独立；空内容合法；源数据修改、删除或任务改期后副本不变 | 手动保存、刷新后能打开；修改／删除源条目后实时仍更新，历史快照保持旧内容；查看快照不改变月历 |
| 5 · D：Settings 偏好；v5 迁移接在 History v4 后 | 已实现一用户一行偏好及 GET／PATCH，默认值不落库 | 认证后加载、保存错误保留旧值、切号清理，继续用 Auth Store 退出 | 默认无行、严格校验、双账号、重启、并发和失败回滚 | 周日起始保存后刷新仍有效，直接断言 History 表头与首周占位；另一个账户仍是自己的设置，退出不泄漏偏好 |

测试执行约定（供实施阶段使用，本轮未执行）：

- 在 `backend/` 使用现有环境运行 `./.venv/Scripts/python.exe -m unittest discover -s tests`。现有 [test_auth.py](../backend/tests/test_auth.py)、[test_habit_api.py](../backend/tests/test_habit_api.py)、[test_plan_api.py](../backend/tests/test_plan_api.py) 使用隔离引擎和依赖覆盖；新 API 测试延续此模式。迁移、唯一性竞争或跨进程测试用独立临时 SQLite 文件、实际约束和连接，必要时显式覆盖 `DATABASE_URL`，在导入或启动 app 前确认目标。严禁启动会指向 `backend/lifeos.db` 的测试服务。
- [E2E 运行器](../frontend/tests/e2e/fixtures/run.mjs)沿用独立 SQLite、单 worker、固定工作日期和真实登录；见 [E2E 手册](../frontend/docs/E2E_TESTING.md)。[任务夹具](../frontend/tests/e2e/fixtures/tasks.ts)通过真实 API 创建数据，重置测试库按外键顺序先清任务再清用户。
- 前端联调在 `frontend/` 运行 `npm test`、`npm run type-check`、`npm run build` 与 `npm run test:e2e`；共享认证或日聚合变动时覆盖相关跨页面套件。[workspace E2E](../frontend/tests/e2e/functional/workspace.spec.ts) 断言任务刷新后保留、周起始偏好仍会重置。视觉候选独立审核。
- 每阶段交付记录实际运行的命令、结果、测试库位置或隔离方式、改动路径及仍未覆盖的项；跨浏览器或真机验收不能由 Chromium 报告代替。

### 第一批回归记录（2026-11-11）

- 在 `backend/` 将隔离运行器通过标准输入传给 `& './.venv/Scripts/python.exe' -B -`，用 `unittest.defaultTestLoader.discover("tests")` 收集。改动前 37/37 通过；改动后两次默认顺序、一次按测试 ID 逆序，各 40/40 通过，无跳过或夹具覆盖残留。每个 Auth 用例使用新的内存库；运行器将默认库指向临时目录，审计钩子拒绝连接目录外的 SQLite 文件。最终三轮共审计到 54 个临时文件目标，`backend/lifeos.db` 的前后 SHA-256 一致。未启动开发服务，未在开发库运行迁移；既有旧表昵称兼容用例仍只在内存运行。
- **A｜已有并通过。** Auth 保留注册 `201/409/422`、登录 `200/401/422` 和 `/me` 的公开字段／Bearer 会话恢复。默认 JWT 30 分钟，缺失、无效、过期令牌与错误登录返回 `401` 和 `WWW-Authenticate: Bearer`。登录及四条私有 GET 成功时 `Cache-Control: no-store`；`422` 的 `detail` 为字符串且认证校验不回显输入。Habits 六条及 Plans 四条均纳入回归：缺失资源或越权用 `404`，没有独立的 `403` 权限策略；两种删除均为 `204` 空正文。覆盖双账号隔离、失败后读回原状态、重复打卡／取消与级联、闰日和含首尾的 395 天窗口（也接受 396 天）、计划同日同时间独立条目、日期归属以及省略 `time` 与传 `null` 的区别。
- **B｜未发现已验证行为中需要修补的业务缺陷。** 测试只调整夹具与断言，未修改应用代码。
- **C｜留待确认。** 将 `no-store` 扩展到写响应或错误响应、增加机器错误码、统一 `500`、增加 `403` 策略、JWT 续期或撤销，以及为 Habits 增加范围上限均不纳入本批。浏览器刷新、Pinia、Vite 代理和 Playwright 未在本批重跑。

### Tasks 后端执行记录（2026-11-11）

- 在 `backend/` 用 `& './.venv/Scripts/python.exe' -B -` 执行标准输入中的隔离运行器；依次运行 `test_migrations` 和 `test_task_api` 的定向套件（17/17），以及 `unittest.defaultTestLoader.discover("tests")`（57/57，含既有 40 项）。审计钩子仅允许临时 SQLite 或内存库，双账号和全新应用、数据库连接重启验证通过。未运行开发库迁移、前端构建或 Playwright。

### Tasks 前端联调执行记录（2026-11-11）

- `npm test` 7/7，类型检查和构建通过；`npm run test:e2e` 49/49。隔离 SQLite 验证刷新后持久化、统计联动、双账号和错误恢复；未重跑后端单测，未改写开发库。

## 8. 开工前须确认

1. 第一批已完成兼容回归；生产密钥要求、错误格式扩展、认证寿命调整和重试策略仍需分别确认。Cookie、刷新令牌、撤销 API 均未纳入第一批。
2. Tasks 已完成开发库升级和前端联调；旧浏览器会话任务不自动导入。分页、通用幂等和编辑冲突策略留待出现实际需要时评估。
3. D1 已确认实时历史沿用当前习惯分母、允许补存过去、禁止保存未来日，由服务端在写事务中冻结内容。前端已接入，真实库升级仍待单独批准；归档或历史统计规则变化另议。
4. 确认账户删除及留存规则、设备时区一致性和发布前验收范围。偏好先限周起始日，账户资料编辑留后续。视觉候选 A1 继续单独由用户审核。
