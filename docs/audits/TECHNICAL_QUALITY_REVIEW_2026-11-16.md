# LifeOS 全面技术质量审查 · 2026-11-16

## 结论与隔离

基于本轮源码审查、真实 HTTP、SQLite、Chromium 和全量回归，未发现新的 P0、P1 或实质性全局架构缺陷。补充探针复现 2 项 P2，另确认 1 项 P3 启动校验覆盖缺口。主要流程通过隔离自动化验证，可以规划下一阶段业务；这份结论不代替人工验收或生产发布验证。

- Git 基线：`feature/auth`，HEAD `e9c37648704b1e085af1486eb36bf8e4793c26fe`；暂存区为空，51 个未暂存的已跟踪路径、111 个未跟踪路径。以当前工作区源码为被测对象，保留所有原有变动。
- 当前迁移器最高版本为 v6。后端全量和补充探针使用项目隔离运行器创建的独立临时库；真实 HTTP 和浏览器探针在启动前核对主库路径、版本及标记，HTTP 探针在每组前复核。正式 Chromium 回归使用独立 `run-db9R4P/lifeos-e2e.sqlite`，启动门禁核对 v6、`application_id=0x4C4F4532` 及两套测试账号，结束后对同一库再次只读验证 `integrity_check=ok`、`foreign_key_check` 为 0 行。
- 白盒只读源码；未打开、连接、复制、写入或迁移真实开发库或持久化人工验收库；未使用真实账号或数据。故障注入和并发只针对本机回环上的隔离实例。未修改业务代码、正式契约、迁移器、视觉基准或原有测试，也未暂存或提交。

## 白盒审查

