# LifeOS 按模块加载索引

从与任务匹配的行选择入口。先看目标文件与实际调用方，变更跨边界时再追到契约、决策或相关测试。日常启动见 [README.md](README.md)。

## 功能规格入口

| 功能 | 规格或核对入口 |
| --- | --- |
| Auth | 尚未建档。[认证契约](../BACKEND_API_CONTRACT.md#服务与认证)及下方 Auth 行。 |
| Habits | 尚未建档。[习惯契约](../BACKEND_API_CONTRACT.md#habits-与打卡)及下方 Habits 行。 |
| Plans | 尚未建档。[计划契约](../BACKEND_API_CONTRACT.md#plans)及下方 Plans 行。 |
| Tasks | [需求](../features/tasks/REQUIREMENTS.md) · [设计](../features/tasks/DESIGN.md) · [任务](../features/tasks/TASKS.md) |
| History | [需求](../features/history/REQUIREMENTS.md) · [设计](../features/history/DESIGN.md) · [任务与审批](../features/history/TASKS.md) · [快照 API 契约](../BACKEND_API_CONTRACT.md#history实时聚合与手动快照) · [浏览器专项](../../frontend/tests/e2e/functional/history.spec.ts)。 |
| Settings | [需求](../features/settings/REQUIREMENTS.md) · [设计](../features/settings/DESIGN.md) · [实施台账](../features/settings/TASKS.md) · [现有偏好与接口草案](../BACKEND_API_CONTRACT.md#settings用户偏好)。 |

## 源码、契约与测试

| 模块 | 入口与源码 | 专项文档与验证 |
| --- | --- | --- |
| Auth | [认证路由](../../backend/app/routers/auth.py)、[轮换服务](../../backend/app/services/auth_sessions.py)、[JWT](../../backend/app/core/security.py)、[鉴权](../../backend/app/dependencies.py)、[Auth Store](../../frontend/src/stores/auth.ts)、[请求层](../../frontend/src/utils/apiClient.ts)、[跨标签页协调](../../frontend/src/utils/authCoordinator.ts)、[守卫](../../frontend/src/router/workspaceGuard.ts)、[登录表单](../../frontend/src/components/layout/AuthDialog.vue) | [认证契约](../BACKEND_API_CONTRACT.md#服务与认证)、[Cookie ADR](../adr/0002-cookie-refresh-sessions.md)、[认证 API 测试](../../backend/tests/test_auth.py)、[轮换测试](../../backend/tests/test_auth_sessions.py)、[登录 E2E](../../frontend/tests/e2e/smoke/login.spec.ts)、[前端单测](../../frontend/tests/workspace.test.mjs) |
| Database | [引擎与启动校验](../../backend/app/db/database.py)、[版本迁移](../../backend/app/db/migrations.py)、[迁移 CLI](../../backend/scripts/migrate.py)、[ORM 模型](../../backend/app/models/) | [迁移 ADR](../adr/0001-sqlite-versioned-migrations.md)、[备份与恢复](../BACKEND_API_CONTRACT.md#开发库升级和恢复迁移操作手册)、[迁移测试](../../backend/tests/test_migrations.py) |
| Habits | [页面](../../frontend/src/views/HabitsView.vue)、[Store](../../frontend/src/stores/habits.ts)、[请求入口](../../frontend/src/utils/habitsApi.ts)、[路由](../../backend/app/routers/habits.py) | [习惯契约](../BACKEND_API_CONTRACT.md#habits-与打卡)、[后端测试](../../backend/tests/test_habit_api.py)、[E2E](../../frontend/tests/e2e/functional/habits.spec.ts) |
| Plans | [页面](../../frontend/src/views/PlansView.vue)、[Store](../../frontend/src/stores/plans.ts)、[请求层的 plansApi](../../frontend/src/utils/apiClient.ts)、[路由](../../backend/app/routers/plans.py) | [计划契约](../BACKEND_API_CONTRACT.md#plans)、[后端测试](../../backend/tests/test_plan_api.py)、[E2E](../../frontend/tests/e2e/functional/plans.spec.ts) |
| Tasks | [页面](../../frontend/src/views/TasksView.vue)、[列表按钮](../../frontend/src/components/tasks/TaskList.vue)、[表单](../../frontend/src/components/tasks/TaskFormCard.vue)、[Store](../../frontend/src/stores/tasks.ts)、[请求层的 tasksApi](../../frontend/src/utils/apiClient.ts)、[路由](../../backend/app/routers/tasks.py) | [任务契约](../BACKEND_API_CONTRACT.md#tasks前后端已接入)、[后端测试](../../backend/tests/test_task_api.py)、[失败与隔离 E2E](../../frontend/tests/e2e/functional/tasks.spec.ts)、[跨页联动 E2E](../../frontend/tests/e2e/functional/workspace.spec.ts) |
| History | [页面](../../frontend/src/views/HistoryView.vue)、[快照 Store](../../frontend/src/stores/historySnapshots.ts)、[每日聚合](../../frontend/src/composables/useDailyRecord.ts)、[统计](../../frontend/src/utils/stats.ts)、[日期](../../frontend/src/utils/date.ts)；[快照路由](../../backend/app/routers/history.py)、[服务](../../backend/app/services/history_snapshots.py) | [开发阶段 D](DEVELOPMENT_ROADMAP.md#d-明确日期历史和设置的持久化语义)、[API 测试](../../backend/tests/test_history_snapshot_api.py)、[跨页联动 E2E](../../frontend/tests/e2e/functional/workspace.spec.ts) |
| Settings | [页面](../../frontend/src/views/SettingsView.vue)、[偏好 Store](../../frontend/src/stores/app.ts)、[Auth Store](../../frontend/src/stores/auth.ts) | [设置 E2E](../../frontend/tests/e2e/functional/workspace.spec.ts)。周起始偏好当前仅在前端会话保存。 |
| UI | [公共组件](../../frontend/src/components/common/)、[设计变量](../../frontend/src/assets/styles/variables.css)、[主题](../../frontend/src/theme/antd-theme.ts)、[图标](../../frontend/src/assets/icons/README.md)、[页面](../../frontend/src/views/) | [工程手册的 UI 约定](../ENGINEERING.md#4-ui-与验收)、[响应式 E2E](../../frontend/tests/e2e/responsive/workspace.spec.ts)、[视觉候选](../../frontend/tests/e2e/visual/pages.spec.ts) |
| E2E | [Playwright 配置](../../frontend/playwright.config.ts)、[运行器](../../frontend/tests/e2e/fixtures/run.mjs)、[隔离库夹具](../../frontend/tests/e2e/fixtures/database.py)、[用例目录](../../frontend/tests/e2e/) | [E2E 手册](../../frontend/docs/E2E_TESTING.md)。按模块选具体用例。 |
| Deployment | [后端配置](../../backend/app/core/config.py)、[后端环境模板](../../backend/.env.example)、[前端环境模板](../../frontend/.env.example)、[Vite 代理](../../frontend/vite.config.js)、[启动入口](../../backend/app/main.py) | [本地运行](../../README.md#本地运行)、[生产 Cookie 与同源配置](../adr/0002-cookie-refresh-sessions.md#同源与浏览器协调)、[数据库备份与恢复](../BACKEND_API_CONTRACT.md#开发库升级和恢复迁移操作手册) |
