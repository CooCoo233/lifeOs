# LifeOS 架构

这里记录当前源码的运行路径和数据边界。工作区、数据库和最近验证结果见 [PROJECT_STATUS.md](context/PROJECT_STATUS.md)；开发规范见 [工程手册](ENGINEERING.md)，提案与后续阶段见 [开发路线图](context/DEVELOPMENT_ROADMAP.md)。

## 当前架构

### 技术栈与入口

| 层 | 当前配置 |
| --- | --- |
| 前端 | Vue 3.5.42、Vue Router 4.6.4、Pinia 2.3.1、Ant Design Vue 4.2.6、TypeScript 5.9.3、Vite 5.4.21、vue-tsc 2.2.12。版本来自 [锁文件](../frontend/package-lock.json)。 |
| 后端 | Python ≥3.11，FastAPI 0.141.1、Uvicorn 0.52.4、SQLAlchemy 2.0.52、Pydantic 2.13.5。直接依赖和传递版本通过安装清单和约束固定，项目元数据描述兼容范围。[后端依赖](BACKEND_DEPENDENCIES.md) |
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
    Views --> Daily["旧版日聚合 / v2 日摘要"]
    Views --> Stores["Pinia 业务与日期状态"]
    Daily --> Stores
    Login --> Auth["auth store"]
    Router --> Auth
    Login -->|"注册"| Client["apiClient / config/api"]
    Auth --> Client
    Stores -->|"习惯、计划、任务"| Client
    Client -->|"同源 /api"| API["FastAPI / routers/api.py"]
    API --> Guard["CurrentUser / JWT 校验"]
    API --> Service["认证与领域 Service"]
    API -->|"部分兼容接口直接使用 Session"| DB["SQLAlchemy Session / SQLite"]
    Service --> DB
    Guard --> DB
