# Settings D2 实施台账

SET-T001 至 SET-T005 已实现并通过各自的隔离验证，D2 等待最终验收。正式 API 使用 `week_start` 和 `updated_at`。见[需求](REQUIREMENTS.md)、[设计草案](DESIGN.md)、[正式契约](../../BACKEND_API_CONTRACT.md#settings用户偏好)和[维护流程](../../context/CONTEXT_MAINTENANCE.md#规格驱动开发)。

## 审批证据记录

| 审批 | 状态 | 等待确认的范围 |
| --- | --- | --- |
| 确认一 · 后端需求、设计和验收 | 2026-11-12 已确认 | 用户消息《LifeOS D2 Settings — 后端第一批实施授权》第四至六节。采用 `week_start` 和 UTC `updated_at`，默认值由 GET 返回。早期设计中的字段命名、表默认值和前端交互仍以各自的正式授权为准 |
| 确认二 · 实施批次 | 2026-11-12 已确认 | 同一消息仅批准 SET-T001、SET-T002，并指定后端和三份文档的改动范围 |
| 确认一、二 · 前端数据层 | 2026-11-12 已确认 | 用户消息《LifeOS D2 Settings — 前端第一批实施授权》批准 SET-T003 的字段、状态、会话隔离、失败核对与验证。SET-T004、SET-T005 待另批确认 |
| 确认一、二 · 前端页面接入 | 2026-11-12 已确认 | 用户消息《LifeOS D2 · SET-T004 前端页面接入》批准 Settings 显式保存、History 月历联动及本批验证。SET-T005 与真实库升级仍待确认 |
| 确认一、二 · 真实联调与回归 | 2026-11-12 已确认 | 用户消息《LifeOS D2 · SET-T005 前后端真实联调与最终回归》批准隔离 v5 夹具、真实 API 和浏览器回归。真实库升级仍未授权 |
| 确认一、二 · SET-T005 复验 | 2026-11-15 已确认 | 用户消息《LifeOS SET-T005：Settings / History 真实 API 联调与完整回归》批准当前工作区的隔离 v5 复验、覆盖补充和相关文档更新 |
| 真实库操作 | 未授权 | 独立于前两项。目标数据库、操作、备份和回退方案须另行确认 |

## SET-T001 偏好表与 v5 迁移

- **状态** 已验证，待验收。对应 SET-R002、R005、R006 和 SET-D001、D004。
- **依赖** 两道确认。以 D1 的 v4 迁移链为基础，隔离实施不依赖真实库升级。
- **实际文件** [模型](../../../backend/app/models/user_preference.py)、[模型注册](../../../backend/app/models/__init__.py)、[迁移](../../../backend/app/db/migrations.py)、[迁移测试](../../../backend/tests/test_migrations.py)。
- **验证结果** 空库可初始化至 v5。v4 → v5 保留八张原表的结构、索引和全部记录，含认证数据与快照内容。v3 → v4 → v5 在执行 v5 前确认 v4 表已创建。重跑无副作用，新表为空，主键、CHECK 和外键通过验证。注入失败后 v3 或 v4 的版本和数据恢复，新版拒绝在 v4 启动。
- **测试与回退** 在 `backend/` 使用 `./.venv/Scripts/python.exe -B tests/run_isolated.py test_migrations`。迁移失败时验证版本和数据随事务恢复。成功后若需回退，由 SET-D004 的备份流程处理；此任务禁止真实库迁移。

## SET-T002 当前账号偏好 API

- **状态** 已验证，待验收。对应 SET-R002、R004、R005 和 SET-D001、D002。
- **依赖** SET-T001。
- **实际文件** [Schema](../../../backend/app/schemas/preferences.py)、[服务](../../../backend/app/services/preferences.py)、[路由](../../../backend/app/routers/preferences.py)、[路由注册](../../../backend/app/routers/api.py)、[API 测试](../../../backend/tests/test_preferences_api.py)和[正式契约](../../BACKEND_API_CONTRACT.md#settings用户偏好)。
- **范围与验收** GET 无行返回周一且偏好表无写入；PATCH 提交完整返回，一账号一行，重复同值等价，独立请求会话可读回。双账号验证，以及并发提交后的读回、非法类型／字段、空 PATCH、未认证与存储故障的状态和错误格式。
- **测试与回退** 在 `backend/` 运行隔离 API 专项并复跑后端全量。失败时保留前端未接入状态，修正该批次或撤回路由注册。测试验证失败写入不留半成品。

## SET-T003 请求层与会话状态

- **状态** 已验证。对应 SET-R002、R004、R005 和 SET-D002、D003。
- **依赖** SET-T002 的响应和错误边界稳定。
- **实际文件** [API 路径](../../../frontend/src/config/api.ts)、[请求层](../../../frontend/src/utils/apiClient.ts)、[类型](../../../frontend/src/types/index.ts)、[独立偏好 Store](../../../frontend/src/stores/preferences.ts)和[前端单测](../../../frontend/tests/workspace.test.mjs)。现有页面及 app Store 的会话内设置由 SET-T004 切换。
- **范围与验收** 新增读取和保存方法及响应校验，合并同会话首次读取，管理确认值、写锁和重试。用可控的请求顺序验证切号后旧 GET／PATCH 与清理回调都无法覆盖或解锁新会话。验证会话内续期不重置、网络结果未知读回、读回不符或再次失败时维持诚实状态。保留现有页面入口到 SET-T004 完成替换。
- **测试与回退** `npm test`、`npm run type-check`、`npm run build`。发现串号或确认状态错误时停止 UI 接入，独立修正请求或 Store，现有页面继续走旧会话行为。
- **实际结果** 2026-11-12，`npm test` 27 通过、0 失败、0 跳过、退出码 0，含 11 项新增 Preferences 用例。`npm run type-check` 与 `npm run build` 均退出 0。首轮单测的 2 个失败来自以 Promise 对象身份断言去重，改为按实际 GET 次数和调用结果验证后通过。前端浏览器夹具仍要求 v4，实际浏览器联调留在后续批次。本轮未启动任何数据库。
- **页面接入提示** `load()` 复用会话内成功结果，`reload()` 重新读取，`confirmed` 为空时的周一仅供展示。`saveWeekStart()` 只在直接收到有效 PATCH 成功响应时返回 `true`。结果未知时以 `saveState` 的 `checking`、`unknown`、`verified` 区分核对状态，读回只能确认服务器当前值。

## SET-T004 Settings 交互与 History 排布

- **状态** 已验证。前端验证见本节，真实联调证据见 SET-T005。对应 SET-R001–R005 和 SET-D003。
- **依赖** SET-T003 数据层。页面遵循当前已实现的接口字段和会话语义。
- **实际文件** [Settings 页面](../../../frontend/src/views/SettingsView.vue)、[History 页面](../../../frontend/src/views/HistoryView.vue)、[日期工具](../../../frontend/src/utils/date.ts)、[前端单测](../../../frontend/tests/workspace.test.mjs)、本台账和[项目状态](../../context/PROJECT_STATUS.md)。
- **范围与验收** Settings 管理页面草稿及明确保存，失败保留选择，未知结果使用 Store 的查询核对，离页或切号丢弃草稿。退出文案说明已保存任务、快照和偏好仍保留。History 使用服务器确认值同步计算星期表头与月首占位，首次读取失败时明确提示暂按周一显示并允许重试。History 实时与冻结数据仍沿用原调用链。
- **实际结果** `npm test` 29 通过、0 失败、0 跳过，`npm run type-check` 和 `npm run build` 通过，三项退出码均为 0。单测新增周一／周日、四种月首星期、确认值响应式更新、写入失败与周一兜底覆盖。既有会话隔离和续期用例通过。
- **定向浏览器验证** 2026-11-12，以无代理的 Vite 预览服务加载构建产物，Chromium 拦截所有 API 请求。最终四个模拟场景通过，0 失败、0 跳过、退出码 0，覆盖草稿、保存、刷新和重登恢复、账号隔离、拒绝保存、超时核对、375px 兜底重试及实时详情和冻结快照。首轮脚本在弹窗获得焦点前按 Escape，随后点击超时并退出 1。补上焦点等待后，两个详情弹窗均可用 Escape 关闭，四个场景重跑通过。本轮未生成正式 E2E 报告。
- **当时的真实联调边界** SET-T004 验证时 Playwright 夹具固定 v4，本批未启动数据库。后续夹具升级及真实 API 验证见 SET-T005。

## SET-T005 跨页联调与回归验收

- **状态** 已验证，待最终验收。覆盖 SET-R001–R006 和 SET-D002–D004。
- **依赖** SET-T001–T004。
- **实际文件** [隔离库夹具](../../../frontend/tests/e2e/fixtures/database.py)、[Settings 专项](../../../frontend/tests/e2e/functional/settings.spec.ts)、[工作区回归](../../../frontend/tests/e2e/functional/workspace.spec.ts)、[E2E 手册](../../../frontend/docs/E2E_TESTING.md)、本台账和[项目状态](../../context/PROJECT_STATUS.md)。
- **范围与验收** 用真实隔离 API 验证两个账号、刷新、退出重登和切号。模拟提交后响应丢失、写前断线、读取失败和迟到响应，核对服务端值与 UI。验证 History 星期表头、月首占位、日期选择、完成率和冻结快照，回归 Auth、Habits、Plans、Tasks 与 Dashboard。记录命令、计数、报告和 v5 测试库隔离证据，等待人工验收。
- **测试与回退** 跑 `npm run test:e2e -- tests/e2e/functional/settings.spec.ts` 和 `npm run test:e2e`，使用现有单 worker 运行器。验收失败则停在相应批次，保留报告并定位失败范围。真实库写入、迁移和发布另行批准。
- **专项证据** Windows Chromium 通过 Vite 访问真实 FastAPI。[Settings 和 History 专项](../../../frontend/playwright-report/run-A4pSxv/index.html)共 13 通过、0 失败、0 跳过、退出码 0。夹具独占创建 v5、校验标记和路径、逐例重置偏好及旧数据。真实 GET 默认返回 `200` 和 `{"week_start":1,"updated_at":null}`，只读查询无行。两种真实 PATCH 返回 `200`，数据库对应值为 0 和 1。刷新、重登、换号与迟到的真实响应均通过。真实续期返回 `200`，偏好保持。History 的实时、冻结、改期和 375px 回归通过。
- **异常语义** 正式 Preferences 契约以 GET `200` 的默认响应表示没有偏好行。注入 `404` 或 `500` 时结果仍未知，保存保持禁用。真实 GET 核对成功后才能手动重提；如果已提交响应丢失，真实 GET 读回存储值，不重发 PATCH。另有初读故障注入、真实 `422` 和草稿保留证据。
- **全量证据** 2026-11-12，从 `frontend/` 执行 `npm test` 29 通过、0 失败、0 跳过。`npm run type-check`、`npm run build` 通过。`npm.cmd run test:e2e` [全量报告](../../../frontend/playwright-report/run-y7lo2Q/index.html)共 84 通过、0 失败、0 跳过，包含认证、各业务页面、四种视口及视觉候选用例。各命令均退出 0。专项和全量使用不同的 SQLite v5 文件，均通过九张表与测试标记核对。保留已有报告。
- **真实库保护** 仅用文件字节核验 `backend/lifeos.db`，前后版本均为 v3，SHA-256 均为 `74fc5aebd7dfb3b13aae8e11c09ad200aa9d22e39fc6ea1510c424c363ac67bc`。文件 ID、大小和修改时间一致。未向真实库建立 SQLite 连接。Firefox、WebKit、真实设备、生产代理及真实库迁移未验收。

### 2026-11-15 复验

- 保留既有 v5 夹具，运行器清理失败运行的临时目录并保留报告。受控的 100ms 超时验证为 0 通过、1 预期失败、0 跳过、退出 1。临时目录已删除，[超时报告](../../../frontend/playwright-report/run-fB0u7f/index.html)仍可查看。
- 现有隔离后端运行器执行迁移及 Preferences API，19 + 9 项通过，0 失败、0 跳过、退出 0。迁移测试验证 `3→4→5` 的中间版本和失败回滚。默认沙箱的首次尝试通过 7 项后停在应用启动测试，中止时退出 1。
- [Chromium 联合专项](../../../frontend/playwright-report/run-rHFjY6/index.html) 18 通过、0 失败、0 跳过、退出 0。包含 Settings 8 项、History 7 项及两页联动 3 项。经 Vite 访问真实 FastAPI，确认未认证 GET／PATCH 返回 `401` 和 Bearer 挑战，合法 PATCH 返回 `200` 和 UTC 时间，非法值返回 `422`。受控延迟和替换响应验证旧会话与新账号保存锁。375px、768px、1440px 均核对切换后月历表头和占位，选中日期、实时统计和快照 GET 完整响应保持一致。
- 前端 `npm test` 33 通过、0 失败、0 跳过，类型检查和构建均通过。[完整 Chromium 回归](../../../frontend/playwright-report/run-0BwhI8/index.html) 92 通过、0 失败、0 跳过，覆盖现有认证、跨标签页、业务、响应式和视觉候选用例。上述四个命令均退出 0。
- 联合专项与全量分别使用独占 SQLite 文件，核验版本 v5 和测试标记 `0x4C4F4532`。夹具在导入应用前指定隔离库并核对引擎路径。开发库仅比较文件元数据，大小和创建、修改、访问时间一致。测试进程没有打开开发库内容、连接或迁移它。范围内未发现契约偏差，等待人工验收。

## 历史验证与停止点

2026-11-12 从 `backend/` 使用 `./.venv/Scripts/python.exe -B tests/run_isolated.py`。带 `test_migrations` 参数时通过 19 项，带 `test_preferences_api` 参数时通过 9 项，全量通过 124 项。三次均失败 0 项、跳过 0 项、退出码 0。并发测试以受控顺序提交两笔 PATCH，GET 返回最后提交值。注入首次保存和更新的提交失败后，GET 分别返回原默认值和原已保存值。

后端首批验证时仅用文件字节核验真实库，数据库头版本前后为 3，SHA-256 一致。新版后端要求 v5。当前停止点为 SET-T005 自动化验收通过，等待最终验收。真实库升级仍待授权。
