# LifeOS 架构

这里记录当前源码的运行路径和数据边界。工作区、数据库和最近验证结果见 [PROJECT_STATUS.md](context/PROJECT_STATUS.md)；开发规范见 [工程手册](ENGINEERING.md)，提案与后续阶段见 [开发路线图](context/DEVELOPMENT_ROADMAP.md)。

## 当前架构

### 技术栈与入口

| 层 | 当前配置 |
| --- | --- |
| 前端 | Vue 3.5.42、Vue Router 4.6.4、Pinia 2.3.1、Ant Design Vue 4.2.6、TypeScript 5.9.3、Vite 5.4.21、vue-tsc 2.2.12。版本来自 [锁文件](../frontend/package-lock.json)。 |
| 后端 | Python ≥3.11，FastAPI 0.141.1、Uvicorn 0.52.4、SQLAlchemy 2.0.52、Pydantic 2.13.5（[安装清单](../backend/requirements.txt) 固定版本）。PyJWT、pwdlib（Argon2）与 python-dotenv 使用版本范围，项目元数据见 [pyproject.toml](../backend/pyproject.toml)。 |
| 数据库 | SQLite，SQLAlchemy ORM 和请求级 Session。 |
| 浏览器测试 | Playwright Test 1.65.0，单 worker 和独立 SQLite。运行方式见 [E2E 手册](../frontend/docs/E2E_TESTING.md)。 |

版本以锁文件和依赖清单为准。复现测试时另外记录当前机器使用的运行环境与浏览器版本。

前端 [main.js](../frontend/src/main.js) 加载全局样式和 SVG Symbol，建立 auth store 并向 API client 注入会话读取函数，再挂载 Pinia 和 Router。[App.vue](../frontend/src/App.vue) 提供主题、语言和根 `RouterView`，观察会话变化进行跳转。[路由表](../frontend/src/router/index.ts) 用元数据区分游客页 `/login`、`/register` 和工作台。访客访问受保护页面先登录，成功后只返回路由表中允许的地址；已认证用户直接访问游客页回总览。侧栏和返回目标白名单均由业务路由生成。

```mermaid
flowchart TD
    Entry["main.js / App.vue"] --> Router["Vue Router / workspaceGuard"]
    Router --> Login["LoginView / AuthDialog"]
    Router --> Layout["AppLayout / Header / Sidebar"]
    Layout --> Views["业务页面与组件"]
    Views --> Daily["useDailyRecord / stats.ts"]
    Views --> Stores["Pinia 业务与日期状态"]
    Daily --> Stores
    Login --> Auth["auth store"]
    Router --> Auth
    Login -->|"注册"| Client["apiClient / config/api"]
    Auth --> Client
    Stores -->|"习惯、计划、任务"| Client
    Client -->|"同源 /api"| API["FastAPI / routers/api.py"]
    API --> Guard["CurrentUser / JWT 校验"]
    API --> Service["认证 Service"]
    API -->|"习惯、计划、任务查询及写入"| DB["SQLAlchemy Session / SQLite"]
    Service --> DB
    Guard --> DB
```

### 业务模块与数据源

| 页面或模块 | 实际路径和数据边界 |
| --- | --- |
| 登录和注册 | 两条游客路由共享 `LoginView` 和 `AuthDialog`；直接打开 `/register` 显示注册表单。登录走 auth store，注册由弹窗直接调用 `authApi`。认证使用 `/api/auth/login`、`/register`、`/me`（同一前缀）。 |
| Dashboard | 按全局工作日期组合习惯、计划和到期任务。三类数据就绪后由 `useDailyRecord` 与 `stats.ts` 展示统计；任务可通过同一 Tasks Store 快捷标记完成。欢迎语按浏览器本地时段变化。 |
| Habits | `habits.ts` 从 `/api/habits` 加载定义与按区间查询的打卡记录，按工作日期展示。打卡和取消通过指定日期的 PUT 写入明确完成状态。定义及打卡记录落库。 |
| Plans | `plans.ts` 从 `/api/plans` 按月读取，按选中日期展示。新增绑定工作日期，编辑与完成切换用 PATCH，清空时间发送 `time: null`。计划落库。 |
| Tasks | `tasks.ts` 通过 `/api/tasks` 读写版本 2 数据库中当前账号的任务。登录或恢复会话后加载，换号清空旧缓存并丢弃旧请求结果。以截止日期归入每日记录，未设截止日期只在任务页。 |
| History | 月历、完成率和当日详情实时聚合三个业务 stores。独立的 `historySnapshots.ts` 支持手动保存一份当日记录副本并查看，每日一份，存在会话内存中。月历和常规详情继续使用实时聚合。 |
| Settings | 提供退出登录及历史月历周起始日（周一或周日）。`app.ts` 内存保存偏好，刷新或会话变化恢复默认周一，无设置 API。 |

