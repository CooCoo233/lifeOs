# LifeOS 前后端联合回归与系统验收

日期：2026-11-16（Asia/Shanghai）。本轮仅验证当前工作区，涵盖正式 API、核心业务、账号隔离、持久化、创建幂等及 SYS-001、SYS-002。历史证据保留在 [REL-004 台账](../features/create-idempotency/TASKS.md)、[SYS-001 台账](../features/write-recovery/TASKS.md#sys-001-待恢复创建与已有记录写操作解耦)和 [SYS-002 审计](SYSTEM_ROBUSTNESS_POST_REL004.md)。

**结论：联合自动化回归通过，具备在隔离 SQLite v6 环境开展统一人工验收的条件。** 未发现新的 P0、P1 或 P2。人工验收未执行；真实库迁移、正式环境启用仍需单独授权。

## 验收基线与隔离

- 分支 `feature/auth`，HEAD `e9c37648704b1e085af1486eb36bf8e4793c26fe`。开工时暂存区为空，51 个已跟踪文件有未暂存修改，110 个未跟踪文件（目录展开后）。结论适用于当前工作区；单独检出 HEAD 不能复现。
- 后端包版本 0.1.0（Python 3.11.9、FastAPI 0.141.1、SQLAlchemy 2.0.52、Uvicorn 0.52.4、SQLite 3.45.1）；前端包版本 0.0.0（Node 22.11.0、npm 10.9.0、Vite 5.4.21、Playwright 1.65.0 Chromium）。当前应用启动严格要求 SQLite `user_version=6`。真实开发库最后正式记录为 v5；本轮未打开、读取、连接、写入、替换、恢复或迁移该文件，也未检查历史日志。
- [后端隔离运行器](../../backend/tests/run_isolated.py)在导入应用前设置临时 `DATABASE_URL`，限制 SQLite 文件位置并拒绝 ATTACH；证实实际打开的是临时 `default.sqlite`，版本 6、测试标记 `0x4C4F4532`。迁移用例需要的旧版本文件和既有内存用例都留在隔离边界内。
- [Chromium 隔离方式](../../frontend/docs/E2E_TESTING.md)：每轮独占新文件 `frontend/.e2e/run-*/lifeos-e2e.sqlite`。夹具拒绝链接，覆盖 `DATABASE_URL` 后才导入后端，启动时核验引擎路径、`user_version=6` 和 `application_id=0x4C4F4532`，预置两套临时账号。Chromium 单 worker 经 Vite 4179 走真实 HTTP 到 FastAPI 8079；两端均为回环地址，未复用或终止用户服务。
- Auth、Habits、Plans、Tasks、Dashboard 实时统计、History 快照、Settings 持久化、REL-004 及两项 SYS 修复均已实现。历史上 Tasks C1、登录 C1.2.1 已验收；C1.3 会话、D1/D2、REL-004 和近期修复仍待统一人工验收。快照自动生成、编辑、删除未实现，属于当前契约范围外；生产验证与视觉基准批准也未完成。

## 本轮执行记录

下表只列本轮命令。定向与全量有重叠，不累计为唯一用例数量。

| 目录 | 命令 | 通过／失败／跳过 | 退出码与证据 |
| --- | --- | --- | --- |
| `backend/` | `./.venv/Scripts/python.exe -B tests/run_isolated.py` | 145／0／0 | 0；无预期失败，含迁移、Auth、各业务 API、幂等和 SYS-002 |
| `frontend/` | `npm test` | 48／0／0 | 0；无取消或待办 |
| `frontend/` | `npm run type-check` | 通过 | 0 |
| `frontend/` | `npm run build` | 通过 | 0；Vite 生产构建 |
| `frontend/` | `npm run test:e2e -- smoke/login.spec.ts functional/desktop-ui-round1.spec.ts functional/history.spec.ts functional/settings.spec.ts functional/reliability-round1.spec.ts functional/create-idempotency.spec.ts functional/write-recovery.spec.ts` | 67／0／0 | 0；[初轮定向报告](../../frontend/playwright-report/run-EWsbkQ/index.html) |
| `frontend/` | `node tests/e2e/fixtures/run.mjs --grep '桌面 UI 首轮修正\|浏览器收到安全的 500'` | 1／3／0 | 1；[补充定向首跑](../../frontend/playwright-report/run-xh8sjo/index.html)。真实 500 场景通过；三个视口的同一新增动作误用 Escape 关闭内嵌习惯表单。脚本改用已有「取消」按钮，保留表单关闭的断言及原有用例；未改产品代码。 |
| `frontend/` | 同上，修正补充断言后复验 | 4／0／0 | 0；[桌面与受控 500](../../frontend/playwright-report/run-Hqlw7q/index.html) |
| `frontend/` | `npm run test:e2e` | 118／0／0 | 0；[完整 Chromium 报告](../../frontend/playwright-report/run-z7EpJq/index.html)，含 7 个仅生成候选的视觉用例 |

已只读复核 `run-EWsbkQ`、`run-Hqlw7q`、`run-z7EpJq` 三个隔离文件的 SQLite 文件头，均为 v6、标记 `0x4C4F4532`。补充定向首跑 `run-xh8sjo` 已通过相同启动门禁，失败后运行器按原行为清理该轮临时库，保留其报告和失败产物。

## 真实 HTTP 覆盖

| 场景 | 对照与证据 |
| --- | --- |
| A · Auth | [浏览器登录](../../frontend/tests/e2e/smoke/login.spec.ts)与后端 Auth 测试：当前账号、刷新恢复、Cookie 轮换、过期 Bearer 续期、并发刷新、退出撤销和受保护路由。 |
| B · Habits | [习惯业务](../../frontend/tests/e2e/functional/habits.spec.ts)与 [创建与刷新](../../frontend/tests/e2e/functional/create-idempotency.spec.ts)：新增、修改、打卡、取消打卡、删除和刷新读回；后端验证日期范围、唯一打卡和所有权。 |
| C · Plans | [计划业务](../../frontend/tests/e2e/functional/plans.spec.ts)：新增、编辑、完成、刷新、日期归属和删除。 |
| D · Tasks | [工作台任务](../../frontend/tests/e2e/functional/workspace.spec.ts)：真实 POST、PATCH、DELETE 和直接服务端 GET、刷新读回及刷新确认删除；[恢复专项](../../frontend/tests/e2e/functional/write-recovery.spec.ts)关联完成操作与核对。 |
| E · Dashboard／History | [History 专项](../../frontend/tests/e2e/functional/history.spec.ts)和恢复专项：源数据变化后 Dashboard 和 History 实时统计更新，冻结快照保持保存时内容；覆盖账号隔离、同日 409、空快照与未来日期限制。实时统计复用源资源，无单独统计 HTTP 接口。 |
| F · Settings | [Settings 专项](../../frontend/tests/e2e/functional/settings.spec.ts)：默认周一且不预建偏好行，显式保存周日，核对数据库行、History 表头及月首占位，刷新及重登后保持。 |
| G · 恢复及 SYS-001 | 创建专项及恢复专项：已提交后响应丢失，以及第一次请求尚未到达、GET 404 或列表暂空、同键重试后原请求迟到；只生成一条记录。待确认创建独立于已有记录的打卡、完成、编辑、删除；冲突 409、到期 410、续期复用同键、并发回放和无键客户端兼容纳入验证。 |
| H · 多账号／多标签页 | [跨标签页回归](../../frontend/tests/e2e/functional/reliability-round1.spec.ts)、登录和各业务专项：同账号同步失效后重读，不同账号数据隔离，旧账号的迟到 GET/PATCH/POST 或退出不覆盖新账号。 |
| SYS-002 | [后端 7 项存储故障用例](../../backend/tests/test_database_log_security.py)验证日志及客户端响应不泄露密码、哈希、绑定值、原始异常链；浏览器用真实 FastAPI 写入失败验证受控 500、无原始异常提示、业务行回滚与原键可重试。 |

对应前端 [路由常量](../../frontend/src/config/api.ts)、[请求层校验](../../frontend/src/utils/apiClient.ts)与后端 [路由汇总](../../backend/app/routers/api.py)。已测的正式 API 方法、路径、状态码和响应字段未观察到运行时偏差。正常链路不替换服务端，定向故障场景才延迟、中断或替换个别响应，再用真实读请求核对。

## Windows 桌面 Chromium

[桌面用例](../../frontend/tests/e2e/functional/desktop-ui-round1.spec.ts)逐一跑过 1280×800、1440×900 和 1920×1080。六个页面均验证页面切换、内容就绪及文档和主容器无横向溢出。加载失败与恢复提示单独由业务定向用例覆盖，没有在每个视口重复注入全部故障。

| 页面 | 三个视口均通过的检查 |
| --- | --- |
| Dashboard | 当日及前一日统计（43% 和 25%）、日期与标题变化、返回今天。 |
| Habits | 固定习惯和打卡状态、打开表单、输入、取消后关闭。 |
| Plans | 跨日草稿保留，表单显示目标日期，真实 201 写到所选日。 |
| Tasks | 真实空列表、打开表单、输入、取消后关闭；非空和 CRUD 由工作台用例覆盖。 |
| History | 月历 43%、摘要、跨月与选日，详情弹窗可用 Escape 关闭。 |
| Settings | 默认周一、偏好已加载；退出确认弹窗可以关闭并恢复焦点。 |

补充复验输出 21 张 PNG，已检查文件尺寸，并抽查 1280×800 的六页、1440×900 的 History 及 1920×1080 的 Plans 截图。[桌面截图目录](../../frontend/test-results/run-Hqlw7q/)随本地测试产物保留。截图证据不等同设计人工验收。

## 待处理与范围外

- 暂无新的 P0、P1 或 P2 证据。历史 REL-005～REL-008（P2）和 REL-009（P3）继续暂缓，见 [前端可靠性台账](FRONTEND_RELIABILITY.md)。没有为这些条目重跑专门的历史探针。
- **ACC-001 · P3 · 文档状态过时。** 阅读 [API 契约第 2 节](../BACKEND_API_CONTRACT.md#2-api-总表)与第 4 节会看到 Settings 仍被写为待接入；[交接入口](../context/CODEX_HANDOFF.md)仍保留 v3 启动／v2 真实库的早期描述。实际 [Settings 路由](../../backend/app/routers/preferences.py)已经由前端调用，本轮浏览器验证了保存与刷新的持久性；当前应用启动门槛见契约第 5 节（v6）。影响为接手时误判交付状态或版本，不影响运行中的接口。建议独立整理旧摘要和交接入口；本轮不改正式契约或历史交接页。
- [D1 台账](../features/history/TASKS.md#hist-t003-前端联调与浏览器验收)保留了早期真实 v3 开发库哈希不一致的历史证据；本轮未接触真实库，不对其原因或现在的数据状态作结论。
- SYS-001 保留原设计边界：列表空不能证明未知创建失败，原请求数据无法重输时应保留待确认意图。恢复标识只在原标签页的会话存储中保存，不保证关闭标签页后恢复。
- 人工验收、Figma 对照、批准视觉基准、真实库升级及数据核对、正式部署／HTTPS／同源代理与外部日志采集均未执行。全量套件原有的小视口冒烟通过，手机和平板未人工验收。测试未覆盖 Firefox 或 WebKit。

## 修改范围

- 只补齐两个现有 E2E 用例文件：[桌面矩阵](../../frontend/tests/e2e/functional/desktop-ui-round1.spec.ts)检查缺少的页面；[幂等回滚](../../frontend/tests/e2e/functional/create-idempotency.spec.ts)将真实存储失败接到浏览器，验证安全提示。未变更业务代码、UI、迁移、依赖或正式契约。
- 新增本记录，并更新 [项目状态](../context/PROJECT_STATUS.md)、[路线图](../context/DEVELOPMENT_ROADMAP.md)、[上下文索引](../context/CONTEXT_INDEX.md)。未覆盖历史测试证据。收尾分支、HEAD 和空暂存区均保持；51 个已有未暂存文件、110 个已有未跟踪路径保留，另新增本记录。无 Git 提交。
