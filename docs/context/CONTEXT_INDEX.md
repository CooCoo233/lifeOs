# LifeOS 按模块加载索引

从与任务匹配的行选择入口。先看目标文件与实际调用方，变更跨边界时再追到契约、决策或相关测试。日常启动见 [README.md](README.md)。

LifeOS V1.0 的唯一业务时区为北京时间（UTC+8，`Asia/Shanghai`）。B1D-001 已定向复验通过。跨模块业务日期、统计周期及后续范围查阅[业务时区决议](DEVELOPMENT_ROADMAP.md#v10-业务时区)。

角色入口见[权威来源](README.md#权威来源与角色入口)。最新前端实证见 [F-AUDIT-01 与整改](../audits/F_AUDIT_01.md)，下列早期报告用作历史追溯。

## 功能规格入口

前端已复现问题、暂缓事项和修复证据集中在 [前端可靠性问题台账](../audits/FRONTEND_RELIABILITY.md)。
跨前后端审查结论及两项 P1 的历史证据见 [REL-004 后整体健壮性审查](../audits/SYSTEM_ROBUSTNESS_POST_REL004.md)。
真实 HTTP 联合回归、三种桌面视口和待验收条件的历史证据见 [系统联合验收记录](../audits/SYSTEM_JOINT_ACCEPTANCE_2026-11-16.md)。
当前白盒、真实 HTTP、SQLite、Chromium 全量及新增 QA-001～003 见 [全面技术质量审查](../audits/TECHNICAL_QUALITY_REVIEW_2026-11-16.md)。
创建恢复与已有记录解耦见 [SYS-001 任务及验证台账](../features/write-recovery/TASKS.md#sys-001-待恢复创建与已有记录写操作解耦)。
数据库日志脱敏见 [SYS-002 修复记录](../audits/SYSTEM_ROBUSTNESS_POST_REL004.md#sys-002-修复记录2026-11-16)及[故障注入测试](../../backend/tests/test_database_log_security.py)。

| 功能 | 规格或核对入口 |
| --- | --- |
| Auth | 尚未建档。[认证契约](../BACKEND_API_CONTRACT.md#服务与认证)及下方 Auth 行。 |
| Dashboard／Daily Brief | [需求](../features/daily-brief/REQUIREMENTS.md) · [方案 A：知识筛选、v8 与兼容](../features/daily-brief/DESIGN.md#brief-d010-方案-a-知识素材筛选) · [任务台账](../features/daily-brief/TASKS.md) · [现行 GET／POST 契约](../BACKEND_API_CONTRACT.md#daily-brief当日全局简报) · [T004 联合验收](../audits/DAILY_BRIEF_JOINT_ACCEPTANCE_2026-11-16.md) · [供方调研与 B1 历史验证](../features/daily-brief/PROVIDER_RESEARCH.md) · [B2 v8 隔离证据](../features/daily-brief/TASKS.md#t005-b2-后端实施2026-11-17) · [B3 前端适配与验证](../features/daily-brief/TASKS.md#t005-b3-前端适配2026-11-17) · [T005-C 素材许可、真实排序与样本](../features/daily-brief/CONTENT_ACCEPTANCE.md) · [T006-B Runner 用法、退出码及日志](../features/daily-brief/DESIGN.md#t006-b-统一-runner) · [T006-D 真实 Windows 验收证据](../features/daily-brief/TASKS.md#t006-d-验收证据) · [T006-D3 手动启动专项与关闭证据](../features/daily-brief/TASKS.md#t006-d3-实际运行验收) · [Windows 调度、日志与云迁移](../features/daily-brief/SCHEDULER_RUNBOOK.md) |
| Habits | 尚未建档。[习惯契约](../BACKEND_API_CONTRACT.md#habits-与打卡)及下方 Habits 行。 |
| 旧每日计划与新版安排／周期 | [产品边界](../../LifeOS%20产品规格.md#现行交付边界) · [现行接口导航](../BACKEND_API_CONTRACT.md#现行接口导航) · 下方 Plans 行。 |
| Goal、Milestone、长期 Plan、Phase | [产品规则](../../LifeOS%20产品规格.md#20-goal目标与里程碑) · [前后端台账](../features/desktop-ui/TASKS.md#f-int-02c-前端规划创建) · [核心创建契约](../BACKEND_API_CONTRACT.md#规划实体创建接入f-int-02c) · [规划浏览器专项](../../frontend/tests/e2e-v14/planning-create.spec.ts) |
| Habits／Plans GET 校验 | [需求](../features/habits-plans-reads/REQUIREMENTS.md) · [设计](../features/habits-plans-reads/DESIGN.md) · [任务](../features/habits-plans-reads/TASKS.md) |
| Habits／Plans／Tasks 写入恢复 | [需求](../features/write-recovery/REQUIREMENTS.md) · [设计](../features/write-recovery/DESIGN.md) · [任务](../features/write-recovery/TASKS.md) |
| REL-004 创建幂等 | [需求](../features/create-idempotency/REQUIREMENTS.md) · [设计与迁移](../features/create-idempotency/DESIGN.md) · [任务与审批](../features/create-idempotency/TASKS.md) · [API 契约](../BACKEND_API_CONTRACT.md#创建幂等rel-004) · [后端专项](../../backend/tests/test_create_idempotency_api.py) · [浏览器专项](../../frontend/tests/e2e/functional/create-idempotency.spec.ts) |
| V1.0 批次 1 习惯历史 | [规则与任务台账](../features/habit-history/TASKS.md) · [规则、统计和关联契约](../BACKEND_API_CONTRACT.md#b1-b-规则统计与关联接口) · [后端专项](../../backend/tests/test_habit_history.py) · [B1-D 联合验收、截图和风险](../audits/HABIT_HISTORY_B1_D_ACCEPTANCE_2026-11-18.md) |
| Tasks | [需求](../features/tasks/REQUIREMENTS.md) · [设计](../features/tasks/DESIGN.md) · [任务](../features/tasks/TASKS.md) |
| History | [需求](../features/history/REQUIREMENTS.md) · [设计](../features/history/DESIGN.md) · [任务与审批](../features/history/TASKS.md) · [快照 API 契约](../BACKEND_API_CONTRACT.md#history实时聚合与手动快照) · [浏览器专项](../../frontend/tests/e2e/functional/history.spec.ts)。 |
| Health | [需求](../features/health/REQUIREMENTS.md) · [设计](../features/health/DESIGN.md) · [任务台账](../features/health/TASKS.md) · [API 契约](../BACKEND_API_CONTRACT.md#健康数据intervals) |
| Settings | [需求](../features/settings/REQUIREMENTS.md) · [设计](../features/settings/DESIGN.md) · [实施台账](../features/settings/TASKS.md) · [用户偏好契约](../BACKEND_API_CONTRACT.md#settings用户偏好)。 |

## 源码、契约与测试

| 模块 | 入口与源码 | 专项文档与验证 |
| --- | --- | --- |
| Auth | [认证路由](../../backend/app/routers/auth.py)、[轮换服务](../../backend/app/services/auth_sessions.py)、[JWT](../../backend/app/core/security.py)、[鉴权](../../backend/app/dependencies.py)、[Auth Store](../../frontend/src/stores/auth.ts)、[请求层](../../frontend/src/utils/apiClient.ts)、[跨标签页协调](../../frontend/src/utils/authCoordinator.ts)、[守卫](../../frontend/src/router/workspaceGuard.ts)、[登录表单](../../frontend/src/components/layout/AuthDialog.vue) | [认证契约](../BACKEND_API_CONTRACT.md#服务与认证)、[Cookie ADR](../adr/0002-cookie-refresh-sessions.md)、[宽限期重放 ADR](../adr/0003-grace-window-idempotent-refresh.md)、[JWT 会话 ADR](../adr/0004-jwt-sid-and-optional-plan-revision.md)、[认证 API 测试](../../backend/tests/test_auth.py)、[轮换测试](../../backend/tests/test_auth_sessions.py)、[登录 E2E](../../frontend/tests/e2e/smoke/login.spec.ts)、[前端单测](../../frontend/tests/workspace.test.mjs) |
| Database | [目标 v17 结构](../DATABASE_SCHEMA.md)、[引擎与启动校验](../../backend/app/db/database.py)、[版本迁移](../../backend/app/db/migrations.py)、[ORM 模型](../../backend/app/models/) | [SQLite 手册](../DATABASE_RUNBOOK.md)、[迁移测试](../../backend/tests/test_migrations.py)、[隔离恢复测试](../../backend/tests/test_database_safety.py) |
| 新版规划及关系 | [规划 Router](../../backend/app/routers/core_api.py)、[规划客户端](../../frontend/src/utils/planningApi.ts)、[Goal Store](../../frontend/src/stores/goals.ts)、[Plan Store](../../frontend/src/stores/longTermPlans.ts)、[关系服务](../../backend/app/services/history_relationships.py) | [规划实现](../features/desktop-ui/F_INT_02C.md)、[创建后端回归](../../backend/tests/test_planning_creation_v2.py) |
| 新版写入与冲突 | [创建恢复](../../frontend/src/stores/keyedCreate.ts)、[动作恢复](../../frontend/src/stores/operationRecovery.ts)、[三方比较](../../frontend/src/composables/useEditConflict.ts) | [新版写入工程规则](../ENGINEERING.md#31-新版写入与公共表单)、[FIX-A 专项](../../frontend/tests/e2e-v14/audit-fix-a.spec.ts) |
| Habits | [页面](../../frontend/src/views/HabitsView.vue)、[Store](../../frontend/src/stores/habits.ts)、[请求入口](../../frontend/src/utils/habitsApi.ts)、[路由](../../backend/app/routers/habits.py) | [习惯契约](../BACKEND_API_CONTRACT.md#habits-与打卡)、[后端测试](../../backend/tests/test_habit_api.py)、[E2E](../../frontend/tests/e2e/functional/habits.spec.ts) |
| Plans | [页面](../../frontend/src/views/PlansView.vue)、[Store](../../frontend/src/stores/plans.ts)、[请求层的 plansApi](../../frontend/src/utils/apiClient.ts)、[路由](../../backend/app/routers/plans.py) | [计划契约](../BACKEND_API_CONTRACT.md#plans)、[可选版本 ADR](../adr/0004-jwt-sid-and-optional-plan-revision.md)、[后端测试](../../backend/tests/test_plan_api.py)、[E2E](../../frontend/tests/e2e/functional/plans.spec.ts) |
| Tasks | [页面](../../frontend/src/views/TasksView.vue)、[列表按钮](../../frontend/src/components/tasks/TaskList.vue)、[表单](../../frontend/src/components/tasks/TaskFormCard.vue)、[Store](../../frontend/src/stores/tasks.ts)、[请求层的 tasksApi](../../frontend/src/utils/apiClient.ts)、[路由](../../backend/app/routers/tasks.py) | [任务契约](../BACKEND_API_CONTRACT.md#tasks前后端已接入)、[后端测试](../../backend/tests/test_task_api.py)、[失败与隔离 E2E](../../frontend/tests/e2e/functional/tasks.spec.ts)、[跨页联动 E2E](../../frontend/tests/e2e/functional/workspace.spec.ts) |
| History | [页面](../../frontend/src/views/HistoryView.vue)、[快照 Store](../../frontend/src/stores/historySnapshots.ts)、[每日聚合](../../frontend/src/composables/useDailyRecord.ts)、[统计](../../frontend/src/utils/stats.ts)、[日期](../../frontend/src/utils/date.ts)；[快照路由](../../backend/app/routers/history.py)、[服务](../../backend/app/services/history_snapshots.py) | [开发阶段 D](DEVELOPMENT_ROADMAP.md#d-明确日期历史和设置的持久化语义)、[API 测试](../../backend/tests/test_history_snapshot_api.py)、[跨页联动 E2E](../../frontend/tests/e2e/functional/workspace.spec.ts) |
| Settings | [页面](../../frontend/src/views/SettingsView.vue)、[Preferences Store](../../frontend/src/stores/preferences.ts)、[Auth Store](../../frontend/src/stores/auth.ts) | [设置 E2E](../../frontend/tests/e2e/functional/settings.spec.ts)。周起始偏好按账号持久化。 |
| UI | [公共组件](../../frontend/src/components/common/)、[设计变量](../../frontend/src/assets/styles/variables.css)、[主题](../../frontend/src/theme/antd-theme.ts)、[图标](../../frontend/src/assets/icons/README.md)、[页面](../../frontend/src/views/) | [工程手册的 UI 约定](../ENGINEERING.md#4-ui-与验收)、[响应式 E2E](../../frontend/tests/e2e/responsive/workspace.spec.ts)、[视觉候选](../../frontend/tests/e2e/visual/pages.spec.ts) |
| E2E | [Playwright 配置](../../frontend/playwright.config.ts)、[运行器](../../frontend/tests/e2e/fixtures/run.mjs)、[隔离库夹具](../../frontend/tests/e2e/fixtures/database.py)、[用例目录](../../frontend/tests/e2e/) | [E2E 手册](../../frontend/docs/E2E_TESTING.md)。按模块选具体用例。 |
| Deployment | [后端配置](../../backend/app/core/config.py)、[后端环境模板](../../backend/.env.example)、[前端环境模板](../../frontend/.env.example)、[Vite 代理](../../frontend/vite.config.js)、[启动入口](../../backend/app/main.py) | [本地运行](../../README.md#本地运行)、[生产 Cookie 与同源配置](../adr/0002-cookie-refresh-sessions.md#同源与浏览器协调)、[数据库备份与恢复](../BACKEND_API_CONTRACT.md#开发库升级和恢复迁移操作手册) |
