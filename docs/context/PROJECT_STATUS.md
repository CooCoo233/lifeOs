# LifeOS 项目状态

核对日期：**2026-12-18（Asia/Shanghai）**。本页维护唯一当前状态。[正式接手入口](CODEX_HANDOFF.md)

## 当前接续点

- **健康数据后端本地批（2026-12-18，模拟验证）**。SQLite 目标升至 v19，新增按用户隔离的 `health_daily`、`health_sync_state`，以及鉴权的 `GET /api/me/health`、`POST /api/me/health/sync`。Intervals 密钥仅读后端环境变量，只保存白名单字段，不存原始 JSON；手动同步限频、幂等、缺失保持 null、失败保留旧数据。仅以模拟上游和隔离 SQLite 验证，未配置真实密钥、未调用真实 Intervals、未迁移真实库、未改前端。见 [健康数据台账](../features/health/TASKS.md)。

- **手机项目拆分（2026-12-15，分支 `mobile`，未合并，下一步未批准）**。`77d9efe` 的手机界面已复制到仓库根目录 `mobile/`，独立使用 Vue 3、TypeScript、Vite 和 Pinia，并继续调用 feature/auth 的现有后端。未改 `backend/` 和 API 契约。该分支上的 `frontend/` 恢复为 `feature/auth` 的 `d8fed591`。远程 `cursor/mobile-layout-df4f`、`feature/auth` 和 `main` 未改。未合并 PR #13，未打包安装包，未部署。`mobile` 的 `npm test` 与 `npm run build` 通过。
- **数据库维护收口（2026-12-08，工具和隔离演练已就绪；真实库未迁移）**。继续使用现有 `python -m scripts.migrate`，启动仍拒绝自动迁移。隔离 v5 样本可升到 v17；v17 DDL 中断后回滚到 v5，升级前备份可用。`migrate --check` 与带隔离标记的 `database_safety check` 均通过。真实库迁移仍须单独授权才能执行。本轮没有迁移、打开或修改任何真实库。启动按方案 C **故意不**跑数据级 `PRAGMA foreign_key_check`：`check_db`、lifespan 和 `require_current_schema` 只核对版本和结构（ADR 0001）。数据外键只留在迁移写事务提交前，以及离线 `database_safety check`。定期清理是两条独立命令。`python -m scripts.prune_auth_sessions` 只删除 `expires_at` 早于现在 7 天的认证会话；绝对期限未到的会话不删，即使已撤销；轮换行随会话级联，孤立且同样超过 7 天的轮换行可另删。`python -m scripts.prune_idempotency` 只清过期载荷并保留键。批次上限 500，至少每天可跑，不在请求路径上做大批量清理。Windows 计划任务默认不安装，即使注册也是禁用。未改业务 API，未做 B1D-003，未部署。隔离全量 `LIFEOS_ENV=test PYTHON_DOTENV_DISABLED=1 python -B tests/run_isolated.py`：382 项里通过 375、跳过 7（既有 Windows 启动器）、失败 0。见 [SQLite 运维手册](../DATABASE_RUNBOOK.md)。
- **ADR 0004 新签发 JWT 绑定会话，旧每日 Plan 可选版本（2026-12-06 首次采纳已并入 feature/auth；同日修订取消无 `sid` 兼容）**。新 Access JWT 必须带 `sid`，并绑定服务端会话。CLI 登录（`cookie_session` 为 false）也创建可撤销会话，不发 Cookie，也不撤销其他浏览器会话。退出或撤销该会话后，带该 `sid` 的 JWT 立即 401。2026-12-06 修订：产品尚未投产，没有需要兼容的存量 Access JWT，取消无 `sid` 令牌用到原到期的兼容。每个授权请求都必须带 `sid`，且会话有效、未撤销、未过期；缺少 `sid` 或会话缺失、无效、已撤销、已过期均 401，不保留过渡宽限。不引入 Access `jti` 黑名单。旧 `PATCH /api/plans/{plan_id}` 的 `expected_revision` 可选：省略仍写入，不符返回 409 且不写入；GET、POST、PATCH 成功的 `PlanItem` 含 `revision`。见 [ADR 0004](../adr/0004-jwt-sid-and-optional-plan-revision.md)。隔离测试通过：`test_auth` 19、`test_auth_sessions` 33、`test_plan_api` 7，以及创建幂等、简报、导入预览、数据库日志与安全、习惯、关联、历史快照、偏好、周期、任务和数据导出，合计 211 项，失败和跳过为 0。未连接真实库。浏览器 E2E 未跑。未做真实库迁移、定期清理、启动期 foreign_key_check、B1D-003 归档或部署。不改变 ADR 0003 的宽限期重放。性能基准 `tests.perf_backend` 的令牌夹具已改为绑定会话。该基准在进入 HTTP 之前就因 `planned_tasks` 为 0 失败，与修订前的 `feature/auth` 相同，不作为本轮验收。
- **ADR 0003 宽限期幂等刷新（2026-12-06，已并入 feature/auth，浏览器与 E2E 待验）**。`POST /api/auth/refresh` 在直接前一代摘要被消费后的 5 秒内重发当前 Refresh Cookie，并签发同一 `sid` 的新 Access JWT，不再次轮换。非直接前代，以及 `session_id` 与 Cookie 不是同一会话，返回 `409` 且不写 Cookie；窗口外重放仍撤销该族并返回 `401`。当前 Cookie 明文只留在进程内存，窗口结束后只保留哈希。隔离认证测试 49/49（`test_auth` 17、`test_auth_sessions` 32），失败和跳过为 0。未连接真实库。浏览器与 E2E 尚未运行。
- **CONTEXT-SYNC-01** 已同步现行文档，功能开发暂停。源码目标 SQLite v17；本轮只在禁止文件连接的内存库验证空库目标结构与 37 张表。未访问真实开发库、固定验收库或通用开发库，未重跑整套业务测试。
- **人工复验**：F-INT-02C 主要功能和 UI 已人工通过；后续公共字段动效、溢出及弹窗定位整改等待人工复验。FIX-A 和 FIX-B 的专项自动化证据有效，现场人工复验尚未完成。固定与通用实例下次正常启动后的 Cookie 隔离现场效果仍待核对；不据历史报告推断本轮进程状态。
- **AUTH-GRACE-01 前端宽限重试（2026-12-06，Node 已验证）**。续期结果未知时，5 秒内在同一 Web Lock 中重放一次原会话提示。明确 409 改为持锁等待跨标签页会话通知，再最多采用当前 Cookie 一次；没有通知则结束会话并提示重新登录。不再在短延迟后连发旧 Cookie。`npm test` 72/72，类型检查与生产构建通过。未连接真实库，浏览器 E2E 尚未运行。
- **待调查及暂缓**：需收集偶发闪烁的稳定步骤。快速整页跳转中止续期后，客户端不再连发旧 Cookie，服务端宽限期重放已在 feature/auth。FA-011 P3 的新旧职责拆分暂缓。B1D-001 已定向修复，B1D-003 仍待界定。非 Chromium、真实设备和生产发布验收仍不完整。[审计与整改](../audits/F_AUDIT_01.md)
- **后续**：F-INT-03～06 保留在[路线图](DEVELOPMENT_ROADMAP.md#当前后续阶段)，没有已批准的新开发。

## 最近交付及历史阶段

- **F-AUDIT-01-FIX-B 中优先级整改（2026-11-28，已验证并交付）**。修复 FA-004 至 FA-010 的历史日期和月历、登录提示定位、习惯读取、计划选择、开发续期 Cookie 与夹具组合。类型检查、构建、35 个不同的隔离 Chromium 场景、5 项 Node 和 11 项 Python 通过。运行中的固定实例下一次正常启动时加载 Cookie 配置。P3 保留待办，偶发闪烁待稳定复现。[整改与测试记录](../audits/F_AUDIT_01.md#f-audit-01-fix-b)
- **F-AUDIT-01-FIX-A 高优先级整改（2026-11-28，已验证，人工复验暂缓）**。FA-001 使用三方字段比较与差量 PATCH，避免并发字段被覆盖。FA-002 为今日打卡读取补齐未知状态和重试。FA-003 恢复临时故障下的普通任务创建，保留不兼容及只读门禁。类型检查、生产构建、Node 7 项及 30 个不同的隔离 Chromium 场景通过复核。[整改与测试记录](../audits/F_AUDIT_01.md#f-audit-01-fix-a)
- **F-AUDIT-01 前端全局审计（2026-11-28，审计完成）**。F-INT-02C 主要功能和 UI 已通过人工验收。审计复现目标及任务安排在版本冲突恢复后覆盖另一端已保存的字段，以及习惯打卡和任务创建的错误恢复缺口。记录八页覆盖、分级和隔离验证。[审计报告](../audits/F_AUDIT_01.md)
- **早期基线**：REL-004 T001～T005 当轮自动化通过。D1／D2 已实施且有历史真实 v5 启动证据。Context Engineering V3.0.1 已冻结；C1.3 退出撤销 P1 修复的独立复验为 B。[Tasks 台账](../features/tasks/TASKS.md)
- **F-INT-02C 前端规划创建（2026-11-28，主要功能和 UI 已人工通过）**。core 接入四类规划创建。原收据定位默认阶段和子项。初次类型检查、构建、Node 65/65 和 Chromium 27 个不同场景通过；后续整改的人工复验独立记录。[实施和证据](../features/desktop-ui/F_INT_02C.md) · [人工确认来源](../audits/F_AUDIT_01.md)
- **F-INT-02C 人工验收整改（2026-11-28）**。返回按钮、编辑弹窗布局、关联面板与解除关联按钮已通过人工验收。错误震动增强与阶段追加已做 Chromium 专项复验，固定隔离实例继续运行，等待动效人工确认。原有专项验收数据已只读核实。偶发闪烁待稳定复现。[本轮专项](../features/desktop-ui/F_INT_02C.md#校验动效与阶段追加复验)
- **公共表单校验反馈（2026-11-28）**。已有规划创建与编辑入口继续复用公共反馈。任务、习惯、日程、登录注册、周期规则和审计日期等有字段校验的入口完成接入。有界面 Chrome 已核实长期计划的动效播放结束。通用与固定验收实例保留各自的 SQLite v17 隔离库。[覆盖与证据](../features/desktop-ui/F_INT_02C.md#公共表单校验反馈覆盖)
- **校验动效与弹窗定位（2026-11-28，待人工复验）**。已修正字段位移导致的正文横向滚动和弹窗重新居中。有界面 Chrome 逐帧确认三个创建弹窗静止，日期和下拉浮层可用。固定验收继续运行。[根因和浏览器记录](../features/desktop-ui/F_INT_02C.md#校验动效滚动与弹窗定位整改)
- **F-INT-02C 后端收尾（2026-11-28）**。省略位置时追加阶段，归档父项恢复后再建子项，兼容原成功收据，最终隔离定向 27/27。对应前端已在本页 F-INT-02C 条目记录，完整后端审计 B-AUDIT-01 单列。[后端台账](../features/desktop-ui/TASKS.md#f-int-02c-后端创建接入前检查) · [接入契约](../BACKEND_API_CONTRACT.md#规划实体创建接入f-int-02c)
- **F-INT-02B-FIX（2026-11-28）**。统一各模式的北京时间业务日与日期控件，兼容模式 B1D-001 原跨周回归已通过。总览按实时北京时间显示昼夜问候。固定 `15732` 用原账号验证「目标」二级导航、真实数据、深链接和详情返回。正式验收资料与后续同库启动命令见本轮报告。[实施与证据](../features/desktop-ui/F_INT_02B_FIX.md)
- **目标和长期计划的原窗口复验**。用户实际访问的通用隔离 `15173` 曾默认载入兼容模式，侧栏禁用且直达回总览。现改为默认新版与历史 v3，沿用端口、会话与隔离库。在原 Chrome 标签页通过鼠标和直达验证，列表 API 返回 200。服务留运行，待用户确认。[复现与修复](../features/desktop-ui/F_INT_02B_FIX.md#用户原浏览器复现与修复)
- **F-INT-02B（2026-11-28，已验证，待人工验收）**。新版独立任务创建按后端能力开放，支持已有习惯关联以及经确认的原子即时完成。后端专项 36/36、Node 65/65，新版可写 7/7、只读 1/1、兼容浏览器 17/17。固定 `15732` 已更新，隔离业务数据摘要一致。其他创建门禁及 B1D-001 延期保留。[验收和 Node 定向排查](../features/desktop-ui/F_INT_02B.md)
- **F-INT-02A（2026-11-27，基础能力已验证）**。已接入新版创建收据和作用域提交锁，当前用于开放的周期执行生成；复用新版编辑与关联的异常分类和表单管理。最终 Node 65/65、隔离后端专项 55/55、浏览器专项 31/31，类型检查及构建通过。七类创建保持门禁，直接创建已完成任务的原子写入方案待确认。人工验收继续暂停。[实现、创建契约与验证](../features/desktop-ui/F_INT_02A.md)
- **F-INT-01（2026-11-27，已验证，待人工验收）**。固定 `--review` 入口在 `15732` 提供新版八页及 v3 历史，沿用原验收账号与 v17 隔离库。旧兼容人工端口已停用，兼容回归继续独立用库。固定入口重启后未发现验收业务数据差异。[启动与验证](../features/desktop-ui/F_INT_01.md)
- **F-UI-02（2026-11-27，初验认可，细节待人工复核）**。按人工反馈整改习惯日期、管理弹窗、兼容任务表单和侧栏。二级顺序为「任务、目标、计划」。原门禁、深链接及 B1D-001 的延期保留。八页首次验证与专项证据单独记录，当前人工验收入口见 F-INT-01。[实施报告](../features/desktop-ui/F_UI_02.md) · [交互细节](../features/desktop-ui/F_UI_02_DETAILS.md)
- **F-UI-02 公共表单控件（2026-11-27，待人工复核）**。统一 20 个日期和 26 个单项下拉使用点。兼容任务在提交「已完成」创建前确认，登录注册说明采用柔和灰色。[实施与验证](../features/desktop-ui/F_UI_02_CONTROLS.md)
- **F-UI-01（2026-11-25，已验证，待人工审核）**。方案 B 导航、公共布局和真实任务单列清单已接入。三档桌面实际截图和操作对照齐备，常规首轮 63/69、六项失败均经定向复验，定向组 22/22，新版相关三组复验 9/9，均无跳过。Node 62/62，类型检查和构建通过。两套隔离 v17 人工实例继续运行，下一前端开发批次等待授权。[实施报告和入口](../features/desktop-ui/F_UI_01.md)
- **UI-FIX-01（2026-11-25，历史设计记录）**。人工试用后采用「目标」工作区收纳目标、任务和长期计划。Figma Page 1 更新了八页及相关交互。最新人工审核版本及对应前端实施见 F-UI-02。[正式实施索引](../features/desktop-ui/UI_IMPLEMENTATION_INDEX.md#ui-fix-01-交接)
- **UI-FINAL-02（2026-11-25）**。批准的方案 B 与 Figma 视觉基线已冻结。六项操作效率规范、正式 Frame 清单和交互实施边界已归档。F-UI-01 使用该冻结版本，当前功能发布门禁继续有效。[正式实施索引](../features/desktop-ui/UI_IMPLEMENTATION_INDEX.md)
- **DEV-RECOVERY-03（2026-11-25，待人工验收）**。新增独立后端开发入口，默认 8001，与一体化模式分库。两种模式均在备用端口完成 v17 首次启动和重启持久化验证，路径门禁与 SQLite 隔离专项 20/20 通过。8001 本机绑定返回 10048，真实库未访问。[验证记录](../features/desktop-ui/TASKS.md#dev-recovery-03-后端独立启动) · [启动方式](../../README.md#隔离开发环境)
- **DEV-RECOVERY-02（2026-11-25，已验收）**。两套 Playwright runner 已在隔离 SQLite v17 执行。常规全量 142 项，141 通过、B1D-001 失败、0 跳过，退出 1。新版十组 30/30，独立简报 UI 5/5，Node 62/62，类型检查和构建通过。Windows 隔离开发环境已验证首次启动、重启持久化和分库。用户接受 B1D-001 延期，保留失败断言与 7 张视觉候选。真实库和产品代码未操作。[执行报告](../features/desktop-ui/DEV_RECOVERY_02.md) · [启动方式](../../README.md#隔离开发环境)
- **DEV-RECOVERY-01（2026-11-25，隔离环境已验证）**：真实开发库文件头为 v5，同哈希临时副本复现启动门禁错误「数据库版本为 5，应用需要 17」，Uvicorn 退出码为 3。全新隔离库经完整显式迁移达到 v17，完整性与外键检查通过，后端隔离全量 334/334，失败和跳过均为 0。FastAPI、OpenAPI、注册登录及核心读取通过，Chromium 经 Vite 同源代理登录并读出隔离测试任务。当时 Playwright runner 固定 v9 和 v15，前端 v17 联调使用独立烟测。真实库前后 SHA-256 一致，迁移仍待独立授权。[本地启动方式](../../README.md#隔离开发环境)
- **技术基线**：Vue 3、TypeScript、Vite、Pinia、Ant Design Vue，Python 3.11+、FastAPI、SQLAlchemy、SQLite 和 Playwright。浏览器使用内存 Access JWT 加 HttpOnly Refresh Cookie。当前工作区源码要求 v17。真实开发库在 DEV-RECOVERY-01 仅做只读文件级检查，最近核验为 v5。真实库迁移须独立授权。
- **V1.0 后端第二批**：第一批 v10 和第二批 v11 均已由用户验收。第二批通过隔离后端 237/237。[任务与证据](../features/tasks/TASKS.md#tasks-t005-v10-后端第二批兼容修复)
- **V1.0 后端第三批**：v12 的长期 PlanHabit、TaskHabit 和打卡来源已由用户验收，隔离全量 247/247。该批真实 v5 的临时副本九张旧表对账一致。[任务与证据](../features/habit-history/TASKS.md#habit-link-t001-v10-后端第三批)
- **V1.0 后端第四批**：v13 模板、周期执行、自动生成及未来同步通过隔离全量 260/260，原 247 项和新增专项 13 项全部通过。旧样本数据对账和迁移回滚通过，用户已验收。[任务与证据](../features/tasks/TASKS.md#tasks-t006-v10-后端第四批周期任务)
- **V1.0 后端第五批**：v14 加入实时历史、D1 v3、独立进度快照、统一审计查询和用户主动回收。Task、Habit 和旧日程继续使用原有业务身份。隔离全量 267/267，既有 260 项均通过。用户已验收。[任务与证据](../features/history/TASKS.md#hist-t005-v10-后端第五批)
- **V1.0 后端第六批**：v14 上集成 Goal／Milestone、Plan／Phase、Task v2、日计划读取和跨模块流程。隔离全量 276/276，通过全部既有 267 项和新增 9 项。待用户验收。子任务、标签及客户端发布门禁见[联合验收记录](../audits/LIFEOS_V1_BACKEND_INTEGRATION.md)。
- **B-FIX-01 后端正确性与事务稳定性**：只处理待确认依据传播和会话活动副写自阻塞。修复前五项永久用例均复现问题，修复后专项 5/5、受影响模块 96/96、隔离全量 281/281，失败和跳过均为 0。v14 结构未改，待人工验收。[修复台账](../features/tasks/TASKS.md#b-fix-01-后端正确性与事务稳定性)
- **B-FIX-02 创建幂等与恢复重放**：v15 扩展创建收据范围；回收站恢复绑定删除版本。后端隔离全量 288/288，待人工审核。前端恢复配套见 B-FIX-02-C。真实库未升级。[文件清单与验证](../features/create-idempotency/TASKS.md#b-fix-02-创建幂等与恢复重放安全)
- **B-FIX-02-C 回收站恢复协议兼容**：F3 core 使用删除 revision 和原操作 ID，页面刷新后按账号查询原收据；F3 read 仅查看，legacy 不开放回收站。[范围与证据](../features/create-idempotency/TASKS.md#b-fix-02-c-回收站恢复协议兼容)
- **B-FIX-03 生产安全与迁移恢复门禁**：已接入显式生产 TLS 启动入口和登录／注册资源限额；迁移 CLI 校验升级前备份，并在提交前严格校验目标。独立 v5 → v15 九表对账、v15 中断回滚、备份恢复和 v15 启动读取已演练。隔离全量 297/297，失败与跳过均为 0。本机真实 TLS 启动与限流烟测通过。正式代理、证书与同源路由待部署验收。[生产约束](../adr/0002-cookie-refresh-sessions.md#b-fix-03-生产入口与认证限额) · [SQLite 运维手册](../DATABASE_RUNBOOK.md)
- **B-FIX-04A 后端性能与长期运行**：完成 P2-01 列表与关系批量读取、P2-02 日历史候选回放及周期生成窗口和单模板隔离。1 年与 4 年基准通过，后端隔离全量 302/302。工作区仍为 v15，真实开发库 SHA-256 一致。B-FIX-01～04A 人工验收继续延期。[测量与回归记录](../audits/LIFEOS_B_FIX_04A_PERFORMANCE.md)
- **B-FIX-04B 后端可维护性**：共享事务、资源归属、业务时间和审计投影。历史时间线折叠已确认的重复呈现。PlanTask 使用独立 DTO，接口字段保持兼容。全新锁定依赖环境专项 65/65、后端隔离全量 304/304，全部通过，失败和跳过均为 0。工作区迁移仍为 v15，人工验收继续延期。[变更与验收记录](../audits/LIFEOS_B_FIX_04B_MAINTAINABILITY.md)
- **B-DATA-01A 用户数据导入导出**：三项产品决策已冻结。首版仅用于业务空账号，保留源身份、冻结历史及原删除时间，隔离外部审计与本地收据，并在目标端重新保护回收期限。v15 的工程缺口和最小迁移提案已记录，实施批次尚未授权。[冻结设计和验收矩阵](../architecture/LifeOS_USER_DATA_PORTABILITY_DESIGN.md)
- **B-DATA-01B 用户业务数据导出**：在 v15 交付只读账号导出，保留关系、软删除、历史及冻结快照原文。Daily Brief 为全站共享资料，与用户包和空账号判断无关。隔离专项 9/9、后端全量 313/313，失败和跳过均为 0。真实库文件哈希一致。人工验收延期。[交付与验证](../features/data-portability/TASKS.md)
- **B-DATA-01C 导入**：工作区新增 v16 元数据和回收保护，诊断预检专项 7/7、后端隔离全量 320/320 通过。V1 包缺少可移植的拒绝确认依据，受控装载演练阻塞，正式导入停在 01C-A。[证据与门禁](../features/data-portability/TASKS.md)
- **B-DATA-01C-A1 判定依据可移植性**：新提议保存结构化依据，确认与拒绝绑定原提议。默认导出 V2，预检兼容 V1，并拒绝无法验证的旧判定。隔离元数据装载验证旧拒绝继续生效、Task 再次完成可触发新提议。专项 40/40、隔离全量 327/327 通过。SQLite 保持 v16，正式导入等待下一阶段授权。[文件与验收](../features/data-portability/TASKS.md#b-data-01c-a1-验证)
- **B-DATA-01C-B0 正式导入设计审核**：已完成，B 批实施及再导出 V3 已获授权。B0 阶段只做源码和文档核对。[事务设计与验收门槛](../architecture/LifeOS_USER_DATA_PORTABILITY_DESIGN.md#9-b-data-01c-b0-正式导入实施方案)
- **B-DATA-01C-B 正式导入**：工作区引入 v17、空账号原子导入、独立成功收据与带历史来源的 V3 再导出。隔离后端全量 334/334，失败和跳过均为 0。真实开发库未访问，人工验收待进行。首次提交依赖同进程预检工件。[实施及验证记录](../features/data-portability/TASKS.md)
- **V1.0 前端 F2-B**：兼容底座已实施。当前 v14 核验通过 Node 59/59、类型检查、构建、隔离 API 276/276 和 Chromium 6/6。历史 v9／B1-D 复跑因匹配源码工件缺失为 BLOCKED。等待 F2-B 验收，五个无收据的 v2 创建入口关闭。[本轮验收与影响范围](../audits/LIFEOS_V1_FRONTEND_F2B_ACCEPTANCE.md)
- **V1.0 B1-B 习惯历史（2026-11-17）**：后端已实现规则生效区间、保留取消记录、独立周进度、加权日统计及 Habit 与每日 Plan 的同账号多对多关系。新快照复用每日规则投影；旧冻结快照保持原样。B1-B 的隔离专项 68/68、后端全量 210/210，均退出 0，无失败或跳过；通过 v8 → v9、v5 → v9 和整链回滚。[后端任务与证据](../features/habit-history/TASKS.md) · [API 契约](../BACKEND_API_CONTRACT.md#b1-b-规则统计与关联接口)
- **V1.0 B1-C 习惯前端**：Habits 已接入规则预约、归档／恢复、日打卡与补记审计、周目标和习惯－计划关联；Dashboard 与实时 History 改读后端每日统计，保留已存的冻结快照。B1-C 当轮 Node 52/52、Chromium 定向与关联回归 73/73，类型检查和构建通过。[前端范围与验证](../features/habit-history/TASKS.md#b1-c-前端适配)
- **V1.0 业务时区**：北京时间（UTC+8，技术标识 `Asia/Shanghai`）是唯一业务时区，适用于每日业务日期、每日打卡、每周统计周期、习惯规则生效日期、归档与恢复日期，以及 Dashboard、History 和 Daily Brief 的业务日期。当前产品面向中国时区使用，多时区设备和用户的兼容性留待后续产品阶段。[长期规则和待办](DEVELOPMENT_ROADMAP.md#v10-业务时区)
- **V1.0 B1-D（2026-11-18）**：原始隔离自动化验收为 **PARTIAL PASS**。当轮后端全量 210/210、专项 68/68、Node 52/52、Chromium 现有关键回归 101/101，联合最终 3/4。B1D-001 当轮经批准延期，已在 F-INT-02B-FIX 定向修复并通过原跨周复验。计划归档仍缺少现行契约和实现，批次 1 保持开放，等待确认 B1D-003 验收范围。隔离库 v9、标记 `0x4C4F4532`、完整性和外键检查通过。[联合验收报告](../audits/HABIT_HISTORY_B1_D_ACCEPTANCE_2026-11-18.md) · [跨日复验](../features/desktop-ui/F_INT_02B_FIX.md)
- **已交付**：Auth、Habits、Plans、Tasks、History 快照和 Settings 偏好已接真实 API（23 条已验证业务路由）。Tasks C1 已人工验收，登录修复 C1.2.1 已验收。Dashboard／History 实时聚合，冻结快照单独查看。账号周起始偏好已通过隔离 v5 持久化与 History 联动验证。
- **Daily Brief（2026-11-17）**：B2 后端和 B3 前端已通过隔离验收。T005-C 交付 42 条核准知识（七类各 6；25 条可外发、17 条仅本地），v8 实测实际发布四条。Qwen 一次 HTTP 200、734 ms，主题覆盖从本地 4 类降为 3 类，未见组合改善。T005-C 定向 54/54、后端全量 177/177、真实隔离验收 1/1，无失败或跳过；内容和是否启用模型待人工审阅。[内容、授权与样本](../features/daily-brief/CONTENT_ACCEPTANCE.md) · [任务与测试](../features/daily-brief/TASKS.md#t005-c-正式知识素材与真实模型验收) · [正式契约](../BACKEND_API_CONTRACT.md#daily-brief当日全局简报)
- **Daily Brief 调度（2026-11-17）**：T006-D3 一次 Scheduler 手动启动专项五项全部通过，验收关闭。原账户 S4U 最低权限运行本地排序，隔离 v8 库首次发布 4 条，第二次新增 0 条、两表指纹不变，两个退出码均为 0。测试任务已禁用并保留；真实 06:00 触发、注销运行、关机补跑及生产启用未验证。[D3 验收证据](../features/daily-brief/TASKS.md#t006-d3-实际运行验收)
- **D1 当前进度**：HIST-T001／T002 后端已实现并通过隔离测试；HIST-T003 前端已接入，真实库的快照表已完成结构验证，待人工验收。[需求](../features/history/REQUIREMENTS.md) · [设计](../features/history/DESIGN.md) · [任务台账](../features/history/TASKS.md)
- **D2 当前进度**为 SET-T001 至 SET-T005 已通过隔离验证，等待最终验收。[正式契约](../BACKEND_API_CONTRACT.md#settings用户偏好) · [实施台账](../features/settings/TASKS.md)
- **下一项已批准的业务工作**：无。等待后端第四批验收和 B1D-003 验收范围确认。第五批、真实库迁移和真实账号联调均须另行批准。D1／D2 人工验收、生产代理验证和视觉基准仍待确认。[路线图](DEVELOPMENT_ROADMAP.md)
- **V1.0 批次 0（2026-11-17）**：数据安全工具通过隔离验证，待人工审阅。新增离线备份、完整校验和新路径恢复，复用 SQLite Backup API；九张 v5 原表在恢复及 v5 → v8 演练中结构、索引和记录一致。v8 故障注入后源库字节不变并保持 v5，备份可读。专项 12/12、后端全量 201/201，均退出 0，无失败、跳过；全量使用普通 Windows 用户的隔离运行器。未访问真实开发库、未改业务 API。[运维手册和专项入口](../DATABASE_RUNBOOK.md)
- **整体健壮性审查（2026-11-16）**：未发现 P0。SYS-002 数据库异常日志脱敏已修复并通过隔离复验；SYS-001 已拆分创建恢复与已有记录写入，定向与完整自动化回归均通过，待统一验收。未发现独立重构事项。[整体审计](../audits/SYSTEM_ROBUSTNESS_POST_REL004.md) · [SYS-001 台账](../features/write-recovery/TASKS.md#sys-001-待恢复创建与已有记录写操作解耦)
- **系统联合回归（2026-11-16）**：通过本轮隔离自动化验收，具备在隔离 v6 环境开展统一人工验收的条件，尚未执行。无新的 P0、P1、P2；旧交接及契约状态摘要过时记为 P3，保留原文待整理。[本轮验收记录](../audits/SYSTEM_JOINT_ACCEPTANCE_2026-11-16.md)
- **全面技术质量审查（2026-11-16）**：新的隔离回归未发现 P0、P1 或实质性全局架构缺陷。额外探针复现 Settings 周起始日跨标签页陈旧（QA-001，P2）和习惯删除／打卡交错时错误返回 500（QA-002，P2，无孤立记录）；源码确认 SQLite 启动校验覆盖缺口（QA-003，P3）。可规划下一阶段业务；未授权修复、人工验收认定或真实库迁移。[本轮审查与证据](../audits/TECHNICAL_QUALITY_REVIEW_2026-11-16.md)

## 验证与已知缺口

以下保留往期核验结果。最新未验收和未关闭问题以页首为准。各轮测试覆盖不可直接合计为当前全量通过。

- **本轮全面质量验证（2026-11-16）**：后端 145/145（其中迁移 22、日志安全 7、幂等 11）、前端 Node 48/48、类型检查、生产构建、[Chromium 118/118](../../frontend/playwright-report/run-db9R4P/index.html)；额外真实 HTTP 与数据库 8/8，另完成两个复现探针。补充探针首轮依赖导入错误后复跑通过。独立库的 v6、标记 `0x4C4F4532`、完整性及外键检查均已验证；未接触真实开发库和持久化人工验收库。历史问题保留。[命令与覆盖边界](../audits/TECHNICAL_QUALITY_REVIEW_2026-11-16.md)

- **本轮联合验证（2026-11-16）**：后端全量 145/145、Node 48/48、类型检查和生产构建通过；Chromium [初轮定向 67/67](../../frontend/playwright-report/run-EWsbkQ/index.html)、[补充复验 4/4](../../frontend/playwright-report/run-Hqlw7q/index.html)、[全量 118/118](../../frontend/playwright-report/run-z7EpJq/index.html)，均退出 0，无失败或跳过。补充首跑 3 项失败为新增脚本误用内嵌表单的关闭方式，已按页面现有操作复验。真实 HTTP 覆盖 SYS-001／SYS-002、核心业务、跨标签与账号隔离，六个页面在三个桌面视口通过。仅测试独立 SQLite v6（标记 `0x4C4F4532`）；真实开发库未读取、连接或迁移。未更新视觉基准。[命令、范围与报告](../audits/SYSTEM_JOINT_ACCEPTANCE_2026-11-16.md)

- **SYS-001（2026-11-16）**：待确认创建不再阻止已加载的习惯、计划、任务写入；恢复仍需原输入和原键，列表查空或 `404` 不替换键。Node 48/48、类型检查、构建、[Chromium 定向 18/18](../../frontend/playwright-report/run-vX05q8/index.html)、[完整回归 118/118](../../frontend/playwright-report/run-2XMi3K/index.html)均退出 0，无失败或跳过。两份独立测试库均为 v6；真实开发库未连接、写入或迁移。[台账与恢复边界](../features/write-recovery/TASKS.md#sys-001-待恢复创建与已有记录写操作解耦)

- **SYS-002（2026-11-16）**：共享引擎隐藏绑定值并抑制结果行及原始驱动错误日志；未映射的存储错误保留通用 500，只记录安全诊断。测试覆盖注册哈希、业务写入回滚和原有认证行为。安全 7/7、迁移 22/22、Auth 37/37、REL-004 11/11、业务 API 41/41，后端全量 145/145；均退出 0，无失败或跳过。隔离 v6 文件已核对标记及路径，真实库未连接、写入或迁移。SYS-001 未改。[修复与验证](../audits/SYSTEM_ROBUSTNESS_POST_REL004.md#sys-002-修复记录2026-11-16)

- **REL-004 创建幂等（2026-11-16，T004／T005 历史验证）**：[真实 HTTP 联调 15/15](../../frontend/playwright-report/run-q5TYvE/index.html)；后端定向 111/111、全量 138/138；Node 46/46，类型检查和生产构建通过；[Chromium 定向复验 15/15](../../frontend/playwright-report/run-FlYsmY/index.html)、[全量 115/115](../../frontend/playwright-report/run-UQk0yz/index.html)。最终运行均退出 0，无失败或跳过。真实 FastAPI 与 Vite 经回环 HTTP 连接，单 worker，每轮独立 SQLite v6，标记 `0x4C4F4532`。超时、丢失响应、先读不到再重试及切号均通过；新增 404 用例的定位问题已修复，该批次未改产品代码。真实库未连接、写入或迁移。7 个视觉用例只生成候选，未人工批准基准。[命令、首次失败与历史结果](../features/create-idempotency/TASKS.md)

- **前端可靠性第一轮（2026-11-15）**：FIX-001 同账号缓存刷新、FIX-002 临时续期故障保留会话、FIX-003 History v1 快照验证均已修复。Node 43/43、类型检查、构建、Chromium 定向 5/5 和完整回归 104/104 均退出 0，无失败或跳过。两个浏览器运行分别使用独立 SQLite v5，真实开发库未连接、写入或迁移。REL-005 至 REL-009 暂缓。[证据、改动清单与接续入口](../audits/FRONTEND_RELIABILITY.md)

- **DESKTOP-UI-T001 桌面 UI 首轮修正（2026-11-15）**：总览统计日期文案、侧栏保存说明、History 分类摘要与跨月提示、Plans 草稿目标日期均已修正。Node 36/36、类型检查、构建、隔离 SQLite v5 Chromium 相关回归 39/39 均退出 0，含 1280×800、1440×900、1920×1080。沿用原有功能验收结论。UI 暂时冻结，后续代码健壮性审查与完整联调待安排。[任务记录和前后截图](../features/desktop-ui/TASKS.md)

- **WRITE-T001 写入响应与恢复（2026-11-15）**：Habits、Plans、Tasks 写响应校验，未知结果只通过 GET 核对。核对失败不展示过期实时统计，创建不自动重发。Node 36/36、类型检查、构建、Chromium 定向 4/4、完整 Chromium 96/96，均退出 0；测试无失败或跳过。定向验证 1280／1440／1920 px、Dashboard 快捷完成、History 实时统计和冻结快照。两轮使用独立 SQLite v5；未打开或连接真实库，未人工验收。[验证证据](../features/write-recovery/TASKS.md)

- **真实开发库 v3 → v5（2026-11-15）**：停写后经已批准的迁移 CLI 顺序执行 v4 和 v5，迁移与 `--check` 均退出 0。原七张表的结构、索引和全部记录逐行一致：`users` 2、`habits` 9、`habit_checkins` 66、`plans` 49、`tasks` 2、`auth_sessions` 3、`auth_refresh_uses` 6。新增 `history_snapshots` 和 `user_preferences` 均为空，主键、唯一约束或 CHECK 及用户级联外键符合迁移设计。`integrity_check` 返回 `ok`，`foreign_key_check` 无违规，无 SQLite 日志残留。
- **v5 迁移指纹与备份**：原库 94,208 字节，SHA-256 `74fc5aebd7dfb3b13aae8e11c09ad200aa9d22e39fc6ea1510c424c363ac67bc`；升级后 118,784 字节，SHA-256 `3bc37a22a86a0e09d240c64e09ff9c802725d465326be2682e0e326f4ea290aa`。`%LOCALAPPDATA%/LifeOS/Backups` 下三份 v3 备份独立校验通过：`lifeos-before-v5-20261115-180232-350957-1c613d57.sqlite`、`lifeos-before-v5-20261115-192601-370129-4e1a015c-preflight.sqlite`、`lifeos-before-v5-20261115-192601-370129-4e1a015c-cli.sqlite`。各为 94,208 字节，SHA-256 均为 `f1b0c419ba1b82030d8d6fb8e6064f9829947f59c67d3424013d732e4dc2a884`。已验证的 C1.3 v3 适配环境留在 `%LOCALAPPDATA%/LifeOS/Rollback/C1.3-v3-20261115-191241-50a944ba`，对应历史 Git 树 `6326f3b772cf9a78c359a3786ff7a696d2ca3d91`。
- **真实 v5 后端启动（2026-11-15）**：Uvicorn 以 `--reload --host 127.0.0.1 --port 8000` 启动，应用完成启动及版本检查，`GET /api/health` 多次返回 200、`status=ok`。健康检查后原库仍为迁移后指纹。启动日志留在 `%LOCALAPPDATA%/LifeOS/Logs/v5-start-20261115-192637-607-ed974438`。本轮未写入测试业务数据，未进行 D1／D2 人工功能验收。

- **HPREAD-T001 读取响应校验（2026-11-15）**：Habits 定义、打卡范围和 Plans 日期范围三个 GET 在入 Store 前校验完整数组。响应无效时进入现有失败与重试路径，Dashboard／History 不展示错误统计。Node 33/33、类型检查与构建通过；Windows Chromium 定向 3/3、全量 87/87，均无失败或跳过，退出 0。两轮分别使用独立 SQLite v5；真实开发库未打开内容、连接或修改。[任务台账与报告](../features/habits-plans-reads/TASKS.md#hpread-t001-校验三个读取入口)

- **SET-T005 真实联调复验（2026-11-15）** Node 33/33、类型检查和构建通过。独立后端迁移和 Preferences API 专项 28/28。Windows Chromium 经 Vite 连接真实 FastAPI，Settings／History 联合专项 18/18，全量 92/92，均无失败或跳过，退出 0。补验了迟到 PATCH、畸形保存响应核对及三个视口的月历、统计和冻结快照联动。两轮分别使用独占 SQLite v5，受控失败运行的临时资源已清理。真实开发库文件内容未打开，未连接或迁移。D2 等待最终验收。[验证与接续](../features/settings/TASKS.md#2026-11-15-复验)

- **SET-T004 页面接入（2026-11-12）**单测 29/29，类型检查和构建通过，三项退出码为 0。Chromium 模拟 API 的四个页面场景通过，0 失败、0 跳过，涵盖显式保存、刷新重登、账号切换、月历排布和错误处理。正式 E2E 夹具仍为 v4，真实 API 联调未执行，未连接数据库。[验证与接续](../features/settings/TASKS.md#set-t004-settings-交互与-history-排布)

- **SET-T003 前端数据层（2026-11-12）**单测 27/27，失败与跳过均为 0，类型检查和构建通过，三项退出码均为 0。验证了偏好响应校验、同会话 GET 去重、退出及同账号重登、切号时的迟到响应、续期保留以及保存超时后的只读核对。浏览器和真实 API 联调待后续批次，本轮未启动数据库。[验证与接续](../features/settings/TASKS.md#set-t003-请求层与会话状态)

- **D2 后端首批（2026-11-12）**：迁移专项 19/19、Preferences API 9/9、后端全量 124/124，均无失败或跳过且退出码为 0。隔离 v4 → v5 保留八张表的结构、索引和全部记录，包括快照。v3 → v4 → v5 顺序和失败回滚均通过。真实库文件头为 v3，SHA-256 前后一致。真实库未建立 SQLite 连接。[测试与审批](../features/settings/TASKS.md)

- **HIST-T003 前端联调（2026-11-12）**：Node 16/16、类型检查和构建通过；隔离 SQLite v4 的 [History 专项](../../frontend/playwright-report/run-bsifHD/index.html) 7/7、[Chromium 全量](../../frontend/playwright-report/run-ePtBk3/index.html) 78/78，均无失败或跳过。覆盖真实快照保存和重登、409／422、超时查回、500 查询重试、账号隔离、源数据改动和实时历史回归。真实开发库只读确认仍为 v3、无快照表且快速检查通过；前后 SHA-256 不一致，文件最后修改时间早于浏览器测试，差异原因待确认。专项和全量测试各有单独的 v4 文件；详细指纹见[任务台账](../features/history/TASKS.md#hist-t003-前端联调与浏览器验收)。未授权迁移，不启动 D2。

- **D1 后端验证（2026-11-12）**：隔离迁移 14/14、History API 10/10、完整后端 110/110，均无失败或跳过。v3→v4 原七张表结构、索引与记录逐项一致；注入迁移故障后版本仍为 v3，新表不存在，原数据不变。真实开发库只读确认仍为 v3，SHA-256 前后一致，未启动连接该库的新后端。未运行前端或浏览器测试。[接口](../BACKEND_API_CONTRACT.md#history实时聚合与手动快照)

- **真实 v3 环境认证验收（2026-11-12）**：FastAPI 直连和真实 Chromium 经 Vite 代理访问 `/api/health` 均返回 200。现有账号手动登录与重新登录均为 200；刷新通过 `POST /api/auth/refresh` 返回 200，用户与会话不变、Refresh 摘要变更且轮换历史增加。浏览器观察到 `HttpOnly`、`SameSite=Lax`、`Path=/api/auth`，本地 HTTP 的 `Secure=false` 符合开发配置；普通页面脚本无法读取 Cookie，未观察到认证凭证的浏览器存储键。Habits、打卡、Plans、Tasks 的实际 GET 均为 200。退出返回 204 并确认服务端撤销，Cookie 已清除，新标签页恢复及使用原 Refresh Cookie 恢复均为 401；重新登录创建独立会话，退出过的会话仍撤销。
- **验收数据保护与边界**：真实库仍为 v3，前后完整性检查及外键检查通过。五张业务表的全部记录一致：users 2、habits 9、habit_checkins 66、plans 49、tasks 2。认证表由 0 个会话、0 条历史增至 3 个会话（1 个已撤销）和 5 条轮换历史；其中一个未撤销会话来自第一次验收脚本的菜单定位超时，另一个来自最终重新登录。验收未修改业务记录或认证配置。自然等待 Access JWT 过期、用旧 Access JWT 直接请求受保护接口和生产 HTTPS 代理不计入本轮通过；前两项的相应用例已有隔离测试证据。
- **真实库迁移验证（2026-11-12）**：`backend/lifeos.db` 从 v2 升至 v3。迁移前及两份独立验证的 v2 备份，与迁移后原五张表的结构和全部记录一致：users 2、habits 9、habit_checkins 66、plans 49、tasks 2，用户 ID、密码哈希和关联关系保持不变。新增的 `auth_sessions`、`auth_refresh_uses` 均为 0 行，约束和索引符合设计。各库 `integrity_check=ok`、`foreign_key_check` 无违规，迁移 CLI 和 `--check` 均退出 0。
- **迁移备份与校验值**：两份备份均在 `%LOCALAPPDATA%\LifeOS\Backups`：`lifeos-before-v3-20261112-133607-571.sqlite`、`lifeos-before-v3-20261112-133607-571-cli.sqlite`，SHA-256 均为 `97eeb49611dce09e9782883e3229149c1530b70802d5367b56bd8937934919c5`。原库迁移前 SHA-256 为 `2562d3f0af9c194673c1219b5bfb12d730debba519e926337d0e02eb22cc30d3`，迁移后为 `2246fb0ce12e008033f7db852ccd2e65a26b617ff44e48d80ca12b1cd94b6d53`。已验证的 C1.2.1 回退环境保留。
- **此前业务验证**：2026-11-12 核对 P1 回归。隔离后端 80/80、认证专项 40/40（含新增 14 项退出测试），Node 15/15、类型检查和构建通过。真实 Chromium 经 Vite 代理连接 FastAPI 和隔离 SQLite，认证专项 23/23、全量 71/71，均无失败或跳过。当时真实开发库仍为 v2，SHA-256 前后一致。[全量报告](../../frontend/playwright-report/run-4GjsAj/index.html) · [认证专项](../../frontend/playwright-report/run-YEZTAi/index.html) · [退出契约](../BACKEND_API_CONTRACT.md)
- **此前独立验收**：2026-11-11 的 [全量报告](../../frontend/playwright-report/run-HZMqZt/index.html) 和[认证专项](../../frontend/playwright-report/run-SPROpv/index.html) 保留供追溯。
- **V3.0.1 冻结验收**：2026-11-12，T001 单例 1/1、模块 18/18、SQLite 安全专项 16/16、后端全量 96/96（原有 80 项全部通过）；T003 后端日期 2/2、Node 15/15、类型检查与构建通过，[Chromium 专项](../../frontend/playwright-report/run-TsLTkx/index.html) 1/1。正式用例无失败或跳过；故意断言失败及不存在的用例均按预期退出 1，临时资源已清理。原验收发现的 ATTACH 路径已由 SQLite 授权器拦截，安全测试未连接真实库。两道审批、上下文接续、Git 空白及范围核对通过；真实开发库 SHA-256 前后一致，未写入或迁移。冻结仅覆盖上下文和测试机制，不代表 C1.3 业务复验。
- **V3.0.1 初次修复验证**：2026-11-12，按 [Tasks 台账](../features/tasks/TASKS.md)复跑。隔离后端 T001 18/18、T003 日期专项 2/2、单个 API 用例 1/1、全量 80/80；Node 15/15、类型检查和构建通过；[T003 Chromium 专项](../../frontend/playwright-report/run-X0p5UU/index.html) 1/1，均无失败或跳过。直接连接路径检查拒绝真实库路径及临时根目录外的连接，后续独立验收发现 ATTACH 缺口。真实开发库 SHA-256 前后一致，未迁移或写入。文档链接、标题锚点、格式及 Git 空白检查通过；未重新进行人工验收。
- **V3.0 文档验证**：2026-11-12，V3 九份文档的相对链接、标题锚点和格式检查通过。Tasks 的 7 项需求、5 项设计和 4 项历史任务交叉引用通过。三组模拟通过：A 定位日期样式和窄屏用例；B 识别统计变更对 Store、Dashboard、History、API 和测试的影响；C 从[恢复示例](../features/tasks/TASKS.md#恢复中断任务)找回六项接续信息和授权边界。只读核对开发库 `tasks` 表和 v2 版本，主文件哈希前后一致。该轮未运行产品测试、构建、浏览器或迁移。
- **此前文档验证**：V2.1 三组读取模拟、相对链接及锚点检查通过。该轮 Codex CLI 在仓库根和前端子目录均发现项目 Skill。
- **仍需关注**：退出撤销未确认时发起标签页仅在本地退出，并记录诊断，服务端会话可能仍有效。认证会话和幂等载荷已有独立清理命令，真实库尚未执行。生产反向代理、非 Chromium、真机和原生密码提示未验收。创建幂等、偏好回显核对、列表约束、跨午夜及旧偏好状态见[长期问题台账](../audits/FRONTEND_RELIABILITY.md)。
