# V1.0 批次 1：习惯历史机制

B1-A 只读审查之后，本轮用户已确认产品规则并授权 B1-B 后端实施：周目标采用 flexible 周一周期；未来生效、归档保留历史、按当日规则补记；SQLite 仅隔离迁移；前端接入、真实数据库和调度操作未授权。

## 已实现范围

| 项目 | 内容与证据入口 |
| --- | --- |
| B1-B-01 · v9 | [迁移器](../../../backend/app/db/migrations.py)新增规则版本及同账号关联，保留历史打卡和已存快照。基线重用旧 Habit 的 ID／创建日／名称／备注，不能还原旧值；旧时间为空，早于创建日的行保留并输出计数。 |
| B1-B-02 · 规则与写入 | [规则服务](../../../backend/app/services/habit_rules.py)在写事务中校验归属、最新有效规则和时间，禁止编辑已生效规则及删除正式习惯。已有预约需显式 PATCH 或继续按原日生效；同日重复版本返回 409。 |
| B1-B-03 · 历史与统计 | [统计服务](../../../backend/app/services/habit_stats.py)返回历史名称、每日义务、加权汇总及独立周进度。[快照服务](../../../backend/app/services/history_snapshots.py)复用日投影，旧 v1 快照直接读已保存内容。 |
| B1-B-04 · API | [契约](../../BACKEND_API_CONTRACT.md#b1-b-规则统计与关联接口)定义请求、错误、示例和 B1-C 消费的字段。现有关联对象是当前每日 Plan；未来阶段目标另行设计。 |
| B1-B-05 · 验证 | [服务、API 与约束](../../../backend/tests/test_habit_history.py)、[迁移](../../../backend/tests/test_migrations.py)、[冻结快照](../../../backend/tests/test_history_snapshot_api.py)。只使用隔离标记 `0x4C4F4532` 的迁移验收库，使用[数据安全工具](../../DATABASE_RUNBOOK.md)严格检查版本和结构。 |

## 本轮验收（2026-11-17）

在 `backend/` 下运行，测试进程禁用 dotenv，移除外部模型密钥环境变量。如下两次运行分别通过 68/68 和 210/210，失败 0、跳过 0，退出码均为 0。

```powershell
$env:PYTHON_DOTENV_DISABLED = '1'
& './.venv/Scripts/python.exe' -B tests/run_isolated.py tests.test_habit_history tests.test_habit_api tests.test_habit_database tests.test_history_snapshot_api tests.test_migrations tests.test_database_safety
& './.venv/Scripts/python.exe' -B tests/run_isolated.py
```

验证了 v8 → v9 保留原 ID、历史打卡（包括早于旧创建日的异常记录）和冻结快照；v5 → v9 在 v9 步骤注入失败后，源库回滚至 v5 且原文件指纹不变，预升级备份可读。同一隔离链随后成功迁移至 v9，且通过严格检查与重复执行验证。

## B1-C 前端适配

B1-C 授权范围：消费 B1-B 的 Habit 接口，适配 Habits、Dashboard、实时 History 和已有计划关联；只在隔离 v9 运行。后端、迁移、契约和真实数据不在本轮授权内。

| 任务 | 前端实现与验收范围 |
| --- | --- |
| B1-C-01 · 规则与打卡 | [习惯页](../../../frontend/src/views/HabitsView.vue)使用详细定义、指定日规则、规则历史和带审计的打卡。上海当天创建，修改默认上海次日；新预约用 POST，已经存在的未来规则须显式用 PATCH。归档／恢复保留旧记录，页面不提供物理删除入口。历史补记按所选日有效规则执行。 |
| B1-C-02 · 统计与冻结 | [习惯 Store](../../../frontend/src/stores/habits.ts)读取每日与区间 stats、每周分段；[总览](../../../frontend/src/views/DashboardView.vue)和[历史](../../../frontend/src/views/HistoryView.vue)使用服务端日统计。无应做项的习惯率为空，周目标不进每日分母。历史详情用当日规则、审计和周进度补充实时视图；既有 v1 冻结快照直接读取保存的 JSON。 |
| B1-C-03 · 关联与 API 边界 | [习惯管理](../../../frontend/src/components/habits/HabitManagement.vue)新增计划关系查询、添加、解除和查看详情；契约只返回计划 ID，标题／时间／完成状态以本账号的计划范围接口为准。[请求校验](../../../frontend/src/utils/apiClient.ts)校验规则、统计、审计与 204；延用旧创建幂等键恢复和账号缓存隔离。 |
| B1-C-04 · 隔离验收 | [E2E 指南](../../../frontend/docs/E2E_TESTING.md)说明 v9 夹具、固定上海业务时钟和对应浏览器用例。生产库迁移、真实账号联调和人工验收留待另行授权。 |

正式契约的 B1-B 接口、字段及状态码未变更。History 章节仍有“B1-C 待接入”的历史状态说明；当前前端消费以 B1-B 接口表和代码为准，本批不改契约。

改动清单（仅本轮）：

- 页面：`frontend/src/views/{Habits,Dashboard,History}View.vue`。
- 组件：`frontend/src/components/habits/{HabitFormCard,HabitWeekChart,HabitDayDetails,HabitManagement,HabitWeeklyProgress}.vue`、`dashboard/HabitSummary.vue`、`history/DayDetailPanel.vue`。
- 数据与请求：`frontend/src/composables/{useHabitRead,useDailyRecord}.ts`、`config/api.ts`、`stores/{habits,sessionWriteLock}.ts`、`types/index.ts`、`utils/{apiClient,date,habitLabels}.ts`。
- 测试：`frontend/tests/workspace.test.mjs`、`tests/e2e/fixtures/database.py`、`tests/e2e/functional/{habits,history,settings,workspace}.spec.ts`、`tests/e2e/smoke/login.spec.ts`（后三组在 `frontend/` 下）。
- 文档：本页、`frontend/docs/E2E_TESTING.md`、`docs/features/history/REQUIREMENTS.md`、`docs/context/{PROJECT_STATUS,DEVELOPMENT_ROADMAP}.md`。

2026-11-17 验证：`npm test` 52 通过、0 失败、0 跳过（退出 0）；`npm run type-check`、`npm run build` 与 `git diff --check` 都退出 0。Chromium 定向及关联回归 73 通过、0 失败、0 跳过（退出 0，10.9 分钟；包括 Habits 5/5、History 7/7）。范围为 Habits、History、Workspace、桌面 UI、可靠性、创建幂等、写入恢复和登录八个 spec。首次联调暴露了冷启动超时、历史审计展开状态丢失、错误态重试定位和 Tasks／Settings 窄屏焦点问题，最终复跑全部通过；未改 Tasks／Settings 页面。

Chromium 产物在 `frontend/playwright-report/run-C694Cz/` 和 `frontend/test-results/run-C694Cz/`。真实 FastAPI 经 Vite 代理访问该轮独立 SQLite，用只读 PRAGMA 确认版本 9、隔离标记 `0x4C4F4532`。1280×800、1440×900、1920×1080 的截图位于该轮 `functional-desktop-ui-round1-*` 子目录；375px 通过习惯管理／关联和 History 冻结快照用例。真实开发库未连接或迁移，前后文件大小和最后修改时间一致。

截至 B1-C 交付：前端已实现、隔离自动化已验证。当前契约没有按用户返回全部习惯历史规则的批量接口，也没有按 ID 读取计划详情的接口；实时历史详情逐个查询候选习惯的当日规则，计划管理读取本人计划范围。查询成本和联合验收结论见 B1-D。

B1-D 建议在隔离 v9 先对照改名跨生效日期、归档期间和恢复后的打卡权限、跨周分段后端数据、两个账户的计划关联和迁入的旧 v1 快照。

## B1-D 自动化联合验收

2026-11-18 原始隔离自动化验收结论为 **PARTIAL PASS**。真实 HTTP 通过规则历史、打卡审计、加权日统计、周分段和数据隔离；真实 Chromium 通过预约修改、关联、History v1 冻结兼容和切号。新增用例最终 3/4（1 失败、0 跳过，退出 1），既有 Chromium 101/101；后端专项 68/68、全量 210/210，Node 52/52，类型和生产构建通过。隔离库 v9、标记 `0x4C4F4532`、完整性 ok，外键违规 0。[原始验收报告、截图和命令](../../audits/HABIT_HISTORY_B1_D_ACCEPTANCE_2026-11-18.md)

产品负责人于 2026-11-18 确认 V1.0 统一采用北京时间（UTC+8，`Asia/Shanghai`），当时批准 B1D-001（P1）延期。2026-11-28 在 F-INT-02B-FIX 统一所有模式的默认业务日。在洛杉矶时区的 Chromium 复跑周日 23:59 至周一 00:01 原场景，保留的工作日断言通过。原 B1-D 失败证据与联合验收结论继续留档。[定向复验](../desktop-ui/F_INT_02B_FIX.md) · [业务时区决议](../../context/DEVELOPMENT_ROADMAP.md#v10-业务时区)

批次 1 保持开放。B1D-003（P2）仍缺 Plans 归档能力，待确认它是否属于批次 1 验收范围，当前尚不能认定中国时区范围内的条件均已满足。B1D-002（P2）History 规则请求扇出和 B1D-004（P3）计划目录全量读取均已量测并留档。

## HABIT-LINK-T001 V1.0 后端第三批

- 状态为已验收。2026-11-19 用户确认后端第二批通过，授权第三批 Habit、PlanHabit 和 TaskHabit 联动，并于第四批开工前确认第三批通过。
- v12 保留原每日 Plan 边及 v9 规则时间线。长期 Plan 边独立存储，复合外键校验 Phase 和账号。Task 完成使用原审计事件，来源区分 `manual`、`task` 和迁移 `legacy`。默认重开保留，明确撤销仅释放所选来源。Habit 独立取消可结束当日全部有效来源。
- 隔离全量 247/247，其中原 237 项全部通过，新增 v12 专项 10/10，v10 专项 12/12，v11 专项 9/9。全量 0 失败、0 跳过。覆盖多任务并发完成及撤销、重复操作重放、解绑竞争、中途失败整单回滚、旧规则和统计，以及草稿恢复期间无义务。
- 空库、v5、v9、v10 和非空 v11 的迁移与回滚通过。真实 v5 的隔离副本九张旧表逐行对账一致，保留 9 个 Habit、66 条打卡、49 条旧每日 Plan 和 2 个 Task。新增 66 条来源未知的 `legacy` 记录，推断关联为零。完整性及外键检查通过，真实库原文件指纹一致。
- 在 `backend` 运行 `python tests/run_isolated.py`。[v12 专项](../../../backend/tests/test_habit_linkage_v12.py) · [后端契约](../../BACKEND_API_CONTRACT.md#v10-长期关联与打卡来源)

## 待授权与遗留

- 正式迁移：真实库最后正式确认 v5；未执行 v5 → v9。保留原库，独立审批和验证备份后才能迁移。
- 旧运维脚本：`seed_demo` 的旧写入和清理流程不适用于 v9 习惯历史，勿在 v9 使用其写操作。Windows Daily Brief 调度脚本的 v8 固定前置检查未改，独立验收环境不受本批修改，升级时需另行协调。
