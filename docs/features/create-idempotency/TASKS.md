# REL-004 任务台账

接续点：**T001～T005 已通过自动化验收。** 正式启用仍需单独批准真实库迁移并验证支持 v6 的后端。[需求](REQUIREMENTS.md) · [技术与迁移方案](DESIGN.md) · [问题证据](../../audits/FRONTEND_RELIABILITY.md)

| 审批 | 状态 | 证据与范围 |
| --- | --- | --- |
| 本轮设计审查 | 已授权 | 用户消息《LifeOS REL-004：创建操作幂等机制设计与审查》，仅核对源码、补充需求、设计、台账和上下文。 |
| 确认一：需求与技术取舍 | 已确认 | 2026-11-15 用户消息《批准实施 REL-004：创建操作幂等机制》：24 小时从服务端首次成功登记开始，过期永久保留标记；同键重放或冲突、无键兼容、浏览器只保留恢复信息。 |
| 确认二：后端实施批次 | T001／T002 已授权 | 同一消息授权模型、v6 迁移代码、三个后端创建接口、清理、隔离验收和文档。 |
| 确认三：前端接续批次 | T003 已授权 | 2026-11-16 用户消息「继续」，接续上一批明确停在的前端接入；真实库迁移不在范围内。 |
| 确认四：隔离联调和最终回归 | T004／T005 已授权 | 2026-11-16 用户消息《LifeOS REL-004：前后端隔离联调与最终自动化回归》；T004 通过后才执行 T005。批准必要的范围内修复，不含人工验收和真实库迁移。 |
| 真实开发库升级 | 未授权 | 只有隔离迁移和回退演练通过，且拿到独立授权后才执行。 |

