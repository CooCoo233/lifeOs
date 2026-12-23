# LifeOS 后端 API 契约与开发交接

现行口径核对日期为 2026-11-28（北京时间）。旧接口章节保留兼容契约及早期测试记录。涉及版本化资源、写入、权限和部署时，先按下方导航选择对应版本，再核对 [Router](../backend/app/routers/api.py)、[Schema](../backend/app/schemas/) 和 [Service](../backend/app/services/)。接口已注册、客户端已接入和正式发布是三个独立状态。

## 现行接口导航

| 领域 | 现行契约和兼容边界 |
| --- | --- |
| 会话 | `/api/auth/*` 签发 Access JWT、读取身份、恢复轮换、退出撤销。隔离开发启动器设置 `LIFEOS_DEV_COOKIE_PORT`，开发 Cookie 为 `lifeos_refresh_dev_<对外端口>`。默认无该变量保持兼容名称，生产用 `__Host-lifeos_refresh`，继续校验 HTTPS Origin。直接前一代的 5 秒重放见 [ADR 0003](adr/0003-grace-window-idempotent-refresh.md)。现场重启验证见[当前状态](context/PROJECT_STATUS.md)。 |
| 规划 | [核心资源](#v10-第六批-api-集成)与[规划创建](#规划实体创建接入f-int-02c)。四类规划创建已接 core。关联走既有 PUT／DELETE，Plan–Task／Habit 的阶段受同 Plan 及账号约束。 |
| 任务与习惯 | [旧三态 Task](#tasks前后端已接入)遇到不能表达的扩展状态走升级 409。[新版任务创建](#新版-task-创建与即时完成f-int-02b)与[完成／重开、习惯来源](#v10-长期关联与打卡来源)使用服务端业务日和原操作收据。手动来源及其他任务来源独立。 |
| 日程与周期 | [旧日程](#plans)的 `/api/plans` 与 v2 长期 Plan 是不同实体。新版日计划读取及安排改期走[第六批接口](#v10-第六批-api-集成)。[周期接口](#v10-周期任务)的模板及安排首次创建已注册，界面仍有门禁，已有模板的执行生成已接。 |
| 历史与回收 | [实时历史、审计、冻结快照](#v10-第五批历史与回收站sqlite-v14)分开读取。恢复的现行请求须带版本和操作 ID，精确请求体及 204 重放以 [B-FIX-02](#b-fix-02-创建与回收站恢复重放)为准。物理回收由服务端重新校验期限、引用和权限。 |
| 数据管理 | [导出](#用户业务数据导出b-data-01b)、[导入预检](#用户业务数据导入预检01c-a-诊断)与[正式导入](#用户业务数据正式导入b-data-01c-b)已注册。Settings 尚无数据包操作入口。周首日偏好由 `/api/me/preferences` 持久化。 |

写入验证按端点区分字段 422、所有权／不存在 404、约束或版本 409、收据过期 410、锁忙或暂不可用 503。D1 不兼容投影使用 406。旧错误可用字符串 `detail`，提供结构化详情的路由按各自模型读取。传输或响应校验故障不能证明服务端未提交。

**V1.0 冻结目标（2026-11-18）。** 本文继续记录在工作区可核对的现行接口形状；后续版本的资源、命令、错误语义与切换条件统一见[数据模型与 API 兼容设计 · 第 7 节](architecture/LifeOS_V1.0_DATA_MODEL_API_COMPATIBILITY_DESIGN.md#7-api-版本及前端兼容)。旧 `/api/plans` 及 Habit 的 `plan_id` 指旧每日 Plan；新长期 Plan 和按 Task 安排各用独立资源。旧 Tasks 的 `due` 仍表示截止日，D1 的 `schema_version:1` 仍用冻结正文。新命令与统计属于设计冻结范围，当前接口可用性以已注册路由为准。

## 1. 工作区、架构和证据（初次审计记录）

- 根目录由当前目录与 `git rev-parse --show-toplevel` 核对。分支 `feature/auth`，HEAD `e52f057`（登录接口完善）；前序为 `8b9120a`、`525a1ce`、`3e00bdb`、`99dda94`。审计开始时无暂存，50 个已跟踪文件有改动，40 个未跟踪文件（展开目录计数）。本契约依据工作区现状，单独检出 HEAD 无法复现。
- 前端为 Vue 3、TypeScript、Vite、Vue Router、Pinia、Ant Design Vue。`frontend/src/views` 和 `components` 调用 Store；[API 路由常量](../frontend/src/config/api.ts)和[统一请求客户端](../frontend/src/utils/apiClient.ts)负责同源 `/api`；[Vite 配置](../frontend/vite.config.js)代理至后端，开发默认 8000，`live` 模式要求配置 `LIFEOS_PRODUCTION_API_TARGET`。部署应保留同源 `/api`，不能把 Vite 的开发代理当生产服务。
- 后端为 Python 3.11+、FastAPI、Pydantic v2、SQLAlchemy 2、SQLite；PyJWT 签发、校验令牌，pwdlib 哈希密码。入口 [main.py](../backend/app/main.py) 挂载 [API 路由](../backend/app/routers/api.py)；[认证依赖](../backend/app/dependencies.py)解析 Bearer 身份；认证逻辑在 `app/services/auth.py`，Habits、Plans 目前直接由 Router 使用 SQLAlchemy 会话。ORM 在 `app/models`，边界校验在 `app/schemas`，数据库初始化在 `app/db`。
- 第一轮只读审计仅读取开发库的 `sqlite_master`，确认原有 `users`、`habits`、`habit_checkins`、`plans` 四张业务表。后续实现 Tasks 模型和 API，并在独立获批阶段升级开发库至 v2。C1 用隔离库验证前端接入，未执行迁移。阶段测试见第 7 节，历史报告见[项目状态](context/PROJECT_STATUS.md)。
- 按[根规则](../AGENTS.md)启动。修改接口时查阅本契约与[模块索引](context/CONTEXT_INDEX.md)中的相关源码和测试。正式交接流程见[上下文入口](context/README.md)。

## 2. 兼容基线 API 总表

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
| Daily Brief | 读取北京时间当天简报 | GET | `/api/daily-brief` | 静态原型，未接 | 已实现，需库版本 7 |
| Daily Brief | 手动采集北京时间当天简报 | POST | `/api/daily-brief/retry` | 未接 | 已实现，真实来源未启用 |

## 3. 已实现接口：兼容基线

约定：未列出的 path、query 或 body 表示不需要；写入有正文时使用 `Content-Type: application/json`。表中路径变量是 path 参数，其余查询参数单列。以下 JSON 是虚构的合法形状示例，令牌占位值不能用于实际请求。`204` 无响应正文，当前客户端对删除严格检查该状态码。

### 服务与认证

登录、续期和退出经统一请求层调用，路由守卫等待首次会话恢复。Settings 读取同一认证 Store。见 [API 客户端](../frontend/src/utils/apiClient.ts)、[认证 Store](../frontend/src/stores/auth.ts)和[后端路由](../backend/app/routers/auth.py)。

| 方法与路径 | JWT | Query | 请求 JSON | 成功响应 | 常见错误 |
| --- | --- | --- | --- | --- | --- |
| GET `/` | 否 | — | — | `200` `{"message":"Hello LifeOS"}` | — |
| GET `/api/health` | 否 | — | — | `200` `{"status":"ok"}`；只验证进程能响应，未查询数据库 | — |
| POST `/api/auth/register` | 否 | — | `username`、`nickname`、`password`、`confirm_password` | `201` User 公开对象 | `409` 用户名已存在；`422` 无效字段或两次密码不一致 |
| POST `/api/auth/login` | 否 | — | `username`、`password`、可选 `cookie_session`、`remember_me`，后两项默认 false | `200` `access_token`、`token_type:"bearer"`、`user`。两种登录都创建服务端会话。Cookie 模式另外发 `Set-Cookie`；省略 Cookie 模式时不发 Cookie | `401` 凭据错误；`403` 来源不可信；`422` 参数无效 |
| POST `/api/auth/refresh` | 否，使用 Cookie | — | 可选 `session_id` | `200` 同登录响应正文。首次成功轮换 Cookie；5 秒内重放直接前一代时重发当前 Cookie，不再次轮换，并签发同一 `sid` 的新 Access JWT | `401` Cookie 缺失、无效、过期、已撤销，或宽限期外重放（撤销该族）；`403` 来源不可信；`409` 非直接前代，或 `session_id` 与 Cookie 不是同一会话 |
| POST `/api/auth/logout` | 优先使用带 `sid` 的 Bearer，或使用有效 Refresh Cookie | — | 可选 `session_id`，只校验目标是否一致 | `204` 确认目标已撤销并清除可安全清除的 Cookie。无 Refresh Cookie 且 Bearer 的 `sid` 仍可识别时，允许省略 Origin | `401` 凭据缺失或无法验证；`403` 来源不可信（见下方 Origin 规则）；`409` 会话冲突；`503` 撤销未确认 |
| GET `/api/auth/me` | 是 | — | — | `200` User 公开对象 | `401` 缺失、无效、过期、无 `sid`，或用户／会话已不可用 |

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
- JWT 使用 HS256，配置范围 1–30 分钟，默认 30 分钟。新签发的 Access JWT 必须含 `sid`，并绑定一条服务端会话；生产签发不能省略 `sid`。CLI 或省略 `cookie_session` 的登录同样创建可撤销会话，但不发 `Set-Cookie`，也不撤销请求中可能附带的其他浏览器会话。每个授权请求都校验 `sid` 的会话归属、撤销、空闲和绝对期限。没有 `sid`，或会话缺失、无效、已撤销、已过期，返回 Bearer `401`，即使签名正确且 JWT 尚未到期。退出或撤销该会话后，带该 `sid` 的 JWT 不能再授权新请求，立即得到 Bearer `401`。不为无 `sid` 令牌保留过渡宽限。产品尚未投产，没有需要兼容的存量 Access JWT。本轮不引入 Access `jti` 黑名单。见 [ADR 0004](adr/0004-jwt-sid-and-optional-plan-revision.md)。
- Refresh Cookie 只通过 `Set-Cookie` 传递。正常模式的服务端空闲／绝对期限是 2／12 小时，Cookie 为会话 Cookie。自动登录的对应期限为 7／30 天，Cookie 的 `Max-Age` 每次按剩余绝对期限计算。仅成功且标记为活动的业务请求延长空闲期限。
- Cookie 登录和续期要求恰好一个可信 `Origin`，由 `AUTH_TRUSTED_ORIGINS` 配置。退出只要带有 Refresh Cookie（包括空值或无效值），无论有没有 Bearer、Bearer 是否有效，都同样要求恰好一个可信 `Origin`：缺失 Origin、Origin 为 `null` 或 Origin 不可信返回 `403`，不撤销会话，也不清除 Cookie。没有 Refresh Cookie 时，只有 Bearer 是可验证、含 `sid`、且该 `sid` 仍对应可识别服务端会话的 JWT，才允许省略 Origin，成功为 `204`。可识别指会话行仍在、属于该 JWT 的用户且用户仍在；已撤销或已过期的会话行仍可识别，以便确认幂等退出。仅有 `Authorization: Bearer`（含无效值）、没有 `sid` 的令牌、过期令牌，或 `sid` 对不上可识别会话，都不能因此跳过 Origin。`null` 和不可信 Origin 在任何退出请求上都不放行，也不对全部 `/logout` 跳过来源校验。旧客户端省略 Cookie 模式及 Origin 时仍可登录。所有认证响应设置 `Cache-Control: no-store`。Refresh 的缺失 Cookie 响应附 `X-LifeOS-Session: missing`；Refresh 的 `401/409` 和 Logout 的 `409` 均不设置 Cookie。`401/409` 不撤销与 Cookie 不一致的另一会话。宽限期只暂时保留刚签发的当前 Refresh Cookie 明文，不保存 Access JWT，也不从旧摘要还原明文。Cookie 安全属性、跨标签页与部署约束见 [ADR 0002](adr/0002-cookie-refresh-sessions.md)，宽限期重放见 [ADR 0003](adr/0003-grace-window-idempotent-refresh.md)。续期结果未知（请求发出后中止、超时或网络错误）且仍在 5 秒轮换宽限内时，客户端在同一 Web Lock 内用原会话提示重试一次。明确 `409` 不立刻重放旧 Cookie：继续持锁等待其他标签页的会话广播，收到后最多再请求一次以采用当前 Cookie；等待结束仍无更新则清除本地会话，登录页提示重新登录。
- 登录和注册请求体上限 16 KiB，读取超时返回 `408`，超限返回 `413`。密码及确认密码最多 1024 字符。生产限流返回 `429` 和 `Retry-After`，两条入口共享额度。[生产配置与限额](adr/0002-cookie-refresh-sessions.md#b-fix-03-生产入口与认证限额)

- 退出用已验证 JWT 的用户及 `sid` 定位目标，或在该凭证不可用时使用可验证的当前 Refresh Cookie。`session_id` 与可信目标不一致时返回 `409`，无状态变更。退出使用事务，提交后才回传 `X-LifeOS-Logout: revoked` 或 `already-revoked`。已撤销会话仍须有可验证凭据才可确认幂等退出。带该 `sid` 的 Bearer 和对应 Refresh Token 随会话撤销立即失效。没有 `sid` 的 Access JWT 不能作为退出或授权凭据。见 [ADR 0004](adr/0004-jwt-sid-and-optional-plan-revision.md)。
- 如果可信 Bearer 和 Cookie 指向不同会话，服务端只撤销 Bearer 指向的会话，返回带上述确认头的 `409`，保留另一会话的 Cookie。无确认头的 `409` 表示目标校验冲突。`401`、`403` 和 `503` 均不会清除 Cookie 或确认撤销。
- 前端先清除本标签页的登录状态。失败时记录本地退出和撤销未确认的诊断；本标签页刷新时不自动恢复，显式登录后清除标记。确认撤销后只广播目标会话的标识。同一会话的其他标签页退出，其他账号继续使用现有会话。

### Habits 与打卡

前端：[habits Store](../frontend/src/stores/habits.ts) 调用 `habitsApi`（[habitsApi.ts](../frontend/src/utils/habitsApi.ts) 转导出）；Habits 页、Dashboard、History 共用。后端：[habits Router](../backend/app/routers/habits.py)、[Schema](../backend/app/schemas/habit.py)。

| 方法与路径 | JWT | Query | 请求 JSON | 成功响应 | 常见错误 | 调用／Store |
| --- | --- | --- | --- | --- | --- | --- |
| GET `/api/habits` | 是 | — | — | `200` `Habit[]`，可空 | `401` | `list → loadMonth` 内部加载定义 |
| POST `/api/habits` | 是 | — | `{name,note?,createdAt?,effective_from?,status?,frequency_kind?,weekly_target?}` | `201` `Habit`，同笔事务建立首版 | `401/422`；幂等见 REL-004 | `create → addHabit` |
| PUT `/api/habits/{habit_id}` | 是 | — | 规则字段与可选 `effective_from`；省略字段继承，空或 null 的备注清除 | `200` 当前定义与最近预约 | `401/404/409/422` | 旧编辑路径保留，改用次日生效 |
| DELETE `/api/habits/{habit_id}` | 是 | — | — | `204`，只允许删除从未生效、无打卡、无计划关联的草稿 | `401/404/409` | 已生效习惯使用归档 |
| GET `/api/habits/checkins` | 是 | `start_date`、`end_date` 必填；可选 `include_incomplete` | — | `200` `HabitRecord[]`（`habitId`/`date`/`completed`/`state`/`value`/`revision`）。默认只返回 `completed=true`；`include_incomplete=true` 含未完成行及 UTC `created_at`/`updated_at`，用于读取当前 `revision` 与部分进度 | `401/422` | `listCheckins → loadMonth` |
| PUT `/api/habits/{habit_id}/checkins/{checkin_date}` | 是 | 可选 `include_audit` | `completed`/`state`/`value` 与必填 `expected_revision`；可选 `operation_id` | `200` `HabitRecord`（含 `state`/`value`/`revision`） | `401/404/409/422`；缺 `expected_revision` 为 `422 expected_revision_required`；版本不符为 `409 revision_conflict`；同 `operation_id` 内容不同为 `409 operation_id_conflict` | `setCheckin → toggleHabit` |

假设创建当日为北京时间日期 `2026-11-01`。以下依次为创建输入、创建响应、范围查询响应和取消打卡响应：

```json
{"name":"阅读","note":"每天十页"}
```

```json
{"id":"8af0c5d4-244c-4ac7-a961-4a60a741944a","name":"阅读","note":"每天十页","createdAt":"2026-11-01"}
```

新建打卡（无行时 `expected_revision` 必须为 `0`）：

```json
{"completed":true,"expected_revision":0}
```

```json
{"habitId":"8af0c5d4-244c-4ac7-a961-4a60a741944a","date":"2026-11-10","completed":true,"state":"actual","value":null,"revision":1}
```

范围查询（默认只含已完成行）：

```json
[{"habitId":"8af0c5d4-244c-4ac7-a961-4a60a741944a","date":"2026-11-10","completed":true,"state":"actual","value":null,"revision":1}]
```

取消打卡须带当前 `revision`：

```json
{"completed":false,"expected_revision":1}
```

```json
{"habitId":"8af0c5d4-244c-4ac7-a961-4a60a741944a","date":"2026-11-10","completed":false,"state":"missed","value":null,"revision":2}
```

- 名称去空白后 1–30 字符，备注至多 60；列表按 `created_on,id`，打卡按日期与习惯 ID 排序。未知或不归属的 ID 返回 `404`，不接受请求中的用户 ID 作为归属依据。为了兼容旧请求，仍接收严格日期的 `createdAt`，实际创建日由服务端的北京时间当天决定。它继续参与旧请求指纹，旧幂等响应可原样重放。新客户端省略 `createdAt`，用 `effective_from` 预约第一条规则；最早当天，默认当天，默认 active/daily。
- 打卡和补记只允许北京时间的今天或过去有效且 active 的日期。交互式写入必须带 `expected_revision`（无行时为 `0`，已有行等于当前 `revision`）；缺失返回 `422 expected_revision_required` 并附 `current`。版本不一致返回 `409 revision_conflict`。V1 可选 `operation_id`；同号同内容重放不重复执行，同号不同内容返回 `409 operation_id_conflict`。取消可写 `completed=false`；每日多次／持续量的中间进度为 `state=expected`、`completed=false`，`value` 为次数或持续量，达到目标才为 `actual`。原打卡列表默认只读完成行且支持超过 395 天；`include_incomplete=true` 可同时读未完成行（含部分进度）、`revision` 及 UTC 的 `created_at`、`updated_at`。PUT 加 `include_audit=true` 返回同样的时间字段。旧打卡建立时间不明，保留 null；状态实际更正才更新 `updated_at`。迁移保留创建日前的异常旧打卡，可在旧列表或审计读取中看到，但不计入有效义务。

#### B1-B 规则、统计与关联接口

下表均在 `/api/habits` 下，要求 Bearer，私有响应禁用缓存。日期严格为 `YYYY-MM-DD`。参数和无效日期用 `422`，越权和不存在用 `404`，已有版本或不满足操作前提用 `409`，锁忙写入可返回 `503`。编辑、归档和恢复默认在北京时间次日生效，可指定更晚日期。原规则始终生效至下一个版本的前一日；同一日期重复创建返回 `409`。预约变更只通过 PATCH 就地更换尚未生效版本的字段，不移动日期、不改创建时间；没有规则删除接口。后续已预约规则仍按各自日期生效。

| 方法与路径 | 请求 | 成功响应 |
| --- | --- | --- |
| GET `/` | 可选 `include_rules=true`、`plan_id`；根路径规范写法为 `/api/habits` | `200 Habit[]`；详细模式含 `status/current_rule/scheduled_rule`。按本人的计划反查时不返回其他账号的习惯。 |
| GET `/{habit_id}` | — | `200 Habit`，含详细规则；尚未生效为 `status:"draft"`，省略 `current_rule`。 |
| GET `/{habit_id}/rule` | `date`，必填 | `200 Rule`；日期早于首版为 `404`。 |
| GET `/{habit_id}/rules` | — | `200 Rule[]`，按生效日升序。 |
| POST `/{habit_id}/rules` | 任意待修改的规则字段，可选 `effective_from` | `201 Rule`。 |
| PATCH `/{habit_id}/rules/{effective_from}` | 修改 `name/note/status/frequency_kind/weekly_target`，不接受新日期 | `200 Rule`；已生效不可修改，预约不存在为 `404`。 |
| POST `/{habit_id}/archive`、`/{habit_id}/restore` | `{}` 或 `{"effective_from":"YYYY-MM-DD"}` | `201 Rule`，从指定日期切为 archived／active，不动历史。 |
| GET `/stats` | `start_date`、`end_date`，含首尾，最多 395 日 | `200 {days,completion}`。每日 `{date,items,completion}`；每条 `{habit_id,createdAt,rule,completed,streak}`，只有 active/daily。 |
| GET `/weekly-progress` | 同一范围参数，展开覆盖的周一至周日 | `200 WeeklySegment[]`，每周每条 active/weekly 规则区间独立。 |
| GET `/{habit_id}/plans` | — | `200 string[]`，关联的本人每日计划 ID。 |
| PUT／DELETE `/{habit_id}/plans/{plan_id}` | — | `204` 幂等绑定／解绑；不修改任一方完成状态。计划物理删除只清理关联。 |

`Rule` 例：`{"effective_from":"2026-11-18","status":"active","name":"阅读","note":null,"frequency_kind":"weekly","weekly_target":3,"created_at":"2026-11-17T06:00:00Z"}`。状态枚举 `active|paused|archived`，日规则的周目标为 null，周规则必须是整数 1–7。迁移基线的版本创建时间为 null。详细 Habit 顶层 `name/note` 取当前规则；草稿仅显示预约资料，`scheduled_rule` 是下一条预约，完整列表用规则历史接口。

`completion` 例：`{"done":1,"total":5,"rate":20}`；无应做项为 `{"done":0,"total":0,"rate":null}`。区间先合计分子、分母再取整；取连续七天即近七日统计。日连击最多 365 日，遇非 active/daily 或未完成日停止。

`WeeklySegment` 包含 `habit_id,week_start,start_date,end_date,partial,rule_changed,rule,target,done,completed_dates`。例如周三起目标 3 次，周三、周四、周六、周日完成：`done=3,target=3`，`completed_dates` 保留四个不同日期。若周内切换规则，返回独立区间，`rule_changed=true` 标记规则变化切边；`partial=true` 表示不是完整自然周，目标不按天折算。周目标不计入日完成率。

#### V1.0 长期关联与打卡来源

下列路径以 `/api/v2` 开头，均使用 Bearer 鉴权。旧 `/api/habits/{habit_id}/plans` 继续访问每日 Plan，长期 Plan 使用独立的 `plan_habits`。

| 方法和路径 | 请求与响应 |
| --- | --- |
| GET `/plans/{plan_id}/habits`、`/tasks/{task_id}/habits` | 返回关联两端 ID、Habit 名称和状态。长期 Plan 边另返回可空 `phase_id`。 |
| PUT／DELETE `/plans/{plan_id}/habits/{habit_id}` | PUT 接收 `phase_id`，可传 `null`。修改已有阶段时用 `expected_phase_id` 比对旧值，过期返回 409。同账号错 Plan 阶段返回 422。PUT 和 DELETE 成功均返回 204。 |
| PUT／DELETE `/tasks/{task_id}/habits/{habit_id}` | 幂等绑定或解绑，成功返回 204。他人或未知端点返回 404。解绑后已保存的打卡来源仍可追溯。 |
| GET `/tasks/{task_id}/completion-options` | 返回 `task_revision` 和 `candidates`。有效关联项默认 `selected:true`。已完成 Task 返回 `target_completion_id`、来源类型和 `undo_options`。 |
| POST `/tasks/{task_id}/actions` | `action:complete` 须传 `operation_id`、`expected_revision`、`selected_habit_ids`，空数组不联动。`action:reopen` 另传 `target_completion_id`，可选 `undo_habit_ids`，省略时保留来源。 |
| PUT `/habits/{habit_id}/checkins/{day}` | 必填 `operation_id` 与 `expected_revision`；`completed`/`state`/`value` 与 V1 相同。返回冻结的 `checkin`、来源摘要、`released_source_ids`、`replayed` 和 `current`。同号同内容重放；同号不同内容 `409 operation_id_conflict`；版本不符 `409 revision_conflict`。旧 V1 布尔 PUT 共用 `manual_checkin`，可选 `operation_id`。 |
| GET `/operations/{operation_id}` | 返回当前账号的原操作回执；含打卡时附 `replayed:true` 与最新 `current`。未知或越权返回 404。 |
| POST `/recycle-bin/habits/{habit_id}/restore` | 恢复符合草稿删除条件的原 Habit 和规则，成功返回 204。回收站期间不计入义务，也不允许补记。 |

完成结果 `habit_results` 区分 `generated` 和 `supported`。不可处理的选择返回 422，`detail.habit_results` 给出逐项原因，整单回滚。明确撤销后无有效来源为 `reverted`，有其他有效来源为 `retained` 并附 `other_sources`。默认保留和来源已独立取消分别返回 `keep`、`source_already_released`。Task 和 Habit 命令使用 UUIDv4 操作 ID，签名相同返回原回执，冲突或过期版本返回 409。SQLite 写锁繁忙返回 503。

### Plans

前端：[plans Store](../frontend/src/stores/plans.ts) 使用 `apiClient.ts` 的 `plansApi`；Plans 页、Dashboard、History 共用。后端：[plans Router](../backend/app/routers/plans.py)、[Schema](../backend/app/schemas/plan.py)。

| 方法与路径 | JWT | Query | 请求 JSON | 成功响应 | 常见错误 | 调用／Store |
| --- | --- | --- | --- | --- | --- | --- |
| GET `/api/plans` | 是 | `date` 单日，或 `start_date` + `end_date` 含首尾，二选一 | — | `200` `PlanItem[]`，可空 | `401/422` | `list → loadMonth`；前端使用范围参数 |
| POST `/api/plans` | 是 | — | `{date,title,time?}`，`time` 可 null | `201` `PlanItem`，`done:false` | `401/422` | `create → addPlan` |
| PATCH `/api/plans/{plan_id}` | 是 | — | 非空子集 `{title?,time?,done?}`，可选 `expected_revision`；`time:null` 清除，省略字段不改。省略 `expected_revision` 时最后一次成功写入生效 | `200` 修改后的 `PlanItem` | `401/404/409/422`；`expected_revision` 与当前 `revision` 不符为 `409`，不写入 | `update → updatePlan`；`setDone → togglePlan` |
| DELETE `/api/plans/{plan_id}` | 是 | — | — | `204` | `401/404` | `remove → removePlan` |

```json
{"date":"2026-11-11","title":"复习","time":"09:30"}
```

```json
{"id":"e47bd100-7229-4b55-a5d8-56753046d9ab","date":"2026-11-11","title":"复习","time":"09:30","done":false,"revision":1}
```

```json
{"title":"复习笔记","time":null}
```

```json
{"done":true}
```

```json
[{"id":"e47bd100-7229-4b55-a5d8-56753046d9ab","date":"2026-11-11","title":"复习笔记","done":true,"revision":2}]
```

标题去空白后 1–40 字符；`time` 严格为 `HH:mm`，允许同日同时间多条，无时间时响应省略该字段、列表中排序靠后。服务端顺序为日期、是否无时间、时间、ID。新增使用当前工作日期；PATCH 不接受 `date`，也不接受 `title:null`、`done:null`、空对象或其他未声明字段；`done` 要求严格布尔值。重复提交同一 `done` 不会反转。其他用户的计划 ID 返回 `404`。GET、POST 和成功的 PATCH 都返回当前 `revision`，新建为 `1`，每次成功 PATCH 加 `1`。`expected_revision` 可选，为正整数；省略时兼容旧客户端。传入且与当前版本不符时返回 `409`，不写入。只传 `expected_revision`、传空或非整数仍是 `422`。见 [ADR 0004](adr/0004-jwt-sid-and-optional-plan-revision.md)。旧 `/api/plans` 与 v2 长期 Plan 仍是不同实体。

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

### 创建幂等（REL-004）

仅 `POST /api/habits`、`POST /api/plans`、`POST /api/tasks` 支持可选的 `Idempotency-Key` 请求头。键为单个标准小写 UUIDv4（带连字符）；缺省仍按原行为创建。按认证账号、固定创建操作和键隔离，服务端用规范化后的实际写入字段比较内容。继续使用各接口原请求体和 DTO。

| 带键结果 | 响应 |
| --- | --- |
| 首次成功 | `201` 和原 DTO；`Idempotency-Status: created` |
| 24 小时内同键同内容 | `201` 和完全相同的首发 JSON；`Idempotency-Status: replayed` |
| 24 小时内同键不同内容 | `409`，字符串 `detail`，不修改原记录 |
| 到期或命中清理后的标记 | `410`，字符串 `detail`，不创建新行 |
| 非法、重复头或非法业务请求 | `422`，字符串 `detail`，不占用键 |
| SQLite 写入暂时繁忙 | `503`，`Retry-After: 1`，稍后使用原键重试 |

期限从服务端首次成功登记起算，重放不延长。成功响应同时包含 `Cache-Control: no-store`。业务行和响应一起提交，回放不读取业务行当前状态；原资源后来被修改或删除时，客户端应以 GET 获取最新状态。Vue 的三条创建请求均携带该头。超时、断线或响应丢失后可用原账号、原键和原请求手动重试；空 GET 不能证明未提交。客户端收到 `replayed` 后重新 GET，收到 201 但缺少有效的 `Idempotency-Status` 时停止重试。上线须先部署并验证支持该协议的后端。具体清理、上线顺序及回退见 [REL-004 设计](features/create-idempotency/DESIGN.md)。

#### V1.0 周期任务

下列路径以 `/api/v2` 开头，使用 Bearer 鉴权。Occurrence 的 `task_id` 是真实 Task 的主键。周期计划执行日写入 `scheduled_date`，截止日仍独立可空。

| 方法和路径 | 请求与响应 |
| --- | --- |
| GET／POST `/task-templates` | GET 读取本人未软删除模板。POST 接收 `title`、`frequency`、`anchor_date` 及可选 `description`、`note`、`priority`、`end_date`。创建后若当天符合规则，会在同一事务生成当日槽。 |
| PATCH `/task-templates/{id}` | 接收 `scope`、`expected_revision` 和要更新的字段。单次及同步已有实例须指定 `boundary_task_id`。修改回显 `modified_task_ids`、`preserved_task_ids` 及计数。 |
| GET／POST `/task-templates/{id}/occurrences` | GET 只读，读取已冻结规则与独立 Task 状态。POST 计算并生成指定区间内的符合条件槽，回显 `occurrences` 及 `created_task_ids`。可传 `start_date`、`end_date`，默认北京时间当日，每次最多 366 天。 |
| DELETE `/task-templates/{id}`／POST `/recycle-bin/task-templates/{id}/restore` | 软删除或恢复原模板，返回 204。已有执行和规则历史继续保留。 |
| DELETE `/tasks/{task_id}`／POST `/recycle-bin/tasks/{task_id}/restore` | 本批这两个 v2 入口处理周期执行。通过 Task 审计事务软删除或恢复原 ID，返回 204，保留槽与已有引用。 |

`scope=current` 只编辑当前执行并标记覆盖，可改独立的 `scheduled_date`、`due`。`current_and_generated_unfinished` 从边界起同步未来未开始、未覆盖、未完成过及未软删除的已生成执行。`future` 保留已生成执行，只更新后续生成规则。模板版本过期返回 409。频率切换从已分配名义周期之后生效，并跳过与已有名义周期相交的新槽。

暂停、恢复和归档使用 `scope=future` 单独提交 `state`。恢复或归档转启用从北京时间次日开始寻找符合规则的槽，停用期间不会补齐。后台进程每分钟检查北京时间业务日期，每个运行进程每个业务日成功生成一次，写锁和数据库槽唯一约束负责跨进程幂等。进程停机期间的活跃日可用显式生成接口处理。

周期执行通过既有 Task 完成、重开和 Habit 联动入口操作。Task actions 也支持 `skip` 和 `restore-skip`，使用原有操作 ID、Task 版本检查和审计事务。恢复跳过时传 `restored_life`，可选 `not_started` 或 `in_progress`。

### History：实时聚合与手动快照

现有 [HistoryView.vue](../frontend/src/views/HistoryView.vue) 的实时习惯还按当前定义聚合，B1-C 待改接 B1-B 的 `GET /api/habits/stats` 和 `weekly-progress`。计划仍按 `date`、任务仍按 `due`。新快照使用当日生效的 active/daily 习惯名称、备注与统计，周目标独立于快照统计。旧快照保持原 JSON 和指标；冻结快照不替换实时月历或当前详情。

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

### Daily Brief：当日全局简报

两个接口都使用现有 Bearer 认证，成功响应及路由错误均设置 `Cache-Control: no-store`。所有登录账号共享北京时间当日数据和采集预算，不能指定日期或用户。

| 接口 | 行为与状态码 |
| --- | --- |
| `GET /api/daily-brief` | 只读且不创建简报、不调用 Provider；`200` 返回 `ready`、`pending` 或 `unavailable`。 |
| `POST /api/daily-brief/retry` | 无请求正文或空对象；禁止额外字段及查询参数。若有 `Origin` 则须是唯一且在受信列表中。申领成功后同步采集，发布成功或已发布为 `200 ready`；06:00 前为 `200 pending`；另一执行占有有效租约为 `202 pending`（未排队）；无合格内容、尝试耗尽或冷却为 `200 unavailable`。 |
| 错误 | `401` Bearer 无效或缺失，包含 `WWW-Authenticate: Bearer`；POST 的来源、正文或查询非法分别返回 `403` 或 `422`；数据库或数据结构异常为受控 `500`。错误为 JSON `{"detail":"..."}`，不包含上游错误或凭证。 |

每日最多一次定时和一次手动尝试；任一入口的有效租约阻止并行执行。手动可先用其名额。申领后即使失败、断线或重启也不退回名额；客户端收不到 POST 结果时可以手动 GET 核对，不能当作新一轮采集。发布结果不可更新或删除。未配置核准素材或当天没有合格素材时，返回 `unavailable/insufficient_content`，不会发布假数据。排序不可用时使用本地选材顺序。保留历史 `generation_unavailable` 和 `cooldown` 枚举；排序故障不会为新尝试设置冷却。没有历史 HTTP 路由。

响应字段：`brief_date` 是北京时间业务日期 `YYYY-MM-DD`；`timezone` 固定值 `Asia/Shanghai`；`server_time` 是 UTC ISO 8601。只有 `ready` 的 `fetched_at`（采集整理完成）和 `published_at`（发布时刻）非空。布尔值 `manual_retry_available` 仅表示响应时可申领；`unavailable_reason` 为可空枚举 `not_collected | generation_unavailable | insufficient_content | attempt_expired | cooldown`。非 ready 的 `items` 为空数组。Ready 的 1–4 条按连续整数 `display_order` 排列。v8 起新发布条目全部为 `knowledge`，允许同一简报多条 `knowledge`，也允许仅一条。旧 v7 已发布简报仍返回原有分类、字段和顺序。内部素材 ID 不出现在响应中；条目 `id` 是 UUID 字符串，`category` 为 `joke | knowledge | inspiration | tech_news`，`title/summary/content/source_name` 为非空纯文本，`source_url` 为可空 HTTP(S) 链接，条目 `published_at` 为可空 UTC ISO 8601 原始时间。

```json
{
  "brief_date": "2026-11-16",
  "timezone": "Asia/Shanghai",
  "status": "ready",
  "server_time": "2026-11-15T22:00:10Z",
  "fetched_at": "2026-11-15T22:00:08Z",
  "published_at": "2026-11-15T22:00:09Z",
  "manual_retry_available": false,
  "unavailable_reason": null,
  "items": [
    {"id":"11000000-0000-4000-8000-000000000001","category":"knowledge","title":"示例标题","summary":"示例摘要。","content":"示例正文。","source_name":"示例来源","source_url":"https://example.org/knowledge","published_at":null,"display_order":1}
  ]
}
```

```json
{
  "brief_date": "2026-11-16",
  "timezone": "Asia/Shanghai",
  "status": "pending",
  "server_time": "2026-11-15T22:00:03Z",
  "fetched_at": null,
  "published_at": null,
  "manual_retry_available": false,
  "unavailable_reason": null,
  "items": []
}
```

```json
{
  "brief_date": "2026-11-16",
  "timezone": "Asia/Shanghai",
  "status": "unavailable",
  "server_time": "2026-11-15T22:00:04Z",
  "fetched_at": null,
  "published_at": null,
  "manual_retry_available": false,
  "unavailable_reason": "generation_unavailable",
  "items": []
}
```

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
| `CreateIdempotency / create_idempotency`（版本 6） | `user_id`、`operation`、`key`、请求 SHA-256、原始响应 JSON、`expires_at`（UTC epoch 微秒） | 复合 PK `(user_id,operation,key)`；用户级联；部分过期索引。清理仅将摘要与响应置 null，旧键标记保留至账号删除。 |
| `DailyBrief / daily_briefs`（版本 7） | ID、北京时间日期和时区、状态、采集/发布时间、创建/更新时间、定时/手动尝试时间、租约 ID 与到期时间、冷却及错误分类 | 日期唯一；无用户归属；已发布行不可变。 |
| `DailyBriefItem / daily_brief_items`（版本 7 新增，版本 8 调整） | ID、简报外键、分类、标题、摘要、正文、来源、原文链接/时间、顺序、创建时间、可空内部素材 ID | 外键禁止级联删除；同简报素材 ID 与顺序各自唯一；新发布要求连续 1–4 条带素材 ID 的知识，旧快照不变。 |

现有引擎每个连接启用 `PRAGMA foreign_keys=ON`。快照的用户外键级联是数据库约束，D1 没有增加删除账户的接口；其他资源的删除规则见各表。SQLite 的 `VARCHAR(n)` 本身不会约束长度，仍以 Schema 校验为准。

### 当前版本与部署顺序

| `user_version` | 识别与处理 |
| --- | --- |
| 0 | 通过表、列和关键约束识别空库、早期仅 `users` 的库或既有四表库；旧库缺 `nickname` 时追加可空列。其他表集合或不匹配结构拒绝升级。 |
| 1 | 原有四表基线：`users`、`habits`、`habit_checkins`、`plans`。旧数据不重写，昵称为空仍回退到用户名。 |
| 2 | 在版本 1 上新增 `tasks`、外键、枚举 CHECK 和 `(user_id,due)` 索引。 |
| 3 | 新增 `auth_sessions`、`auth_refresh_uses`，不更新原五张表。 |
| 4 | 仅新增 `history_snapshots`，不改原七张表。 |
| 5 | 仅新增 `user_preferences`，保留原八张表，含 History 快照。真实开发库最后一次正式验证为 v5。 |
| 6 | 仅新增 `create_idempotency` 及清理索引，保留原九张表。 |
| 7 | 新增两张简报表、约束和历史保护触发器，保留 v6 的十张表。历史发布要求连续 2–4 条。 |
| 8 | 重建简报明细表，以同篇素材 ID 唯一替代同篇分类唯一；保留全部历史及冻结保护。 |
| 9 | B1-B 新增 `habit_rule_versions` 和 `habit_plan_links`，改造 `habit_checkins` 以保留完成或取消状态及 UTC 时间。 |
| 10 | 新增长期 Goal、Milestone、ProjectPlan、Phase、Category 和相应关系。 |
| 11 | 扩展 Task 状态及审计，新增 `plan_tasks` 和 `daily_plan_arrangements`。 |
| 12 | 扩展打卡归属和审计事件，新增 `plan_habits`、`task_habits` 和 `habit_checkin_sources`。已完成旧打卡回填 `legacy` 来源，旧取消记录和每日 Plan 边保留。 |
| 13 | 追加 `task_templates`、`task_template_revisions` 和 `task_occurrences`，旧 Task、关联和审计行原样保留。 |
| 14 | 增加历史覆盖登记、Goal／Plan 进度快照和历史、回收保护。第五批和第六批后端要求 v14。真实迁移须单独授权。 |
| 15 | 重建创建收据表以允许独立的 v2 操作名，逐行复制 v1 收据和过期键，重建清理索引。 |
| 16 | 增加数据导入批次、键映射及审计导入归属和保护。 |
| 17 | 更新导入约束、装载与封存守卫，支持现行数据移植。完整字段、外键与索引见 [目标结构](DATABASE_SCHEMA.md)。 |
| 18 | 模拟器同步设置、打卡状态与累计阈值。 |
| 19 | 新增按用户隔离的 `health_daily` 与 `health_sync_state`。当前应用目标为 v19；真实库迁移仍须单独授权。 |

[迁移模块](../backend/app/db/migrations.py)使用固定 SQL，在 `BEGIN IMMEDIATE` 内检查版本及结构、执行逐版变更和外键检查，最后一次提交；失败回滚整次升级，重跑已完成的版本不重复建表。应用启动和 `migrate --check` 只验证结构和版本，不执行数据级 `PRAGMA foreign_key_check`。显式调用的 `init_db()` 委托同一迁移器，供既有隔离夹具使用。不存在由新增 ORM 模型触发的启动 `create_all()`。Playwright 的 `application_id` 与迁移版本独立。详见 [ADR 0001](adr/0001-sqlite-versioned-migrations.md)。

### 开发库升级和恢复（迁移操作手册）

真实开发库最后一次正式验证为 v5。以 `python -m scripts.migrate --target-version` 查询当前迁移目标。已有数据库必须提供一个尚不存在的备份路径。CLI 先用 SQLite Backup API 复制，按已捕获的源版本严格验证备份，再在同一写事务中迁移并严格验证目标，成功后才提交。真实迁移须单独批准目标、停写窗口、备份及回退方案。完整命令和隔离重现见[SQLite 运维手册](DATABASE_RUNBOOK.md)。


### Tasks 开工前的迁移决策（第一批只读评估，历史）

1. `main.py` 导入全部模型，再在启动时调用 `init_db()`；一旦注册 `Task`，现有全量 `create_all()` 就会自行建 `tasks`，绕过版本检查。建议先收窄旧初始化的建表范围，或将其整体纳入显式迁移入口；迁移未完成时，新版本应报出所需版本，不在启动时悄悄补表。`users.nickname` 现为可空兼容列，缺列时补列、旧值为空时 API 回退用户名；须确定由哪一个入口负责，保留旧用户 ID、哈希和回退行为。
2. 单 SQLite 文件、单一迁移入口和线性版本下，`PRAGMA user_version` 可用于记录版本。开发库先前只读检查为 `0`；`0` 不代表空库。迁移应区分空库、缺昵称的旧库、已有四表及未知／半成品结构；版本号不代替结构检查。`application_id` 是 Playwright 的独立隔离标记，不应复用。若后续需要多个迁移分支或跨数据库，再评估专用工具。
3. 建议先暂停业务写入，使用 SQLite Backup API 备份，并验证备份可打开。用同一个连接启用外键，在 `BEGIN IMMEDIATE` 内复核版本与结构、执行 DDL、检查外键并更新 `user_version`，一次提交；遇到锁冲突、结构不符或异常应中止，事务失败保留原版本。隔离副本须演练空库、旧库、有真实结构的样本、重复执行、未知版本和故障回滚，并核对原四表行数、主键、用户归属、密码哈希和完整性检查。加法迁移如兼容可先回退应用并保留新表；必要时恢复备份，先保全并核对迁移后产生的写入。部署与恢复方案获批后才能接触开发库。

## 6. 日期、权限、错误和统计

### 日期和时区

- 业务日期沿用 `YYYY-MM-DD`、Pydantic `WorkDate` 与 SQLAlchemy `Date`，数据库往返保持日历标签。对应 `created_on`、`checkin_date`、`plan_date`、`due`、`record_date`。不要用 `new Date("YYYY-MM-DD")` 再转 UTC、也不要用 `toISOString().slice(0,10)` 生成用户工作日。前端应复用 `utils/date.ts` 的业务日期函数。
- 计划时间 `HH:mm` 是可空的当地钟点，目前用 `String(5)` 保持 API 原样；不附时区、不和日期合成 UTC 时间戳。新审计时间使用 UTC，JSON 返回 RFC 3339（如 `2026-11-11T01:30:00Z`）；SQLite 不保留通用时区语义，应在应用层规范 UTC 的写读。旧 User 字段不改变 API（未公开）。
- 日区间含首尾。旧接口以请求中的业务日期创建旧日程、定位 Habit 打卡，各接口的未来日期限制见对应资源（包括 v9 习惯规则和 D1 快照）。旧 Task 按 due 投影每日任务，新旧页面均以北京时间业务日判断逾期。V1.0 的统一业务日已确认为 `Asia/Shanghai`，事件时刻使用 UTC；v2 将 Scheduled／Arrangement 计划日、Due 截止日、完成事件实际日期分别返回。跨时区设备的修复和原验收证据见[路线图](context/DEVELOPMENT_ROADMAP.md#v10-业务时区)。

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

Habits 定义、打卡范围和 Plans 日期范围的 GET 响应在进入 Store 前校验整份列表；响应无效时沿用现有月加载失败与重试流程。见[前端校验设计](features/habits-plans-reads/DESIGN.md)。`AbortSignal.timeout(15000)` 限时，正文解析失败可能落入「响应无效」。写入断线可能已提交：同值 PUT／PATCH 可在确认语义后重放；无键创建 POST 不自动盲重试。三条带键创建按 [REL-004](#创建幂等rel-004) 处理；并发编辑覆盖不属于本批。

### 统计分工

- 后端保存规则时间线、实际打卡、计划、任务及不可变快照。B1-B 新增习惯实时统计接口；B1-C 负责让 Dashboard／History／Habits 统一读取它。计划、任务的统计策略不在 B1-B 改变。History 月历仍是实时视图，不以快照补位。
- 旧统计基线（B1-B 之前）的日分母是所有当前习惯定义（包括业务日期早于习惯创建日）、该日计划、截止日恰等于当日的任务；完成数分别为打卡、`done=true`、`status=done`。总体率先合并所有条目的分子和分母再 `Math.round(done / total * 100)`，分母 0 得 0；未加载或失败不能当空数据。删除习惯会使实时历史分母变化。
- Habits 统计连续天数含所选日、最多 365 天；七日指标含所选日，用区间完成数之和除以义务数之和。D1 已保存的 v1 快照读取冻结的统计、名称和备注，禁止按 v2 新口径重算。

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

## V1.0 第五批历史与回收站（SQLite v14）

除原有兼容入口外，以下接口需要 Bearer 身份验证，按账号限定数据，并返回 `Cache-Control: no-store`。

| 接口 | 契约 |
| --- | --- |
| `GET /api/v2/daily-summary?date=…` | 实时日历史。`task_plan` 合并计划日和安排日，按 Task ID 去重。`due_tasks` 独立；`completions` 按实际完成事件归属北京时间业务日。`coverage_started_at` 为 UTC。覆盖前缺证据时，计划完成率及无法确认的值为 `null`，并标记 `knowledge=unknown`。当天结果标记 `at_capture`。 |
| `GET /api/v2/history/events?start_date=…&end_date=…` | 审计及模板版本的账号内时间线。可选 `subject_kind`、`event_type`、`limit`（1–100）、`cursor`。返回 `items` 和 `next_cursor`。每项含事件 ID、实体类型和 ID、UTC `recorded_at`、北京时间 `business_date`、来源及冻结前后值。迁移观察记录只证明升级当时的状态。与命令收据对应的数据库观察或模板恢复边界在分页前折叠，原始记录保留。 |
| `GET/POST /api/v3/history/snapshots` | POST 接收 `{"date":"YYYY-MM-DD"}`，GET 路径加 `/{date}`。v3 冻结 `daily_history`、所有 Plan／Phase 路径和对应知识状态。其 `record` 与 `summary` 沿用 v2 的保存时投影。旧 v1、v2 正文按原版本读取；旧入口读取 v3 时使用保存时一并生成的兼容投影。v1 无法表达的 Task 状态仍返回 406。三个入口共用账号加日期唯一键。 |
| `GET /api/v2/{goals\|plans}/{id}/progress` | 当前进度及贡献明细。Task 跨路径去重，Habit 为参考项，里程碑及空计划按冻结公式计入。 |
| `GET/POST /api/v2/{goals\|plans}/{id}/progress-snapshots` | POST 保存当前北京时间业务日的进度，已保存时返回 409。GET 按 `start_date`、`end_date`、`period=day\|week\|month` 查询已采样值。周和月取各期间最后一笔采样，保留 `as_of_date`；支持源实体已回收的查询。 |
| `PUT/DELETE /api/v2/plans/{plan_id}/tasks/{task_id}` | 显式建立、改阶段或解除 PlanTask。PUT 要求 `phase_id`（可为 `null`）；更新已存在关系时提供 `expected_phase_id`。成功 204。GoalTask、GoalHabit、GoalPlan 和 MilestonePlan 按相同的父集合／子集合路径创建或解除，PUT 无正文。 |
| `GET/POST /api/v2/arrangements`、`PATCH /api/v2/arrangements/{id}` | GET 按 `date` 查询，POST 接收 `task_id/arrangement_date/time`。PATCH 接收 `expected_revision` 和更改项。与回收站共用安排 ID。 |
| `GET /api/v2/recycle-bin`、`GET /api/v2/{kind}/{id}/delete-impact` | 查询原 ID、名称、当前 `revision`、UTC 微秒 `deleted_at`、北京时间 `eligible_at`、引用计数和资格。`kind` 包括 `goals`、`milestones`、`plans`（长期）、`phases`、`tasks`、`habits`、`task-templates`、`occurrences`、`arrangements`、`legacy-plans`（旧日程）。周期执行按 Task ID 回收，列表只显示一次。 |
| `DELETE /api/v2/{kind}/{id}`、`POST /api/v2/recycle-bin/{kind}/{id}/restore` | 恢复体必填 `operation_id` 和本次删除的 `expected_revision`。软删除和恢复沿用同一 ID，成功返回 204。有效业务引用仍保留；旧日程的当前 Habit 关联按 B3 冻结后移出，恢复时检查端点和显式解绑记录。 |
| `POST /api/v2/recycle-bin/{kind}/{id}/purge` | 显式提交 `operation_id`（UUID v4）和 `expected_revision`。同一事务在 30 天后复查归属、版本、引用和历史保全，成功返回 `200` 及不可变收据；以相同操作 ID 和相同参数重放返回原收据。未到期、仍有引用或版本冲突返回 409。没有批量或自动回收入口。 |

## V1.0 第六批 API 集成

下列路径使用 `/api/v2`，需要 Bearer 身份验证。业务响应内的资源归属取自认证会话。请求体禁止传入 `user_id`，对越权对象返回 404。命令返回的 `event_id` 可通过 `GET /operations/{operation_id}` 核对；相同操作重放不会再提交业务变更。

| 接口 | 请求与响应 |
| --- | --- |
| `GET/POST /goals`、`GET/PATCH /goals/{id}` | 创建只必填 `name`，`time_type` 默认 `long`，起日默认北京时间业务日。详情返回 `life/confirmation/completed_at/completed_on/needs_review/confirmation_eligible/reminder_due/available_actions`，修改须传 `expected_revision`。 |
| `GET/POST /goals/{id}/milestones`、`GET/PATCH /milestones/{id}` | 创建必填 `name`，可提交描述及预计日，父 Goal 从路径读取。状态命令 `confirm/reopen` 只作用于里程碑。 |
| `GET/POST /plans`、`GET/PATCH /plans/{id}` | 创建必填 `name/kind/start_date`，`enable_phases=true` 在同一事务创建继承起止日的默认 Phase，并返回 `default_phase_id`。 |
| `GET/POST /plans/{id}/phases`、`GET/PATCH /phases/{id}` | 创建必填 `name/start_date`。支持独立编辑日期、位置、归档和恢复，所属 Plan 不可改。 |
| `POST /{goals,plans,phases}/{id}/actions` | `start/pause/archive/resume/evaluate/confirm/decline/snooze`，提交 `operation_id/expected_revision`。`evaluate` 按当前依据写入待确认，GET 只派生资格；`confirm` 由用户明确执行。`snooze` 可传 `remind_on`，默认北京时间业务日后 7 天。 |
| `GET/POST /tasks`、`GET/PATCH /tasks/{id}` | 常规字段外支持可空 `scheduled_date`、`description` 和 `category_id`。详情包含六态 `status`、独立的 `life/outcome`、`revision/completed_at/completion_time_known/available_actions`。PATCH 须传 `expected_revision`，状态改变使用独立命令。 |
| `POST /tasks/{id}/actions` | 沿用 `complete/reopen/skip/restore-skip`，另支持 `start/hold/archive/resume`。完成与重开仍使用同一 Habit 来源事务。旧 Task 接口在实际完成日存在可联动 Habit 时，拒绝无法选择来源的三态完成请求并返回 409。 |
| `GET /plans/{id}/tasks`、`GET /goals/{id}/{plans,tasks,habits}`、`GET /milestones/{id}/plans` | 返回现存关系的两端 ID、名称、状态及其可空 `phase_id`。写入仍使用 PUT／DELETE 关系入口。 |
| `GET /daily-plan?date=…&view=pending` | 按北京时间业务日合并计划日与手动安排，返回 `tasks`、来源及独立 `legacy_plans`。`view=all` 显示仍有效的已完成安排。跨日保留各自安排 ID，截止日走 Task 的 `due` 过滤。 |
| `GET /arrangements/{id}`、`GET /task-templates/{id}` | 读取本人单项安排或周期模板。模板 `scope=current` 编辑可提交 `expected_task_revision` 与普通 Task 编辑共用版本检查。 |
| `GET /categories` | 返回当前账号可选的分类 `id/name/system_key`，归档及回收中的分类不进入候选。 |

核心列表使用 `limit`（默认 50、上限 100）和 `offset`，排序使用稳定 ID 兜底。Goal、Plan、Phase 默认排除归档，可传 `life=archived`。Task 按 `status`、`due`、`scheduled_date` 筛选，无 `status` 参数时排除归档。软删、恢复、回收和 D1 版本读取仍沿用上节。

第六批按已有 v14 结构集成。Task 子项、可写自定义分类及标签、通用审计纠错、延伸发布门禁见[联合验收记录](audits/LIFEOS_V1_BACKEND_INTEGRATION.md)。

## 8. 初次审计的开工前待办（历史）

1. 第一批已完成兼容回归；生产密钥要求、错误格式扩展、认证寿命调整和重试策略仍需分别确认。Cookie、刷新令牌、撤销 API 均未纳入第一批。
2. Tasks 已完成开发库持久化和前端联调；旧浏览器会话任务不自动导入。创建按 REL-004 处理；分页、其他操作的幂等和编辑冲突策略留待出现实际需要时评估。
3. D1 已确认实时历史沿用当前习惯分母、允许补存过去、禁止保存未来日，由服务端在写事务中冻结内容。前端已接入，真实库升级仍待单独批准；归档或历史统计规则变化另议。
4. 确认账户删除及留存规则、设备时区一致性和发布前验收范围。偏好先限周起始日，账户资料编辑留后续。视觉候选 A1 继续单独由用户审核。

## B-FIX-02 创建与回收站恢复重放

下列 POST 的共用前缀为 `/api/v2`。客户端在首发前生成一个小写 UUIDv4，通过单个 `Idempotency-Key` 请求头提交。无键调用保留原请求和响应行为。需要恢复未知结果的客户端必须在首次提交时带键。

| POST 路径 | 实体或结果 | 请求体 | 旧事务和保护 |
| --- | --- | --- | --- |
| `/goals` | Goal | GoalCreate | 单次写事务，无请求收据 |
| `/goals/{key}/milestones` | Milestone | MilestoneCreate | 同上，事务中校验父 Goal |
| `/plans` | 长期 Plan | PlanCreate | Plan 与可选默认 Phase 同事务，无请求收据 |
| `/plans/{key}/phases` | Phase | PhaseCreate | 单次写事务，校验父 Plan，无请求收据 |
| `/tasks` | Task | TaskCreateV2 | 单次写事务，无请求收据 |
| `/task-templates` | Template | TemplateCreate | 模板、首版和当期执行同事务，无请求收据 |
| `/arrangements` | 每日安排 | ArrangementCreate | 有效 Task 与日期唯一，重复创建返回 409 |
| `/history/snapshots` | D1 v2 | HistorySnapshotCreate | 单写事务，账号与日期唯一，重复保存返回 409 |
| `/{collection}/{key}/progress-snapshots` | Goal 或 Plan 进度快照 | 无 | 单写事务，按北京时间业务日和对象唯一，隔日会产生新快照 |
| `/task-templates/{key}/occurrences` | 周期槽及本次生成结果 | GenerateOccurrences，可省略 | 槽位唯一，重复生成的新增 ID 列表可能为空；省略日期时取执行当日 |

带键时，上表各操作均在同一个 `BEGIN IMMEDIATE` 中核对账号、键及规范化请求指纹，生成业务数据，冻结公开响应并保存收据。指纹含目标路径、父 ID 和请求内容，服务器选定的时间不参与重算。成功创建返回 201，周期生成返回 200。响应头 `Idempotency-Status` 分别为 `created` 和 `replayed`。同账号、同键改路由、父 ID 或内容返回 409。不同账号的键独立。关系 PUT 以端点身份定位关系；Task 状态与手动打卡命令沿用已有操作收据。

`GET /api/v2/create-operations/{key}` 返回 200 和首次提交的响应正文。当前账号查无收据返回 404，过期返回 410。首次成功登记后 24 小时内也可凭原键、原路由、原参数重放 POST。软删除或回收后重放仍返回首次响应；查询实体当前状态使用资源 GET。过期键永久保留至账号删除，重放返回 410。v1 的操作名、指纹和结果窗口沿用 REL-004 原契约。

### 规划实体创建接入（F-INT-02C）

以下路径使用 `POST /api/v2`、Bearer 认证和 JSON。名称去除两端空白后为 1–40 个字符，描述最多 60 个字符，两者均禁止空字符 U+0000。创建体禁止额外字段，账号取自认证，子项父 ID 取自路径。Goal、Plan、Phase 初始为 `not_started / active`，Milestone 初始 `completed: false`。

| 路径 | 必填和可选字段 | 收据正文 |
| --- | --- | --- |
| `/goals` | 必填 `name`。可选 `description`、`time_type`（`long/short/custom`，默认 `long`）、`start_date`（省略或 null 取首次提交的北京时间业务日）、`target_date`、`category_id`。 | `GoalResource`，含最终 `start_date`。 |
| `/goals/{goal_id}/milestones` | 必填 `name`。可选 `description`、`expected_on`。 | `MilestoneResource`，核对 `goal_id`。 |
| `/plans` | 必填 `name`、`kind`（`staged/ongoing/temporary`）、`start_date`。可选 `description`、`end_date`、`category_id`、`enable_phases`（JSON 布尔，默认 false）。表单预填可修改的 `kind=ongoing` 和北京时间当天。 | `PlanResource`。显式启用阶段时，计划及继承起止日、位置为 0 的「默认阶段」连同收据一起提交，响应含 `default_phase_id`。普通 Plan GET 不提供可用于定位默认阶段的 ID。 |
| `/plans/{plan_id}/phases` | 必填 `name`、`start_date`，表单预填可修改的北京时间当天。可选 `end_date`、`position`（非负整数，上限为 SQLite 有符号整数上限）。省略 `position` 时在同一写事务中追加，计入本计划未软删的归档阶段。无阶段取 0，否则取最大位置加 1。 | `PhaseResource`，核对 `plan_id`，以回执的 `position` 为准。列表按 `position ASC, id ASC` 排序，同位置合法。 |

日期必须是有效的 `YYYY-MM-DD` 字符串。Goal 的目标日不得早于实际起日，Plan 和 Phase 只校验各自的起止日。里程碑预计日没有父日期区间限制。无效字段或日期返回 422，框架校验返回静态 `detail` 字符串。分类候选来自 `GET /api/v2/categories`，创建时不存在、归档、软删除或异账号分类返回 404。不存在、已软删或异账号的父项返回 404。新建子项遇到已归档的父项返回 409（`请先恢复已归档的父资源`），父项执行 `resume` 后可建。追加位置耗尽返回 409（`阶段排序位置已达上限`）。

新客户端首发创建前保存单个小写 UUIDv4 请求键、账号、完整路径与请求摘要。带键 201 还须校验 `Idempotency-Status: created|replayed`。断线、响应异常或结果未知后先 GET 原收据，匹配响应类型和父 ID。收据 404 表示暂时查不到，仅用户明确以相同内容重试时使用原键和原路径。409 键冲突及 410 过期进入原意图的核对流程。503 锁忙带 `Retry-After: 1`，按原键处理。以收据中的日期和 ID 确认首次创建结果，再刷新对应资源、父详情与列表。默认阶段定位使用收据里的 `default_phase_id`。

父项后续归档时，原成功收据仍可查询和同键重放。新版阶段创建的省略位置与显式 `position: 0` 是两种请求。旧阶段收据沿用其原指纹与结果。创建请求与已有实体关联分开，现有关联 PUT/DELETE 可在确认创建成功后使用。

### 新版 Task 创建与即时完成（F-INT-02B）

- `GET /api/v2/task-creation-options` 返回当前北京时间 `business_date`，以及当前账号未删除的 `habits`（`habit_id`、当日规则显示名 `name`、是否可联动 `eligible`）。草稿、未生效或非活动习惯可建立已有关系，完成时只能选当日活动规则。响应是读取时的提示，提交在写事务中重新校验。
- `POST /api/v2/tasks` 的普通请求与原 `TaskResourceV2` 响应保持兼容。扩展请求可带去重的 `habit_ids`（至多 100 条），以及可选 `completion: { business_date, selected_habit_ids }`。`selected_habit_ids` 必须是已选关系的无重复子集，空数组表示只完成任务。提交关联或即时完成需要正好一个小写 UUIDv4 `Idempotency-Key`。普通无键旧调用继续有效，原普通创建指纹保持兼容。
- 关联写入与已有任务关联使用相同的归属、删除校验和审计结构。完成校验通过时，服务端使用同一 UTC 时刻写入 `created_at`、`completed_at` 与完成审计，依该时刻计算北京时间 `business_date`。完成响应 revision 为 2，可按现有完成选项查看本次事件标识，并按原规则重开。已存在的手动打卡独立保留；联动只新增当前完成事件对应的来源。
- 任务、关联、审计、打卡及来源与原响应收据同事务写入。首次提交日若与确认日不同返回 409 并整体回滚。无效或无归属关系分别返回 422 或 404，包括原规则下不可联动的所选习惯。同键重放在业务校验前查收据，跨日仍返回首次的响应。禁止传入 `completed_at` 或用计划执行日、截止日回填实际完成时间。

恢复使用 `POST /api/v2/recycle-bin/{kind}/{id}/restore`。从删除影响或回收站列表取得已删除行的 revision，提交例如 `{"operation_id":"c3f4bd2b-1db9-47ed-a769-83700aebb5c9","expected_revision":2}`。首次成功和已提交命令原样重放均返回 204。重放只确认相应删除版本的原结果；后续删除仍留在回收站。首次执行时对象不存在或不属于账号返回 404，版本、引用、唯一性或操作身份冲突返回 409，缺字段或空体返回 422。已提交的恢复结果可通过已有 `GET /api/v2/operations/{operation_id}` 查询。客户端应保留用户确认时的版本，禁止对旧命令自动换用新版本。

## 用户业务数据导出（B-DATA-01B）

`GET /api/v2/data-export` 需要 Bearer 认证，无请求体、用户 ID 参数或筛选参数。成功返回 `200 application/json`，正文为 UTF-8 V2 账号业务数据包，`Content-Disposition: attachment; filename="lifeos-user-data-v2.json"`、`Content-Length` 和 `Cache-Control: no-store`。该入口校验会话但不写入会话活动时间。

| 顶层字段 | 类型及含义 |
| --- | --- |
| `format`、`format_version` | 固定字符串 `lifeos.user-data` 和整数 `2` |
| `export_id`、`exported_at` | 本次请求的 UUID 字符串、UTC RFC 3339 时间 |
| `business_timezone`、`source_schema_version` | 固定字符串 `Asia/Shanghai`、来源 Migration 版本整数（本批为 16） |
| `data.collections` | 固定集合名到行数组的对象，空集合返回 `[]` |
| `data.history_coverage.started_at` | 已知历史覆盖起点，UTC Epoch 微秒十进制字符串 |
| `manifest` | `collections` 为固定集合名到非负整数计数的对象，`excluded` 为排除项字符串数组，`data_sha256` 为规范 `data` 字节的 64 位小写十六进制 SHA-256 |

[导出字段白名单](../backend/app/schemas/data_export.py)逐集合声明全部字段和必须存在的实时引用。[历史投影](../backend/app/services/export_history.py)定义历史事件和快照引用。行字段使用字符串、布尔、整数、对象、数组或显式 `null`。实体 ID 和关联键是字符串，业务日期为 `YYYY-MM-DD`，本地钟点为 `HH:mm`，SQL 日期时间以 UTC ISO 字符串表示，整型时间戳以微秒十进制字符串表达。实时行取源主键排序，`audit_events` 按账号内事件顺序编号并排序。该集合的 `event_ref`、`related_event_ref` 与 Task 的 `current_completion_id`、Habit 来源及撤销事件引用都在同一个别名空间。审计的 `before`、`after`、`effect` 是业务历史投影。

| 集合 | 行键与引用 |
| --- | --- |
| `categories`、`goals`、`milestones`、`project_plans`、`plan_phases` | `id`。Goal / Plan 的 `category_id` 可空。Milestone 的 `goal_id` 指向 Goal，Phase 的 `plan_id` 指向长期 Plan。 |
| `tasks`、`daily_plans`、`arrangements` | `id`。Task 的 `category_id` 和 `current_completion_id` 可空，后者指向审计别名。Arrangement 的 `task_id` 指向 Task。 |
| `goal_habits`、`goal_plans`、`goal_tasks`、`milestone_plans` | 各自的两个端点键组成行键。所有 `plan_id` 指向长期 Plan。 |
| `plan_tasks`、`plan_habits`、`task_habits`、`habit_plan_links` | 各自的两个端点键组成行键。前两者的 `phase_id` 可空，并须属于同一长期 Plan。旧 `habit_plan_links.plan_id` 指向 `daily_plans`。 |
| `habits`、`habit_rule_versions`、`habit_checkins` | 分别为 `id`、`(habit_id,effective_from)`、`(habit_id,checkin_date)`。 |
| `habit_checkin_sources` | `(source_event_id,habit_id,checkin_date)`。后两项共同引用打卡行。`source_event_id` 与可空的 `released_by` 引用审计别名。 |
| `task_templates`、`task_template_revisions`、`task_occurrences` | 分别为 `id`、`(template_id,revision)` 和 `task_id`。实例同时保留 `(template_id,slot_key)` 和 `template_revision`。已回收模板的历史版本允许无实时父行。 |
| `history_snapshots`、`goal_progress_snapshots`、`plan_progress_snapshots` | `id`。`goal_key`、`plan_key` 是历史主体键，允许主体已回收。正文原样保存。 |
| `audit_events`、`preferences` | `event_ref` 与包内可选的单行偏好。审计的 `subject_kind` 决定 `subject_key` 的实体类型，关系事件再按 `relationship` 解释。 |

`revision`、`template_revision`、`position`、`sequence`、`schema_version`、`formula_version`、`week_start` 及非空的 `weekly_target` 是整数。超出 JSON 安全整数范围时用十进制字符串承载。`done`（旧日程）、`completed`（打卡）、`completion_time_known`（实时 Task）、`instance_overridden` 是布尔值。审计的 `before` 可空，`after` 与 `effect` 是已校验的业务对象。

旧每日计划是 `daily_plans`，长期计划是 `project_plans`，关系行用对应集合的键恢复。Phase 同时验证所属 Plan。Occurrence 的 `task_id` 指向真实 Task，`template_id` 和 `slot_key` 标识周期槽，已回收槽保留在审计业务效果中。软删除实体及引用一并导出。D1 v1/v2/v3 与进度快照的 `payload`、模板版本的 `snapshot` 和实例的 `rule_snapshot` 均为原始 JSON **文本字符串**。消费方应按保存版本解码，正文内的事件标识仅用于历史。[格式、摘要规则及排除项](architecture/LifeOS_USER_DATA_PORTABILITY_DESIGN.md)

导出在 SQLite 的同一读快照里完成，在响应开始前释放读事务。包体最多 32 MiB、单个文本字段最多 1 MiB、各集合合计 100,000 行，SQLite 快照生成预算 30 秒。每个服务进程同时最多两个导出请求，占位持续至传输终止，下载预算 60 秒。记录逐批读取，完整文件暂存在临时文件中，下载以 64 KiB 分块。生成失败不会开始附件下载，断线或传输超时释放工件。

| 状态 | 错误 |
| --- | --- |
| 401 | 认证失败，沿用既有 Bearer 错误 |
| 409 | `export_invalid_data`，遇到无法安全导出的数据或跨账号引用 |
| 413 | `export_limit`，超过单字段、行数、文件或生成预算 |
| 503 | `export_busy` 或 `export_unavailable`，附 `Retry-After: 5` |

导出错误在 `detail` 内返回 `code` 和静态 `message`。导出文件不含认证记录、请求签名、操作收据及全站共享 Daily Brief。SQLite 离线整库备份保留原覆盖范围和使用方式。

V2 审计行新增可空的 `decision`。系统提议为 `{kind:"proposal",basis:{...}}`，按 Task 组、Phase 组、Goal 组保存提议时的依据。Task 完成引用位于 `basis` 的 `event_ref`。确认或拒绝为 `{kind:"decision",proposal_event_ref:"..."}`。手动确认用 `{kind:"manual"}` 表示，旧记录缺少精确证据时标记 `{kind:"unresolved"}`。所有可移植引用使用同一个确定性别名。冻结快照正文中的历史 ID 仍保留原样。

## 用户业务数据导入预检（01C-A 诊断）

`PUT /api/v2/data-import/previews/{preview_id}` 接收 Bearer 认证账号上传的原始 `application/json`，限制 32 MiB、禁止压缩，单次读取预算 20 秒。预检只接受 `format_version` 为 2 或 3 的包，并校验摘要、Manifest、关系和目标账号资格。`format_version=1`（含 `event_key` / `related_event_key`、且没有显式 `decision` 的旧包）返回 422 `unsupported_format`，不推断图，也不根据审计摘要补判定。V2 和 V3 的审计行使用 `event_ref`、`related_event_ref` 和显式 `decision`。`decision.kind` 为 `unresolved` 时返回 `confirmation_evidence_not_portable`。同一决定指错主体、重复或缺失引用则拒绝。状态 `validated` 表示诊断通过，警告 `restore_rehearsal_unavailable` 表示完整装载演练仍处于下一批范围。状态 `rejected` 表示诊断拒绝。同文件同账号同 ID 重试返回原诊断，文件改变返回 409。`GET` 同路径读取当前账号的诊断。诊断缓存限单进程、最多 256 条，诊断有效 24 小时。

无效、截断、摘要错误或不支持的 `format_version`（含 1）返回 422。超限返回 413，错误媒体类型返回 415，过期返回 410，越权读取返回 404，配额返回 429。预检只读取业务数据库。导入接受 V2 和 V3。V2 省略 `provenance`，装载时按冻结工件和 `history_coverage` 记为单一原始命名空间。V3 必须带已校验的 `provenance`，其来源映射和历史覆盖段进入业务摘要。普通账号仍导出 V2，带导入来源的账号导出带来源说明的 V3。D1 的内嵌版本及冻结正文沿用保存时的内容。[冻结依据与格式设计](architecture/LifeOS_USER_DATA_PORTABILITY_DESIGN.md#9-b-data-01c-b0-正式导入实施方案)

## 用户业务数据正式导入（B-DATA-01C-B）

| 请求 | 契约 |
| --- | --- |
| `POST /api/v2/data-import/previews/{preview_id}/commit` | Bearer 认证，JSON 含 UUIDv4 `operation_id`、`file_sha256` 与 `mode:"empty_account"`。先查同账号原成功记录，再演练并在写事务内首查收据、复查空账号。首次提交和同请求重放均返回 200。 |
| `GET /api/v2/data-import/operations/{operation_id}` | 仅当前账号可读取其持久成功收据。200 返回原结果，404 表示本账号暂无可见的成功记录。提交中断或响应丢失时可按原操作身份恢复。 |

成功结果含 `status:"committed"`、`import_id`、`operation_id`、`preview_id`、`mode`、`format_version`、`file_sha256`、`data_sha256`、`committed_at`、`counts`。同账号同操作号改文件/预检 ID 返回 409，已用其他操作号导入同包返回 409。目标已有业务数据返回 `409 target_not_empty`。预检结果为 validated 仍须执行隔离演练以及事务内资格复查。锁忙及暂存不可用返回 503，工件过期返回 410。独立历史时间线使用 `source` 标注本地或外部记录，外部历史的 `actor_user_id` 为空。

当前预检工件按进程隔离，正式导入在同一服务进程接续。重启后重新预检未提交的文件，已提交操作仍从 SQLite 查原结果。工件 24 小时有效，进程总容量 256 MiB，每账号至多两个文件。临时文件按访问清理过期工件，进程退出释放文件句柄。


## 健康数据（Intervals）

`GET /api/me/health?days=30` 与 `POST /api/me/health/sync` 均需 Bearer 认证，响应 `Cache-Control: no-store`，只访问当前用户数据。`days` 范围 1–90。读取返回 `status` 与按日期倒序的 `days`；每行含 `date`、可空的 `steps`、`sleep_secs`、`sleep_score`、`resting_hr`、`avg_sleeping_hr`、`source="intervals"` 和 UTC `synced_at`。缺失保持 `null`，不按 0 处理。

`status.state` 为 `not_configured`、`ready`、`no_data`、`error` 或 `auth_failed`，并含 `configured`、最近尝试/成功时间、脱敏 `last_error` 与 `data_through_date`。手动同步最近七个业务日，每用户 5 分钟冷却；未配置返回 409，限频返回 429 与 `Retry-After`，上游授权/网络/响应失败返回 502 且保留旧数据。API 密钥只从后端 `INTERVALS_API_KEY` 环境变量读取，永不回显。规格见 [健康数据](features/health/TASKS.md)。
