# REL-004 后整体健壮性审查

日期：2026-11-16（Asia/Shanghai）。基线：`feature/auth`、HEAD `e9c37648704b1e085af1486eb36bf8e4793c26fe`，含既有工作区改动，暂存区为空。

**结论：未发现 P0；确认两项 P1。** 一项由前端探针复现，另一项由后端及本地依赖源码确认。两项均涉及共享边界，但未发现需要整体重构的独立架构问题。按本轮结束条件，暂不建议直接进入新业务开发；先单独授权修复并定向复验。REL-004 原有幂等联调及回归结果保留，本轮没有重跑。

## P1 发现

### SYS-001｜一个无法恢复的创建草稿会锁住同模块的其他写入

**证据类型：前端 Store 定向探针复现。** [共享写入锁](../../frontend/src/stores/sessionWriteLock.ts#L41)要求重试内容与原指纹一致；[写入入口](../../frontend/src/stores/sessionWriteLock.ts#L94)在任何恢复状态下拒绝普通写操作；[确认入口](../../frontend/src/stores/sessionWriteLock.ts#L150)只允许清理已经收到 `410` 的创建意图。刷新后，[恢复存储](../../frontend/src/stores/createIntent.ts#L16)没有原请求内容，[恢复提示](../../frontend/src/components/common/WriteRecoveryNotice.vue#L19)只有重读列表或已过期后的明确确认。后端只对已登记键判过期；[从未登记的键没有到期记录](../../backend/app/services/create_idempotency.py#L61)。因此，原请求未到达服务端时，等待 24 小时本身也不会产生可用于解锁的 `410`。

**复现与范围：** 用请求替身使创建请求在转发前中断，列表 GET 仍正常。重建 Pinia、保留原标签页的会话存储并重新登录，模拟刷新后恢复。改用缺少原备注或时间的内容，提交在客户端被拒；重读列表并调用确认入口仍不能放行已有习惯的打卡、计划的完成或任务的删除，未发送后续写请求。三个模块分别复现，Dashboard 的[任务快捷操作](../../frontend/src/components/dashboard/TaskSummary.vue#L19)也依赖同一锁。影响限于带该待恢复记录的账号、标签页和模块；没有发现已有数据被删除，也未观察到重复创建。

**建议：** 将待确认的创建意图与无关的已有条目写操作分开。为无法恢复原内容的创建提供可审查的处理边界，保留原键，禁止因一次空 GET 或超时自动换键。定向验收应覆盖真实同键重放、刷新后原字段不可恢复、读取失败后成功核对，以及相关条目的写入仍可继续。此处只提出建议，不批准改变恢复协议或实施。

#### SYS-001 修复记录（2026-11-16）

按用户后续单独授权实施。创建和已有记录的未确认状态分别管理；活动写请求和核对继续串行。刷新后在「恢复…创建」中重新输入原字段，重读只发 GET，查空或 404 不会分配新键。无法重输时保留待确认状态，仍能操作已有记录。实现、验证与剩余边界见 [SYS-001 任务台账](../features/write-recovery/TASKS.md#sys-001-待恢复创建与已有记录写操作解耦)。SYS-002 保持下方已修复结论，未重复处理。

**已修复，自动化验证通过，待统一验收。** Node 48/48、类型检查、构建、隔离 SQLite v6 [Chromium 定向 18/18](../../frontend/playwright-report/run-vX05q8/index.html)与[完整回归 118/118](../../frontend/playwright-report/run-2XMi3K/index.html)均退出 0，无失败或跳过。三个模块均验证了待确认时可写已有记录、刷新后需主动恢复、同键重试和迟到请求只回放。

### SYS-002｜未处理的数据库异常可能把敏感 SQL 参数写入服务日志

**证据类型：源码确认；未进行有数据库的故障复现，也未检查实际运行日志。** [全局 SQLite 引擎](../../backend/app/db/database.py#L14)未关闭异常中的绑定参数显示。本地 SQLAlchemy 的 `Engine` 默认 `hide_parameters=False`，`StatementError._sql_message()` 按该设置格式化参数；Starlette 在发送默认 500 后重新抛出异常，Uvicorn 默认记录异常栈。[注册服务](../../backend/app/services/auth.py#L27)把账号、昵称和密码哈希交给 INSERT，只捕获 `IntegrityError`；[注册路由](../../backend/app/routers/auth.py#L49)只映射业务错误。若 INSERT 遇到未捕获的存储错误，绑定值会进入上述默认日志路径。部分业务写路由也共享这条路径，参数可包含业务文本。普通 500 响应不暴露堆栈；未发现公开泄露、明文密码泄露或已有生产日志泄露的证据。

**影响与建议：** 原本仅在数据库内保存的密码哈希可能进入日志系统，扩大接触范围和保留周期，违反[契约的日志脱敏要求](../BACKEND_API_CONTRACT.md#认证和用户隔离)。在共享数据层隐藏绑定参数；对预期存储故障保留事务回滚和受控错误，日志仅留操作、类别、追踪标识等安全信息。后续用无敏感标记的受控异常做日志脱敏回归，检查客户端响应和服务日志。对这一项未执行故障注入。

#### SYS-002 修复记录（2026-11-16）

**已修复，隔离复验通过。** 本轮仅授权 SYS-002；SYS-001 未修改。

本轮复核确认，SQLAlchemy 的参数隐藏不会处理驱动错误原文，也不会抑制 DEBUG 结果行；连接池的调试消息、失效原因和重置异常还可绕开 HTTP 异常层。迁移 CLI 原先会直接格式化 SQLite／SQLAlchemy 异常。History、Settings、带键创建和退出已经按分支安全记录错误或返回 503；没有发现应用主动调用 `logger.exception()` 记录数据库错误的路径。原先的泄露风险来自库或服务的异常格式化；没有检查历史日志，也没有历史泄露证据。

- [共享引擎](../../backend/app/db/database.py)启用 `hide_parameters=True`，默认关闭 SQL 和连接池 echo。引擎日志保留不含绑定值的 INFO SQL 模板，过滤 DEBUG 结果行；连接池抑制详细诊断，对故障只留类型，不输出异常链。
- [FastAPI 入口](../../backend/app/main.py)在 HTTP 边界处理未映射的 SQLAlchemy 和 SQLite 异常，仅记录路由操作、异常类型和服务端事件 ID。响应前保留原有通用纯文本 500；响应已开始时不重新发送响应头，只向服务器传播不含原始异常链的错误。启动检查同样阻止原始存储异常向上传播。已映射的 409、422、503 及原有事务逻辑不变。
- [迁移 CLI](../../backend/scripts/migrate.py)对底层错误只记录类型；已有的受控版本和结构诊断保持原样。没有修改迁移版本、鉴权、业务流程或 API 契约。
- [专项](../../backend/tests/test_database_log_security.py)覆盖真实 SQL 绑定和 DEBUG 结果行、连接池重置、注册中的 Argon2 哈希与异常链、三类业务提交失败及回滚、启动与响应开始后的异常、迁移 CLI。注入数据全为测试生成值。

从 `backend/` 执行下列命令：命令前缀为 `./.venv/Scripts/python.exe -B -u tests/run_isolated.py`。

| 参数 | 通过／失败／跳过 | 退出码 |
| --- | --- | --- |
| `test_database_log_security` | 7／0／0 | 0 |
| `test_migrations` | 22／0／0 | 0 |
| `test_auth test_auth_sessions` | 37／0／0 | 0 |
| `test_create_idempotency_api` | 11／0／0 | 0 |
| `test_habit_api test_plan_api test_task_api test_history_snapshot_api test_preferences_api` | 41／0／0 | 0 |
| 无参数（后端全量） | 145／0／0 | 0 |

[隔离运行器](../../backend/tests/run_isolated.py)在装载用例前校验实际打开的临时文件路径、`user_version=6` 和标记 `0x4C4F4532`。SYS-002 用例各用独立且同样通过校验的文件；已有迁移测试仍使用各自的隔离旧版本基线，既有内存单测仍在内存运行。连接保护覆盖整套测试，拒绝临时目录外的文件和 SQLite ATTACH。真实开发库未连接、修改或迁移。本轮未检查部署侧日志配置、外部日志采集或历史日志；正常 INFO SQL 模板仍可见，查询值须继续用绑定参数。

## 审查范围和架构判断

| 范围 | 本轮结论及代码依据 |
| --- | --- |
| 认证、撤销、账号归属 | 后端[鉴权依赖](../../backend/app/dependencies.py#L30)校验 JWT、会话归属和有效性；[会话服务](../../backend/app/services/auth_sessions.py)在 SQLite 写锁内轮换或撤销。[Auth Store](../../frontend/src/stores/auth.ts#L104)限制旧会话重试，[请求层](../../frontend/src/utils/apiClient.ts#L47)只响应明确的 Bearer 挑战。未发现新越权路径。无会话 ID 的短时 Bearer 和撤销前已鉴权的在途操作是现有 ADR 边界，未认定为新缺陷。 |
| 业务写入、快照、偏好、迁移 | Habits、Plans、Tasks 根据已鉴权账号过滤；快照和偏好分别在[快照事务](../../backend/app/services/history_snapshots.py#L115)及[偏好事务](../../backend/app/services/preferences.py#L20)内写入。REL-004 用复合键隔离账号和操作，在[同一事务](../../backend/app/services/create_idempotency.py#L54)提交资源及回放记录。[迁移器](../../backend/app/db/migrations.py#L286)在同一事务验证版本、结构和外键；应用启动只检查。未发现新数据完整性问题。 |
| 多标签页、迟到响应、跨页数据 | [缓存同步](../../frontend/src/stores/businessCacheSync.ts)只广播失效，接收方按自己的会话重读；各 Store 按会话或缓存代次丢弃旧结果。[共同统计入口](../../frontend/src/composables/useDailyRecord.ts)区分可用和读取失败；冻结快照、偏好和业务响应在[请求层](../../frontend/src/utils/apiClient.ts)校验。未发现新的跨账号状态污染或统计错误达到 P1；创建恢复的共享锁问题见 SYS-001。 |
| 后续扩展 | 共用请求层、会话归属、Store 与事务入口可继续复用。实质性全局问题为 SYS-001 的写入锁边界和 SYS-002 的异常日志边界；已计入 P1，无需另立架构重构事项。 |

历史 [REL-005～REL-009 台账](FRONTEND_RELIABILITY.md)及[桌面 UX 审计](FRONTEND_UX_AUDIT.md)未覆盖或改写；本轮未发现 P2／P3 升级为 P1 的新证据。没有重跑低优先级探针，也没有检查真实部署的日志、代理或凭证。真实库 v5 → v6 迁移及人工验收仍是独立事项。

## 原审查验证与改动（历史）

- 在 `frontend/` 通过标准输入执行 `node --input-type=module`：以 Vite SSR 加载实际 Auth Store、请求层和三个业务 Store；用内存会话存储及替换的 `fetch` 验证 SYS-001。**1 个探针通过，含三个模块，退出 0**；通过表示复现预期问题。没有写入测试文件。
- SYS-002 阅读应用及本地依赖源码确认；未启动 FastAPI、Vite 监听服务或 Chromium，未运行已有单元、集成、E2E 或构建套件。未连接任何 SQLite 库，未迁移。
- 改动仅有本页、[项目状态](../context/PROJECT_STATUS.md)、[路线图](../context/DEVELOPMENT_ROADMAP.md)和[索引](../context/CONTEXT_INDEX.md)。没有改产品代码、正式契约或历史审计结论。分支、HEAD 和暂存区保持原状。