运行页面未使用 `data/mock.ts` 初始化业务 stores。快照和周起始日偏好由当前会话管理，开发日志中的 `mock` 字样不代表请求层模拟。Dashboard 的每日简报是静态示例，E2E fixture 只在测试环境加入固定数据。

### 日期、统计与请求状态

- [app.ts](../frontend/src/stores/app.ts) 的 `currentDate` 是共享工作日期，初始化为本地今天。顶部 `DateSwitcher` 和历史选日通过 action 更新。历史页浏览月份使用局部游标，滚动月份本身不改变选中日。周起始偏好只作用于历史月历，顶部日期选择器使用自身的中文 locale。
- [useDailyRecord.ts](../frontend/src/composables/useDailyRecord.ts) 组合习惯、计划、任务三类数据的加载状态与重试入口。[stats.ts](../frontend/src/utils/stats.ts) 计算分类完成率与整体完成率，整体以完成总数除以项目总数，分母为空时返回 0；数据未就绪不展示虚假完成率。习惯连续打卡从工作日向前统计，默认上限 365 天，加载月记录时向前补读。
- Habits 七日柱图与顶部平均值都读取 `getDailySummary()`。每日分母是当前习惯清单，区间包含所选日，日率取整后求平均再取整。History 实时统计也使用当前清单，删除习惯会影响过去统计，手动快照保留保存时的会话副本。
- 习惯和计划 stores 按月缓存并去重同月请求，Tasks Store 加载当前账号的完整列表。三者按会话标识清空缓存、忽略旧结果，复用 `sessionWriteLock.ts` 限制各 store 同时只发起一次写入，成功才更新数据。`useWriteFeedback` 管理页面反馈，`DataLoadNotice` 区分加载与失败。
- [apiClient.ts](../frontend/src/utils/apiClient.ts) 统一 fetch、Bearer 凭证、15 秒超时、401 和错误消息。`authApi.ts`、`habitsApi.ts` 为重导出。浏览器访问同源 `/api`，Vite 开发及预览转发由 [config/api.ts](../frontend/src/config/api.ts) 配置，默认本地 8000 端口。显式 `live` 模式使用单独的目标配置，静态生产部署需要宿主提供转发。

### FastAPI、认证与数据库

- [app/main.py](../backend/app/main.py) 挂载 [routers/api.py](../backend/app/routers/api.py)。前端在 `src/config/api.ts` 定义路径，在 `src/utils/apiClient.ts` 统一发送。当前没有 `frontend/src/api/` 或 `backend/app/api/` 目录。
- Pydantic `schemas/` 管输入输出。工作日期按 `YYYY-MM-DD` 校验，计划时间为可空的 `HH:mm`，打卡与完成字段为严格布尔值。`routers/common.py` 处理校验错误，返回带字符串 `detail` 的 422，避免回显用户输入。预期业务拒绝走 `HTTPException`，资源删除返回 204。当前没有统一捕获所有未预期服务错误的业务层处理器。
- FastAPI 依赖校验 Bearer 签名、过期和用户归属。浏览器 JWT 额外绑定服务端 `sid`，鉴权还检查撤销、空闲期和绝对期。业务资源继续按用户隔离。认证响应统一设置 `Cache-Control: no-store`。[鉴权依赖](../backend/app/dependencies.py)。
- 认证路由把注册和登录交给 [services/auth.py](../backend/app/services/auth.py)。密码由 `PasswordHash.recommended()` 生成哈希，重复账号靠唯一约束并回滚，错误密码与不存在账号使用相同提示。习惯、计划和任务的 SQLAlchemy 查询及事务目前直接在路由，项目没有独立 Repository。
- SQLite 开启外键。版本 1 接管四张旧表，版本 2 新增 `tasks`，版本 3 新增认证会话和已用摘要表，版本 4 新增 `history_snapshots`。当前后端启动要求 v4，只检查版本与结构；真实开发库仍为 v3，升级须单独授权。[迁移 ADR](adr/0001-sqlite-versioned-migrations.md)。
- Auth Store 在内存保存 Access JWT。路由守卫等待通过 HttpOnly Cookie 调用 `/api/auth/refresh` 的初始恢复。请求层按需续期并限制同一会话重试，旧账号的迟到响应由现有会话代次隔离。标签页用 Web Locks 串行修改 Cookie，通过 BroadcastChannel 同步换号与退出。Settings 调用服务端撤销会话。[认证 ADR](adr/0002-cookie-refresh-sessions.md)。