| 范围 | 实际核对与结论 |
| --- | --- |
| 请求和认证 | [请求层](../../frontend/src/utils/apiClient.ts#L47)处理超时、401 与续期，[会话协调](../../frontend/src/utils/authCoordinator.ts)协调同源标签页；账号切换时 Store 清理旧状态，写入响应应用前核对会话。后端 [鉴权依赖](../../backend/app/dependencies.py#L30)验证 JWT、用户和会话归属，[认证会话服务](../../backend/app/services/auth_sessions.py#L95)对 Cookie 轮换和撤销作数据库检查。旧无会话 Bearer 属于兼容路径，不能将 Cookie 撤销的测试结论推广到该路径。 |
| 业务、校验与恢复 | Habits、Plans、Tasks 查询及写入按所属用户过滤，Schema 校验类型、日期、长度和枚举；请求层校验 DTO 及写响应与提交意图是否匹配。Stores 遇到未知写结果先读回核对。列表校验边界保留历史 REL-006；并发打卡和删除的状态码缺口见 QA-002。 |
| Dashboard、History、Settings | [实时聚合](../../frontend/src/composables/useDailyRecord.ts)从业务 Stores 读取；[快照 Store](../../frontend/src/stores/historySnapshots.ts)独立保存数据，读取会验证日期、条目和统计。后端[快照写入](../../backend/app/services/history_snapshots.py#L115)以 `BEGIN IMMEDIATE` 采集同一写事务内的数据并保存，读取不重新聚合。账号偏好通过[账号主键和写事务](../../backend/app/services/preferences.py#L19)隔离；同账号跨标签页偏好刷新缺口见 QA-001。 |
| 创建幂等 | [前端恢复意图](../../frontend/src/stores/createIntent.ts#L6)按账号和操作存键及 SHA-256 指纹，可附带工作日期、阻塞状态；不存完整请求。对照[原子创建和清理](../../backend/app/services/create_idempotency.py#L39)，业务与回放记录同事务，过期清除负载但保留键；冲突与过期有专门处理。 |
| 数据库和错误处理 | [SQLite 引擎](../../backend/app/db/database.py#L15)启用外键、隐藏绑定参数并限制原始错误日志；[中间件](../../backend/app/main.py#L23)返回安全的通用错误。迁移以单个显式写事务提交版本、结构和数据检查；启动只读验结构，覆盖缺口见 QA-003。未发现需要先行重构的全局依赖。 |

## 黑盒：真实 HTTP

项目后端全量之外，补充探针通过回环 Uvicorn 调用全部 **23 条业务路由**，另查 `/` 和 `/api/health`。各组核对状态码、相关响应字段或内容及实际数据库／后续 GET 结果。

| 模块 | 本轮实际结果 |
| --- | --- |
| Auth | 注册 201、重复 409；登录 200、错误密码和无效凭证 401；`/me` 返回本人公开字段。两个请求同时使用同一 Refresh Cookie 得到 200 和 409，成功的响应换发 Cookie；退出 204 后新旧 Access Token 及随后使用该已撤销 Cookie 均为 401。Access Token 到期和更多轮换、撤销分支在后端全量与 Chromium 登录回归验证。 |
| Habits | 创建 201；读取、编辑、打卡和取消均与检查的业务记录一致；并发重复打卡只落一行；删除 204，打卡随之删除；日期、缺字段和错误类型被拒绝，另一账号不见记录。另复现删除与打卡的特定交错见 QA-002。 |
| Plans | 创建、按日查询、完成和重复完成正常；错误日期被拒绝，其他账号不可读写，删除后目标消失。 |
| Tasks | 创建、查询、编辑、删除及非法输入分支通过；两个同时修改不同字段的 PATCH 均保留结果；并发 PATCH/DELETE 后记录不存在。同键并发创建四次，只落一行，三个回放与原始 201 DTO 相同。 |
| History | 首次读取不存在返回 404，保存 201，重复保存 409，畸形输入与日期 422；修改习惯、计划、任务后再次读取，冻结内容不变；另一账号不能读取。 |
| Settings | 无记录时 GET 200 默认周一，且不建行；可双向保存周日／周一，非法数值和类型 422；两次并发保存后 GET 等于较后返回时间戳对应的值，另一账号仍为默认且无偏好记录。 |

## 数据库专项

- 核对 v6 全部 10 张业务表的主键和外键：`users`、`habits`、`plans`、`tasks`、`auth_sessions`、`history_snapshots` 以单 ID 为主键；`auth_refresh_uses` 以摘要为主键，`user_preferences` 以账号为主键；`habit_checkins` 用习惯和日期，`create_idempotency` 用账号、操作和键。用户名、当前刷新摘要、快照账号／日期具备唯一约束。任务枚举、偏好周起始、幂等操作名与载荷配对的 CHECK 纳入源码或约束测试。
- 按设计，账号仍引用 Habits、Plans、Tasks 时，其外键为 `NO ACTION`；习惯删除级联打卡，会话删除级联刷新历史，可删除账号的其他依赖按各表 CASCADE。独立迁移测试覆盖相应约束及快照、偏好、幂等行和墓碑的级联；没有调用用户删除 API，项目也未提供此接口。
- 同键跨账号、跨接口相互独立；同账号同接口同键改内容返回 409，原行未修改。核对首次登记起约 24 小时窗口，在隔离库推进过期值后走真实 HTTP：清理前后均 410，保留键而载荷清空；排队和写事务提交失败均未留下半条数据。完整回归包含原响应时间戳、旧客户端无键行为及回放已删除业务对象后不复活等分支。
- [迁移套件](../../backend/tests/test_migrations.py)本轮通过 22 项（含 v5→v6、备份保持、拒启、反复迁移、DDL 和数据回滚），已计入后端全量。独立探针从有数据的标记 v3 出发，v6 步骤执行 DDL 和测试数据写入后注入失败，确认 v3 版本、表与原行全部恢复；随后实际执行 v3→v4→v5→v6 并重复执行 v6，原数据保留。迁移中的中间版本是测试构造，未启动应用使用旧库。HTTP 后库和完整 E2E 库分别通过完整性和外键检查。

## 集成、安全与异常

- Chromium Full E2E 使用真实 Chromium、Vite 代理、FastAPI 和独立 SQLite；六个主要页面、三种桌面视口（1280×800、1440×900、1920×1080）以及仓库已有的少量响应式冒烟随全量运行，没有新增移动测试矩阵。7 个视觉用例仅生成候选。
- 回归覆盖登录和读取本人数据、习惯写入、计划完成及跨页统计、任务增删改、History 实时／冻结、Settings 保存及同标签页月历联动、跨账号隔离、业务数据双标签同步。补充真实浏览器探针校验了新建习惯后打卡的 API 行与刷新后 UI，并独立复现 QA-001。
- 真实并发检查覆盖 Refresh Cookie 轮换、重复打卡、同键创建、任务修改／删除与偏好保存。E2E 覆盖并发业务请求共用一次续期、切换账号后忽略迟到响应、断网、超时、500 以及服务端提交后丢响应的恢复；部分错误用浏览器拦截或在服务端注入，不是对生产故障的观测。独立后端测试注入写锁并验证 503 可重试、未预占幂等键。
- [日志安全套件](../../backend/tests/test_database_log_security.py)本轮通过 7 项（计入后端全量），覆盖 SQL 绑定、密码哈希、回滚、连接池及迁移错误脱敏。QA-002 的真实 500 未返回 SQL 或外键异常。小规模并发中未观察到持久锁、重复落库、跨账号污染或已提交数据丢失。

## 本轮命令与结果

| 执行目录与命令 | 通过／失败／跳过 | 证据／说明 |
| --- | ---: | --- |
| backend：`$env:PYTHONUTF8='1'; & .\.venv\Scripts\python.exe -B -u tests/run_isolated.py` | 145／0／0 | 退出 0，30.681 秒；含 22 个迁移、11 个幂等、7 个数据库安全测试。 |
| frontend：`npm test` | 48／0／0 | 退出 0。 |
| frontend：`npm run type-check` | — | 退出 0。 |
| frontend：`npm run build` | — | 退出 0，Vite 构建用时 29.45 秒。 |
| frontend：`$env:DEBUG='pw:webserver'; $env:PYTHONUTF8='1'; npm run test:e2e` | 118／0／0 | 退出 0，8.2 分钟，1 worker；[本轮 Chromium HTML](../../frontend/playwright-report/run-db9R4P/index.html)。 |
| backend：同一隔离运行器分别传 `qa_live`、`qa_browser.BrowserProbe`、`qa_race.RaceProbe` | 8／0／0；1／0／0；1／0／0 | 三次退出 0；浏览器和交错探针刻意断言能观察到问题，退出 0 不代表两项 P2 验收通过。 |

补充测试的 `PYTHONPATH` 指向项目忽略的 [本轮探针目录](../../frontend/.e2e/qa-86f87d7f/)，使用进程范围内随机测试密钥、`LIFEOS_ENV=test`、`AUTH_TRUSTED_ORIGINS=http://127.0.0.1:4219`、`ACCESS_TOKEN_EXPIRE_MINUTES=30`；数据库 URL 由隔离运行器设置。首个 HTTP 探针因本地依赖名为 `httpx2` 而非 `httpx`，在导入时中止（0 组业务测试、1 个加载错误；[首轮日志](../../frontend/.e2e/qa-86f87d7f/http-db.log)）；仅调整未跟踪探针的导入后，8 组全通过。可查看[复跑日志](../../frontend/.e2e/qa-86f87d7f/http-db-recheck.log)、[浏览器探针](../../frontend/.e2e/qa-86f87d7f/browser-probe.log)和[并发探针](../../frontend/.e2e/qa-86f87d7f/race-probe.log)。

## 问题清单

**P0、P1：本轮未发现。**

| 编号 | 状态、复现及证据 | 影响、原因及建议 |
| --- | --- | --- |
| QA-001 · P2 | **真实 Chromium 已复现。** 同账号在两个标签页加载 Settings（默认周一）；第二页保存周日，真实 PATCH／GET 均 200、`week_start=0`。回第一个标签页打开 History 和 Settings，仍显示周一；整页刷新立即变周日。[探针日志](../../frontend/.e2e/qa-86f87d7f/browser-probe.log) | 仅同账号打开的其他标签页可能长期使用旧周首；保存值与数据库正常。原因已确认：[偏好缓存](../../frontend/src/stores/preferences.ts#L31)在 ready 时直接返回，没有同账号跨页通知或前台刷新，[History](../../frontend/src/views/HistoryView.vue#L39)和 [Settings](../../frontend/src/views/SettingsView.vue#L15)都调用该缓存加载。建议在成功保存后按会话通知其他标签页读回，保留未保存草稿。 |
| QA-002 · P2 | **真实 HTTP 加时序注入已复现。** 准备一个未打卡的习惯；暂停第一次 PUT 在已完成所有权查询后，同账号 DELETE 返回 204；释放 PUT 后返回脱敏 500，重试为 404。GET 为空，无孤立打卡，外键检查无违规。[探针日志](../../frontend/.e2e/qa-86f87d7f/race-probe.log) | 影响同账号同时删除和打卡，可能把已删除习惯呈现为服务故障；没有重建或破坏数据。根因已确认：[打卡路由](../../backend/app/routers/habits.py#L99)在所有权读取之后单独插入，期间父行可被[删除](../../backend/app/routers/habits.py#L91)；FK 拦截后[中间件](../../backend/app/main.py#L23)以 500 处理，与[契约](../BACKEND_API_CONTRACT.md#habits-与打卡)的不存在分支不一致。建议让所属检查与打卡写入处于同一序列化边界，或在回滚后针对已知竞态安全地映射 404，附带并发回归。 |
| QA-003 · P3 | **源码确认启动校验覆盖缺口，未复现实际数据故障。** 对照[任务建表](../../backend/app/db/migrations.py#L173)、[结构校验](../../backend/app/db/migrations.py#L102)和[启动门禁](../../backend/app/db/migrations.py#L306)：启动不比较 Task 枚举 CHECK，也不执行迁移内的外键数据检查。可在另行建立的标记 v6 库中保留其余表结构、去掉任务 CHECK，再对比启动门禁与显式约束检查；本轮未制造这种库。 | 潜在影响限于从库外损坏、导入或手工变更导致的结构／历史数据漂移；正常迁移生成的库已通过测试。建议扩展离线验证／恢复门禁以识别漂移，避免在每次应用启动时引入未经评估的全库扫描。 |

历史 REL-005～REL-008（P2）、REL-009 和 ACC-001（P3）沿用原状态；本轮未见升级证据。QA-001 是两个真实标签页读到不同状态，和 REL-005 的异常 PATCH 回显是不同情形。[前端可靠性台账](FRONTEND_RELIABILITY.md)、[上一轮系统联合回归](SYSTEM_JOINT_ACCEPTANCE_2026-11-16.md)及 [SYS-001／002 的来源](SYSTEM_ROBUSTNESS_POST_REL004.md)保留不变。

## 未覆盖与建议次序

- 本轮不代表人工验收、正式迁移或生产验收。未验证生产 HTTPS／反向代理、生产限流配置、外部安全扫描、长期高负载或多实例、逐个历史库升级及真实灾备恢复。未新增手机／平板范围，也未验收视觉候选。
- 建议先评审 QA-001；QA-002 可在下次 Habits 并发改动前补齐，QA-003 随数据库校验工具治理；无新 P0／P1 阻塞业务规划。动手修复、人工验收结果认定、真实库迁移或发布另行确认。
- 本轮只新增本报告，更新 [项目状态](../context/PROJECT_STATUS.md)、[路线图](../context/DEVELOPMENT_ROADMAP.md)及[上下文索引](../context/CONTEXT_INDEX.md)；探针和测试产物留在项目既有忽略目录。