| 任务 | 状态与依赖 | 预计修改文件 | 验收条件 |
| --- | --- | --- | --- |
| **REL-004-T001**：迁移与数据模型 | 已验证；R003、R004，D002／D003／D005 | `backend/app/db/migrations.py`、`backend/app/models/__init__.py`、新建 `backend/app/models/create_idempotency.py`、`backend/tests/test_migrations.py` | 独立 v5 → v6、旧九表逐项不变、新表为空、主键和级联、过期索引、空库及重复执行、注入失败回滚。新版拒绝 v5。 |
| **REL-004-T002**：三条创建接口及清理 | 已验证；依赖 T001；R001–R005，D001–D003 | `backend/app/routers/{habits,plans,tasks}.py`、新建 `backend/app/services/create_idempotency.py`、`backend/scripts/prune_idempotency.py`、`backend/tests/test_create_idempotency_api.py`；[正式契约](../../BACKEND_API_CONTRACT.md#创建幂等rel-004) | 旧调用及原有响应兼容，已覆盖并发、丢失响应、过期标记和事务回滚；未重构认证、日期和业务规则。 |
| **REL-004-T003**：前端保留创建意图及联调 | 已通过隔离验收；依赖 T002；R001–R005，D004／D005 | `frontend/src/utils/apiClient.ts`、`frontend/src/stores/{habits,plans,tasks,sessionWriteLock,createIntent}.ts`、`frontend/src/views/{Habits,Plans,Tasks}View.vue`、`frontend/src/components/common/WriteRecoveryNotice.vue`；`frontend/tests/workspace.test.mjs`、`frontend/tests/e2e/functional/{create-idempotency,write-recovery,settings}.spec.ts`、`frontend/tests/e2e/fixtures/database.py` | 浏览器复现 GET 查空与迟到时序，POST 重试仅落一行；覆盖刷新、会话续期、回放后不恢复已删除项。Node 补充账号隔离、冲突、过期及缺少协议头。 |
| **REL-004-T004**：真实 HTTP 隔离联调 | 已验证；依赖 T003；R001–R005，D001–D005 | [Chromium 专项](../../../frontend/tests/e2e/functional/create-idempotency.spec.ts)、[隔离夹具](../../../frontend/tests/e2e/fixtures/database.py) | 真实 FastAPI、Vite、SQLite v6、Chromium；验证三条创建请求、故障时序、并发、账号及旧客户端。 |
| **REL-004-T005**：最终自动化回归 | 已验证；依赖 T004；R001–R005 | 验收证据与项目上下文 | 后端定向和全量、前端 Node、类型检查、构建及 Chromium 完整回归均通过。 |

未修改代理、Auth 业务或依赖。测试夹具升到 v6，Settings 的版本断言随该夹具同步。

## 测试与验收

| 场景 | 断言 |
| --- | --- |
| 同键同内容，各接口分别测试 | 首发、重放都是 201，ID 与 DTO 等值；仅一条业务行和幂等行。包括首尾空白、可空字段、任务默认值和首发时间不变。删除／修改后仍回放原 DTO；客户端以 GET 获取当前状态。 |
| 同键异内容 | 409、字符串 detail；原行及键记录不变。日期、用时和任务状态各测实际差异。 |
| 并发同键 | 用两个独立连接和同步屏障稳定交错。一笔真实创建，另一笔回放；不同内容则一个 201、一个 409。单测不能依赖 SQLite 共享内存或任意 sleep。另覆盖等待超时 503、同键重试结果和回滚后接手。 |
| 提交成功后响应丢失；先 GET 查空再重试 | 在隔离浏览器延迟原请求至首次 GET 后，或在真实提交后拦截响应。断言同键第二次得到原 ID，原先和重试请求无论何者先提交都仅落一条；不从相似记录推断成功。 |
| 事务中途及提交故障 | 在业务 flush 后、幂等插入后和提交前注入失败；两个表均无残留。用同一键重试才生成一行。 |
| 用户及接口隔离 | 两个真实测试账号使用同一键可各自创建，只能回放自身内容，同键在三个操作中互不影响；未认证 401；退出或切号的迟到结果不污染当前 Store。 |
| 过期、清理和边界时间 | 可控服务器时钟：到期前重复、精确到期、清理后与时钟回拨后拒绝旧键；清理仅清过期载荷，不改业务行或有效键。服务在取得写锁后判断期限。 |
| 兼容回归 | 无头重复仍合法；不同键同内容可各建一条；多头、无效格式、非法请求体不会写入；响应别名、null、旧认证错误和其他写操作不变。 |
| 迁移和恢复 | v5 基线九表逐行及索引核对，v5 → v6、失败回滚、空库、重复迁移、外键级联、备份还原到另一路径；从未升级的 v5 启动新版应拒绝。 |

## 2026-11-15 T001／T002 历史实测

从 `backend/` 执行：

- `./.venv/Scripts/python.exe -B tests/run_isolated.py test_migrations test_create_idempotency_api test_habit_api test_plan_api test_task_api`：55 通过（迁移 22、幂等 11、旧 API 22）、0 失败、0 跳过，退出 0。
- `./.venv/Scripts/python.exe -B tests/run_isolated.py`：138 通过、0 失败、0 跳过，退出 0。

幂等专项从独立 v5 文件迁移到 v6 后验证。迁移测试逐项比较原九张表的模式、索引和记录，并打开 CLI 的 v5 备份验证；注入失效索引后原文件字节、v5 版本与表集合保持不变。响应丢失由 ASGI 发送边界注入，验证服务端已提交后能同键回放。并发通过两个独立连接和同步事件控制。没有连接、修改或迁移真实库；未执行前端或浏览器测试。104/104 是第一轮前端可靠性的历史结果。

## 2026-11-16 T003 历史实测

从 `frontend/` 执行 `npm test`，46 通过、0 失败、0 跳过；`npm run type-check` 与 `npm run build` 均通过，退出 0。Node 覆盖切号、晚到响应、409、410、缺少协议头和相同内容重用原键。

`npm run test:e2e -- functional/create-idempotency.spec.ts functional/write-recovery.spec.ts`：[Chromium 专项](../../../frontend/playwright-report/run-zSjLRl/index.html) 7 通过、0 失败、0 跳过，退出 0。使用 Vite 代理、FastAPI 和单独的 SQLite v6。真实开发库没有连接、读写或迁移。

`npm run test:e2e`：[Chromium 完整回归](../../../frontend/playwright-report/run-jDa6Li/index.html) 107 通过、0 失败、0 跳过，退出 0。使用另一份隔离 SQLite v6。同账号跨标签页刷新、Dashboard／History 聚合、认证和各尺寸布局均通过；未更新视觉基准。

正式启用要求先部署支持幂等的后端。在真实库未升级前不能把本轮隔离验收当正式上线。新对话按[项目状态](../../context/PROJECT_STATUS.md)和[规格索引](../../context/CONTEXT_INDEX.md#功能规格入口)接手。

## 2026-11-16 T004／T005 本轮验证

- 开工基线：`feature/auth`，HEAD `e9c37648704b1e085af1486eb36bf8e4793c26fe`，暂存区为空，工作区已有未暂存和未跟踪内容。
- 隔离方式：Chromium 单 worker，经 Vite 4179 代理到 FastAPI 8079（均为回环端口）。每次运行独占创建 `frontend/.e2e/run-*/lifeos-e2e.sqlite`，显式覆盖 `DATABASE_URL`，核对引擎路径、`user_version=6`、`application_id=0x4C4F4532` 后使用固定工作日与两个测试账号预置数据。真实开发库未连接、读取、写入或迁移。
- 首次 T004 命令在沙箱内无法连接回环端口（`EACCES`），未进入测试用例。放行回环后，[首轮报告](../../../frontend/playwright-report/run-BGjo0I/index.html)为 14 通过、1 失败、0 跳过；新增 404 用例误匹配两条提示，其异常退出又提前释放了延迟请求。已缩小定位范围，并让延迟转发只在收到重试的 201 后执行；保留并加强同键、响应相等和只创建一次的断言。
- T004：在 `frontend/` 运行 `npm run test:e2e -- functional/create-idempotency.spec.ts functional/write-recovery.spec.ts`，[通过报告](../../../frontend/playwright-report/run-q5TYvE/index.html)为 15 通过、0 失败、0 跳过，退出 0。用例覆盖三接口带键正常创建、原响应回放、并发、409、410、双账号／接口隔离和无键兼容；真实 SQLite 幂等插入故障引发 500，业务行回滚且原键能重新创建。浏览器覆盖丢失响应、超时后刷新、首轮 GET 404（代理注入）且随后真实列表 GET 未找到新项、原请求迟到、真实 Bearer 401 及续期、旧账号迟到 201、退出重登复用原键。恢复标识不含完整标题、请求体或凭证，内容不符不会发出 POST。

T005 测试命令与实测结果：

| 位置 | 命令 | 通过／失败／跳过 |
| --- | --- | --- |
| `backend/` | `./.venv/Scripts/python.exe -B -u tests/run_isolated.py test_migrations test_create_idempotency_api test_auth test_auth_sessions test_habit_api test_plan_api test_task_api test_history_snapshot_api test_preferences_api` | 111／0／0，退出 0；迁移 22、幂等 11、Auth 37（基础 15、会话 22）、Habits 8、Plans 6、Tasks 8、History 10、Settings 9 |
| `backend/` | `./.venv/Scripts/python.exe -B -u tests/run_isolated.py` | 138／0／0，退出 0 |
| `frontend/` | `npm test` | 46／0／0，退出 0 |
| `frontend/` | `npm run type-check`；`npm run build` | 两项均退出 0 |
| `frontend/` | `npm run test:e2e -- functional/create-idempotency.spec.ts functional/write-recovery.spec.ts` | 15／0／0，退出 0；[Chromium 定向复验](../../../frontend/playwright-report/run-FlYsmY/index.html) |
| `frontend/` | `npm run test:e2e` | 115／0／0，退出 0；[Chromium 完整回归](../../../frontend/playwright-report/run-UQk0yz/index.html) |

后端运行器在导入应用前覆盖 `DATABASE_URL` 并限制 SQLite 为临时目录或内存库，拒绝外部路径、链接与 `ATTACH`。沙箱中两次定向尝试未完成，在 `TestClient` 启动等待处中止；允许本机运行后，定向及全量均完成。后端用受控时钟验证到期前最后一微秒和准确到期点；浏览器用带标记的隔离库单条到期记录验证实际 410 与前端处理。

- 成功运行的三个浏览器测试库分别为 `frontend/.e2e/run-q5TYvE/lifeos-e2e.sqlite`、`frontend/.e2e/run-FlYsmY/lifeos-e2e.sqlite`、`frontend/.e2e/run-UQk0yz/lifeos-e2e.sqlite`，均为 SQLite v6，隔离标记 `0x4C4F4532`。全量覆盖登录、续期、退出、打卡、计划完成、任务增改删、Dashboard 和 History 实时统计、History 冻结快照、偏好、多标签页缓存同步及写失败恢复；含 7 个截图候选用例，未设置或更新视觉基准。
- 实际修改：[隔离数据库夹具](../../../frontend/tests/e2e/fixtures/database.py)、[Chromium 专项](../../../frontend/tests/e2e/functional/create-idempotency.spec.ts)、本页、[需求](REQUIREMENTS.md)、[设计](DESIGN.md)、[项目状态](../../context/PROJECT_STATUS.md)、[路线图](../../context/DEVELOPMENT_ROADMAP.md)。核对了认证、Habits／Plans、Tasks、History／Settings 和写入恢复规格；其行为契约无需调整。本轮未改产品代码、数据库模型或正式 API 契约。
- 暂无需要后端或前端单独修复的验收问题。人工验收、真实库 v5 → v6 迁移、正式部署及同源代理验证未执行，需另行安排。发布时须先验证新后端和代理能够保留幂等协议头，才能启用前端的带键重试流量。

## B-FIX-02 创建幂等与恢复重放安全

2026-11-20 用户授权修复 P1-03。状态为已验证，待人工审核。隔离复现时，同一键创建了两个 Task，成功恢复后的重复请求返回 409。修复后在发送 201 响应时注入断线，原账号通过原键找回原结果。对第二次删除重放第一次恢复只确认旧收据；首次迟到且版本过时的命令返回 409。

新增永久回归 7 项，覆盖所有 v2 创建路径、账号与父资源隔离、同键冲突、并发、过期、写入故障、恢复与回收竞争，以及 v14 非空收据升级 v15 和中断回滚。v14 专项迁移测试固定至原目标；既有恢复测试提供用户观察的删除版本和操作 ID，保留业务断言。专项和受影响模块 25/25，后端隔离全量 288/288，包含原 281 项。[永久回归](../../../backend/tests/test_v2_replay.py) · [API 和迁移契约](../../BACKEND_API_CONTRACT.md#b-fix-02-创建与回收站恢复重放)

本批文件清单（各行文件名相对于左列目录）：

| 目录 | 文件 |
| --- | --- |
| backend/app/db | migrations.py、task_actions.py |
| backend/app/models | create_idempotency.py |
| backend/app/routers | core_api.py、task_v2.py、history_records.py、recurrence.py、history.py、recycle_bin.py |
| backend/app/schemas | history_v14.py |
| backend/app/services | create_idempotency.py、core_api.py、task_v2.py、history_relationships.py、progress_history.py、recurring_tasks.py、history_snapshots.py、habit_rules.py、recycle_bin.py |
| backend/tests | test_v2_replay.py（新增）、test_history_recycle_v14.py、test_v2_integration.py、test_recurrence_v13.py、test_habit_linkage_v12.py |
| docs | BACKEND_API_CONTRACT.md、context/PROJECT_STATUS.md、features/create-idempotency 下的 REQUIREMENTS.md、DESIGN.md、TASKS.md |

B-FIX-02 交付时，前端恢复仍发送空体。配套改动见下节。真实库升级需单独授权。

## B-FIX-02-C 回收站恢复协议兼容

用户授权仅接通回收站恢复。F3 core 从当前删除详情取得 revision，在提交前将原操作 ID、实体身份和 revision 保存到当前账号的会话存储。请求结果未知时查询原收据。刷新后仍使用同一组参数，只有原收据明确不存在时提供手动重放。收到版本冲突后重新读取回收站，需由用户重新确认。F3 read 仅提供读取，legacy 不开放回收站。core 恢复需要 v15 后端与可用的会话存储。

前端改动位于 recycleBin 类型、recycleBinApi、versionedWorkspace、operationRecovery、RecycleBinView 与 DeleteImpactDialog。沿用原详情弹窗、状态提示和确认区。Playwright 保留原入口名称，将隔离 fixture 升至 v15，测试覆盖丢响应、刷新、晚到的旧版本、账号隔离以及恢复与回收竞争。真实库不参与升级。

验证使用独立 SQLite v15，完整性和外键检查通过。Node 在 core 和 legacy 下分别通过 62/62，类型检查和构建通过。Chromium 回收站 core 6/6、read 1/1，legacy 兼容回归 7/7，core 联合工作流 5/5。后端 v2 重放、历史回收和集成回归 25/25。真实开发库前后 SHA-256 一致。
