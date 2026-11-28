# LifeOS V1.0 B1-D｜习惯系统联合验收

执行日期：2026-11-18（Asia/Shanghai）。唯一正式 API 依据是 [后端 API 契约](../BACKEND_API_CONTRACT.md#b1-b-规则统计与关联接口)，历史记录见 [B1 台账](../features/habit-history/TASKS.md)。

## 1. 总体验收结论

### 原始自动化验收

**PARTIAL PASS，批次 1 不关闭。** 服务端规则版本、打卡审计、逐日加权、周目标分段和账号隔离通过。本轮复现 P1：非上海时区浏览器在上海跨日后仍默认查询前一天。计划归档在现行 Plans 契约中没有实现，不能把物理删除验成归档。未发现 P0；未改产品代码。

### 后续产品决议（2026-11-18）

V1.0 采用北京时间（UTC+8，`Asia/Shanghai`）作为唯一业务时区，面向中国时区使用。产品负责人批准延期处理 B1D-001，接受当前使用范围内的限制，该项解除对开发进度的阻塞。P1 记录、失败结果和复现证据原样保留。此次只记录决议，原始自动化结果仍为 **PARTIAL PASS**（联合最终 3/4），无需因 B1D-001 重跑完整 B1-D。[业务时区规则和长期待办](../context/DEVELOPMENT_ROADMAP.md#v10-业务时区)

B1D-003 计划归档仍待确认是否属于批次 1 验收范围。批次 1 保持开放，中国时区范围内的有条件验收尚待确认该独立验收项。

## 2. 核心业务验收表

| 场景 | 结论 | 证据与界限 |
| --- | --- | --- |
| 1. 习惯创建 | PASS（上海默认业务日） | 每日和每周习惯创建后保存名称、备注和首条规则；业务日期为服务端上海当天，创建前分母不变。Dashboard 回归通过；跨时区默认日另见 B1D-001。 |
| 2. 习惯规则修改 | PASS | 默认次日生效；预约与同日期 409；PATCH 只改变未生效规则。旧名称、备注、频率及区间统计不变。 |
| 3. 归档与恢复 | PASS | 归档期规则保持 archived，禁止该期打卡，归档前允许补记；已生效习惯删除返回 409，恢复后可打卡。既有 Chromium 归档和恢复通过。 |
| 4. 打卡与历史补记 | PASS（显式业务日期） | 正常、重复、取消、重复取消、重新完成和归档前补记；拒绝未来、创建前、暂停和归档区间；原始创建时间和业务日期保留。浏览器审计展示通过既有回归；默认业务日风险见 B1D-001。 |
| 5. 每周目标 | PASS | flexible 在周一、周三各一次得到 2/3，周一重复不增加；周四更改目标后 0/2，分段不折算。真实 HTTP 周日与周一验证分别归入两周；Chromium 周进度回归通过。 |
| 6. 每日统计 | PASS（显式业务日期） | 第一日 1/1、第二日 0/4、区间 1/5 = 20%；周习惯和暂停习惯不进入对应日的分母；新增或未来规则不重写旧日分母。无义务时返回 total=0、rate=null。 |
| 7. History | PASS（显式业务日期） | 现有实时月历、详情和历史规则回归；浏览器修改预约并取消实时打卡后，旧 v1 快照的内容在 API 层逐字段不变，页面分别显示旧版冻结阅读与当前规则及取消审计。默认业务日仍受 B1D-001 影响。 |
| 8. Habit–Plan | PARTIAL PASS | 多对多、重复绑定、解除关联、归档习惯保留计划均验证；计划物理删除仅清除链接。计划归档无路由、状态或迁移契约，未验收。 |
| 9. 用户隔离 | PASS | 两个合成账号间详情、规则读取及写入、归档、打卡和关联返回 404；未认证统计返回 401；列表不返回对方打卡，浏览器退出为 204，另一账号随后登录时习惯列表返回空数组。 |

## 3. 前后端真实联调证据

- 真实栈为 Chromium → Vue/Vite 代理 → FastAPI → SQLAlchemy → 独立 SQLite v9。只替换测试时钟及既有套件中非习惯业务的简报夹具；习惯、计划、History、认证请求均走真实 HTTP。
- `POST /api/habits` 201，`POST /api/habits/{id}/rules` 201，同一预约日再次 POST 409，`PATCH /api/habits/{id}/rules/{effective_from}` 200。旧 `GET .../rule?date=2024-12-02` 返回数据与预约前逐字段相同。
- `PUT /api/habits/{id}/checkins/2024-12-02?include_audit=true`：上海 23:59 首次打卡对应 `2024-12-02T15:59:00Z`；次日上海 00:01 取消对应 `2024-12-02T16:01:00Z`。重复请求返回同一审计值；取消时 SQLite 行保留且 completed=0；真正变更才更新 updated_at。整条路径完成后该习惯有 4 条规则和 3 条打卡。
- 周日 `2024-11-17T15:59Z` 已打卡，预打周一为 422；`2024-11-17T16:01Z` 后周一打卡为 200。数据库保留两条业务日期分属 11-17、11-18 的记录；API 每周进度分别以 11-11、11-18 为周首，并各为 1/3。洛杉矶 Chromium 此时默认仍为 11-17。
- 同一 `PUT /api/habits/{id}/plans/{plan_id}` 两次均 204，库里只有一条绑定；`DELETE /api/plans/{id}` 204 后关联列表为空，习惯仍 200，规则与打卡逐字段未变。

## 4. 浏览器验收结果

- [现有 Chromium 关键回归](../../frontend/playwright-report/run-b1d-UexkTB/index.html)：101/101。
- [联合最终 Chromium 报告](../../frontend/playwright-report/run-b1d-OXydSk/index.html)：3/4，唯一失败为 B1D-001。预约 PATCH、解除关联、打卡取消、History 与切号用例无意外 HTTP 错误或 JS 运行时错误；匿名打开登录页时 Refresh 401 符合现有契约。
- [联合首次 Chromium 报告](../../frontend/playwright-report/run-b1d-RUDe0u/index.html)：真实 HTTP、性能通过；快照确认已渲染，首次脚本用 Escape 未关闭弹窗而超时；另有跨午夜真实失败。首次报告保留，复跑改由弹窗提供的按钮关闭，未改业务断言。
- 关键截图：[旧 v1 冻结快照](../../frontend/playwright-report/run-b1d-OXydSk/data/ee90739f85f3010c0dc54b043982f04268f1e1e5.png) · [实时记录与审计](../../frontend/playwright-report/run-b1d-OXydSk/data/a1b020df6a777d7168239a477cb19bef3c6522cb.png) · [跨午夜默认日期错误](../../frontend/playwright-report/run-b1d-OXydSk/data/d196e9357ead29f9554a2b08e2e6e0d636b0a35a.png)。实际网络、SQL 行和错误跟踪随各用例的 Playwright 附件保存。本轮没有人工操作真实环境。

## 5. 数据库一致性

原夹具以独占方式创建 `.e2e/run-b1d-*/lifeos-e2e.sqlite`，拒绝仓库正式库及软/硬链接；启动前用现有 `database_safety check` 以及头部验证检查 v9、`0x4C4F4532`、`integrity_check=ok`、外键违规 0。后端进程先禁用 dotenv，数据库安全兜底为内存库，实际应用启动前其 engine 路径必须等于通过验证的隔离文件；Vite 禁用自动加载 dotenv，启动器拒绝前端候选 dotenv 文件。

| 检查点 | habits | habit_rule_versions | habit_checkins | habit_plan_links | plans | history_snapshots |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 现有套件结束（独立只读复查） | 3 | 3 | 35 | 0 | 33 | 0 |
| 联合首轮和最终轮分别结束（独立只读复查，值相同） | 4 | 5 | 37 | 0 | 33 | 0 |
| 性能测量（该用例中） | 27 | 27 | 35 | 0 | 153 | 0 |

夹具在用例之间重置合成数据，各检查点不可累加；快照和关联的中间状态保存在用例附件。未打开真实开发库或人工验收库。

## 6. 本轮实际测试统计

| 检查 | 数量 | 通过 | 失败 | 跳过 | 退出 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 后端隔离专项（Habit 历史、API、数据库约束、History 快照、迁移及数据安全） | 68 | 68 | 0 | 0 | 0 |
| 后端隔离全量 | 210 | 210 | 0 | 0 | 0 |
| 前端 Node | 52 | 52 | 0 | 0 | 0 |
| TypeScript 检查 | 1 命令 | 通过 | 0 | 0 | 0 |
| 前端生产构建 | 1 命令 | 通过 | 0 | 0 | 0 |
| Chromium 现有关键回归 | 101 | 101 | 0 | 0 | 0 |
| Chromium 新增联合（首轮） | 4 | 2 | 2 | 0 | 1 |
| Chromium 新增联合（最终） | 4 | 3 | 1 | 0 | 1 |
| 长驻隔离库只读复查（现有、首轮、最终） | 3 | 3 | 0 | 0 | 0 |

命令（从对应目录运行；后端运行器使用 `PYTHON_DOTENV_DISABLED=1` 和独立的运行器夹具）：

```powershell
# backend
.\.venv\Scripts\python.exe -B -u tests/run_isolated.py tests.test_habit_history tests.test_habit_api tests.test_habit_database tests.test_history_snapshot_api tests.test_migrations tests.test_database_safety
.\.venv\Scripts\python.exe -B -u tests/run_isolated.py
# frontend
npm test
npm run type-check
npm run build
node tests/e2e/fixtures/b1d_run.mjs habits.spec.ts history.spec.ts workspace.spec.ts desktop-ui-round1.spec.ts reliability-round1.spec.ts create-idempotency.spec.ts write-recovery.spec.ts login.spec.ts
node tests/e2e/fixtures/b1d_run.mjs habit-history-joint.spec.ts
# 单独的库核验（由隔离启动器与退出后检查执行，不接收正式库路径）
# backend: python -B -m scripts.database_safety check --database <该次隔离库> --version 9
```

## 7. 性能观察

性能用例（单机，1440×900，真实 API，两次样本）。History 打开当天详情至渲染合成习惯首轮 **1,468 ms**、最终轮 **1,128 ms**。两轮都是 27 个候选各发一次 `GET /api/habits/{id}/rule`，27 次 HTTP、108 条 SQL（每次 4 条，含认证）；单请求服务端最终轮 61.14–145.94 ms，首轮 53.90–173.11 ms。确认是随候选数增长的请求扇出，同时导致重复认证、归属和规则读取。位置：[习惯 Store](../../frontend/src/stores/habits.ts#L101)、[规则路由](../../backend/app/routers/habits.py#L115)。建议另行设计按日期的批量规则／审计投影，继续验证账号边界。

习惯管理加载了全部 **153** 个本账号计划；两轮均只发 1 次 `GET /api/plans?start_date=0001-01-01&end_date=9999-12-31`，3 条 SQL，服务端首轮 66.91 ms、最终轮 56.74 ms；从打开弹窗至选择项齐全约 990／1,021 ms。未发现按计划逐条查询，但流量与渲染随历史计划数量增长。位置：[计划目录加载](../../frontend/src/stores/habits.ts#L125)、[Plans GET](../../backend/app/routers/plans.py#L31)。建议有实际数据量压力后再评估搜索和分页。这不是生产延迟或性能上限。

## 8. 缺陷清单

| 编号 | 级别 | 性质与复现 | 建议 |
| --- | --- | --- | --- |
| B1D-001 | P1 | 已复现，前端。将测试设备时区设为 America/Los_Angeles，在上海周日 23:59 登录，推进到周一 00:01 后刷新 Dashboard。API 已接受周一并保留正确打卡，UI 默认仍是周日。Habits、Dashboard、History 的工作日期受此影响，默认操作可能记录到错误业务日。来源：[app Store](../../frontend/src/stores/app.ts#L17)、[本地日期工具](../../frontend/src/utils/date.ts#L15)。 | 单独授权后统一默认日期、回到今天、今日标记的上海口径；保留用户明确选择的历史日期。复验时区、午夜和周日→周一。 |
| B1D-002 | P2 | 已量测，跨层。History 真实详情逐条请求 27 个候选规则（108 条 SQL）。 | 用一次批量读替代扇出，保留版本、审计和所有权边界；列为性能待办。 |
| B1D-003 | P2（验收缺口） | 由契约及源码确认。计划没有归档状态或操作；现有 [DELETE 路由](../../backend/app/routers/plans.py#L80)是物理删除。物理删除链路已真实验证，不等同于计划归档。 | 产品明确该条移出本批次或单独定义归档语义、关联保持规则和验收。 |
| B1D-004 | P3 | 已量测，习惯管理读取所有日期的计划目录。一个 HTTP，非 N+1；本轮规模可用。 | 保留待办，实测更大数据量后再安排有限查询。 |

**B1D-001 当前状态**为 P1、已复现、未修复，产品负责人已批准延期。规划支持海外用户、多时区设备或云端跨时区使用时，重新安排统一修复及针对性验证。[长期待办](../context/DEVELOPMENT_ROADMAP.md#v10-业务时区)

## 9. Git 工作区

基线分支 `feature/auth`，HEAD `e9c37648704b1e085af1486eb36bf8e4793c26fe`，暂存区为空，既有 70 个未暂存修改和 161 个未跟踪路径。新增验收配置、4 个夹具／启动文件、1 个联合用例及本报告；仅按需更新现有 B1 台账和项目上下文。没有暂存、提交、切换分支或修改业务、正式 API 契约和简报。所有运行报告及 SQLite 夹具保留在忽略目录。

- 新增：[Playwright 配置](../../frontend/playwright.b1d.config.ts)、[启动器](../../frontend/tests/e2e/fixtures/b1d_run.mjs)、[Vite 夹具](../../frontend/tests/e2e/fixtures/b1d_vite.mjs)、[FastAPI 夹具](../../frontend/tests/e2e/fixtures/b1d_server.py)、[数据库检查和种子](../../frontend/tests/e2e/fixtures/b1d_database.py)、[联合用例](../../frontend/tests/e2e/functional/habit-history-joint.spec.ts)及本报告。
- 更新：[B1 台账](../features/habit-history/TASKS.md)、[项目状态](../context/PROJECT_STATUS.md)、[路线图](../context/DEVELOPMENT_ROADMAP.md)、[索引](../context/CONTEXT_INDEX.md)。

## 10. 下一阶段建议

原始验收建议为先审阅结论，再单独授权修复 B1D-001 并复验，同时确认 B1D-003 的范围。

根据后续产品决议，当前接续点是人工审阅并确认计划归档是否属于批次 1 验收范围。B1D-001 留待后续跨时区支持，V1.0 批次 2 尚未开始。真实数据库迁移、真实账号联调和人工验收仍需各自授权。