```

### 八个正式页面

以下以新版工作区为主。路由共享 `AppLayout`、`AppHeader`、`AppSidebar` 和有权限验证的深链接。游客页为 `/login`、`/register`。目标工作区侧栏二级顺序为「任务、目标、计划」，详情保持来源、筛选和适用的焦点返回。

| 页面与路由 | 当前实现与主要数据来源 |
| --- | --- |
| 总览 `/dashboard` | 新版使用 v2 日摘要，分开展示计划执行、安排、到期、实际完成和 Habit。Task 快捷入口进入现有完成联动流程。欢迎语读北京时间时钟，Daily Brief 独立接口。legacy 保留 `useDailyRecord` 兼容统计。 |
| 习惯 `/habits` | 定义、规则、生效日期、每日打卡、每周进度与旧日程关联。core 的新来源打卡走 v2 命令。当日读取失败显示未知和重试，确认读取前保持相应写入禁用。 |
| 每日计划 `/plans` | 旧独立日程使用 `plans.ts` 和 `/api/plans`，新版使用同一工作日期读取 Task 安排、执行与到期。可编辑已有安排，读取和编辑周期模板、按槽生成实例。首次创建安排和模板仍受门禁。 |
| 任务 `/tasks`、`/tasks/:id` | 新版六态、分页、详情、独立创建、差量编辑、已有 Habit 关联与完成、重开及来源选择。任务所属计划核对按 50 条分页。详情软删与回收独立。legacy 同一路径使用旧三态。 |
| 目标 `/goals`、`/goals/:id` | Goal 和里程碑创建、编辑、状态、已有 Plan／Task／Habit 关联和进度。子项按收据 ID 定位。 |
| 长期计划 `/long-term-plans`、`/long-term-plans/:id` | Plan、Phase 创建、编辑、状态与关系管理。可显式启用默认阶段。共享 Task、Habit 按每条关系保存阶段。 |
| 历史记录 `/history` | 月历、按需日明细、真实完成事件、D1 v1/v2/v3、审计和进度趋势。新版选中日期同步 URL，月历增量并入服务端的月范围完成事件，保留旧日统计兼容来源。冻结查询与实时查询隔离。 |
| 设置 `/settings`、`/settings/recycle-bin` | 账号会话、服务端周首日偏好、新版回收站查询、恢复和最终回收。回收由服务端复核版本、引用和资格。数据包导入／导出已有后端契约，Settings 仍显示未开放。 |

### 模式、状态与请求

| 模式 | 当前边界 |
| --- | --- |
| `core` | 新版八页及详情读写。可创建独立新版 Task、Goal、Milestone、长期 Plan、Phase，按既有条件生成周期实例。安排、模板首次创建和计划内新建 Task 仍关闭。 |
| `read` | 新版查询、深链接和已配置的快照读取保留，新版创建、编辑、状态、关系、回收等写入口关闭。已获准的旧每日独立日程等兼容行为保留。 |
| `legacy` | 旧三态 Task、旧日程及兼容习惯、历史功能。目标和长期计划入口禁用，无新版详情和回收站。旧三态不能表达当前账号数据时显示升级。快照版本独立于模式配置。 |

- `views/`、`layouts/` 组合路由，`components/` 负责交互，`composables/` 管共享页面生命周期和校验。Pinia 领域 Store 通过 `versionedWorkspace` 和 `versionedCache` 管查询、过期和失效。旧模块保留对应 Store。取消、换号、晚到响应及重复读取按作用域处理。
- `utils/apiClient.ts` 统一同源请求、Bearer、超时和错误。领域客户端及 `wire` 验证响应。请求目录是 `utils/`，后端注册入口在 `routers/`。加载失败显式显示失败或未知，写入未知先读原收据或当前状态。
- `keyedCreate` 使用原创建键和请求摘要，`operationRecovery` 使用原动作 ID。实体编辑用 `useEditConflict` 比较基线、当前草稿和服务器值，提交差量 PATCH。不同字段可合并，同字段须经用户核对，不自动覆盖。详细错误策略和表单规范见 [工程手册](ENGINEERING.md)。
- [共享时钟](../frontend/src/stores/app.ts)与[业务日期工具](../frontend/src/utils/date.ts)按北京时间工作。默认日跟随时钟，手动历史日期独立保留。计划执行、安排、截止与实际完成分开归属。服务端负责规则、统计和进度；旧兼容聚合与冻结正文保持各自口径。

### FastAPI、认证与数据库

- [app/main.py](../backend/app/main.py) 挂载 [routers/api.py](../backend/app/routers/api.py)。Router 负责 HTTP 状态、鉴权依赖和调用编排；Schema 验证输入及响应；Service 负责事务、版本、幂等、状态规则和投影；Model 映射数据结构。旧接口还有部分内嵌查询，新版写入沿用现有服务，未设独立 Repository 层。
- 请求级会话从 Bearer 解析用户，查询与写入按账号所有权过滤；复合外键约束关系的归属。一致性写入用 SQLite 写锁事务。版本编辑检查 `expected_revision`，创建收据和动作收据与应用事务一致提交。恢复绑定原删除版本。
- Access JWT 在内存。浏览器经 HttpOnly Refresh Cookie 恢复与轮换，服务端检查签名、`sid`、撤销、闲置和绝对期限。Web Locks 协调续期，跨标签页通知按 origin。隔离开发启动器按对外端口命名 Cookie，生产继续用 `__Host-lifeos_refresh` 和受信 HTTPS Origin。现行状态和待复验故障见 [项目状态](context/PROJECT_STATUS.md)。
- 应用启动要求目标 SQLite v17 并检查结构。迁移由显式流程调用。模型、字段、索引和联合外键见 [目标结构](DATABASE_SCHEMA.md)，启动和真实数据边界见 [SQLite 手册](DATABASE_RUNBOOK.md)。
- 请求字段、响应、错误及兼容路径由 [API 契约](BACKEND_API_CONTRACT.md#现行接口导航)维护。当前 Router 表包括数据包导入导出、偏好、简报、认证、旧日程和新版计划／执行／历史；API 已注册与页面已开放分开核对。

### UI 设计系统与交付边界

- [全局样式](../frontend/src/assets/styles/)和 [Ant Design Vue 主题](../frontend/src/theme/antd-theme.ts)提供浅色绿色主题。公共日历、选择器、弹窗和表单承载键盘、焦点、校验与减弱动效。[工程手册](ENGINEERING.md#4-ui-与验收)记录规范，[UI 索引](features/desktop-ui/UI_IMPLEMENTATION_INDEX.md)对应正式 Figma Frame 及技术差异。
- [F-AUDIT-01](audits/F_AUDIT_01.md)保留审计前证据并追踪 FIX-A／FIX-B。自动化覆盖、现场人工复验、闪烁、续期 409 和 P3 按[当前状态](context/PROJECT_STATUS.md)区分。浏览器矩阵见 [E2E 手册](../frontend/docs/E2E_TESTING.md)，后续交付依赖见[路线图](context/DEVELOPMENT_ROADMAP.md)。