### 已注册端点和实际调用方

| HTTP 路径与方法 | 调用或用途 |
| --- | --- |
| `GET /`、`GET /api/health` | 根地址及健康检查。E2E 以健康检查等待 FastAPI 和 Vite 代理。 |
| `POST /api/auth/register`、`POST /api/auth/login`、`GET /api/auth/me` | 注册、登录、查询 Bearer 身份。 |
| `POST /api/auth/refresh`、`POST /api/auth/logout` | Cookie 恢复与续期、服务端会话撤销。 |
| `GET /api/habits`、`POST /api/habits`、`PUT /api/habits/{habit_id}`、`DELETE /api/habits/{habit_id}` | habits store 读取和维护当前账户的习惯。 |
| `GET /api/habits/checkins`、`PUT /api/habits/{habit_id}/checkins/{checkin_date}` | habits store 按范围加载打卡，按日设置完成或取消。 |
| `GET /api/plans`、`POST /api/plans`、`PATCH /api/plans/{plan_id}`、`DELETE /api/plans/{plan_id}` | plans store 按月加载，后端也支持单日查询。新建归属工作日，清除时间发送显式 `null`，切换完成使用 PATCH。 |
| `GET /api/tasks`、`POST /api/tasks`、`PATCH /api/tasks/{task_id}`、`DELETE /api/tasks/{task_id}` | Tasks Store 读取并维护当前账户的任务。列表含无日期任务，PATCH 明确设置状态，可用 `null` 清除截止日与备注。 |

History 后端提供按日读写快照：POST 冻结保存时的完整展示数据，GET 直接读副本。前端尚未接入，实时视图继续复用现有习惯、计划和任务状态。用户偏好没有后端端点或表。[快照 API 契约](BACKEND_API_CONTRACT.md#history实时聚合与手动快照)

### UI 设计系统

- 全局 CSS Variables 在 [variables.css](../frontend/src/assets/styles/variables.css)，[antd-theme.ts](../frontend/src/theme/antd-theme.ts) 在根组件初始化时读取变量，映射到 Ant Design Vue 的 `ConfigProvider`。采用按需组件导入、中文 locale 和 LifeOS 浅色主题。
- `components/common/` 提供弹窗、进度、标签、编辑外壳、空状态和加载反馈。业务字段、展示和页面组合继续由各业务目录负责。
- [Iconfont 入口](../frontend/src/assets/icons/index.ts) 从本地资源提取、核验并单次注入 SVG Symbol，`BaseIcon` 通过 `<use>` 渲染。资源来源和授权缺口见 [图标说明](../frontend/src/assets/icons/README.md)。

### 已知限制

- 生产环境须显式启用 `LIFEOS_ENV=production`，设置独立密钥及精确 HTTPS Origin。缺少浏览器跨标签页协调能力时降级为短时内存 Bearer。
- `apiClient.ts` 对认证用户结构有检查，习惯和计划响应主要依赖 TypeScript 类型。成功加载的月缓存缺少跨客户端刷新机制，新增 POST 没有幂等键，超时后的重试可能重复写入。
- 快照和月历偏好会随会话丢失。实时历史统计会随当前数据变化，手动快照仅保留本次会话副本。
- Playwright 已覆盖主要 Chromium 流程和模拟视口。正式视觉基准、Firefox、WebKit、真实移动设备、跨午夜、真实多设备和生产环境仍待验收。Iconfont 的许可与再分发范围待确认。

## 演进边界

后续阶段、前置依赖与验收条件统一维护在 [开发路线图](context/DEVELOPMENT_ROADMAP.md)。需要快照或偏好跨设备同步时，先明确归属、更新规则与历史语义，再设计 API 和旧数据策略。服务和数据访问层随实际复用提取，新表通过显式版本化迁移交付。
