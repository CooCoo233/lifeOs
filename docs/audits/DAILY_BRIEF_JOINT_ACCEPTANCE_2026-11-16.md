# Daily Brief T004 前后端联合验收 · 2026-11-16

本轮只验收 T004：真实 FastAPI、Vite、Chromium 和独立 SQLite，外部内容供应仅使用 Fake Provider。T002／T003 的验证是基线，不计入下面的本轮结果。

**结论：T004 本地隔离联合验收通过。** 确认同源代理、会话续期和撤销、GET 三态、手动采集及未知结果恢复、双账号共享和 Dashboard 联动。未发现新的 P0–P3 产品缺陷。

## 环境与保护

- Git：`feature/auth`，HEAD `e9c37648704b1e085af1486eb36bf8e4793c26fe`；基线暂存区为空、55 个未暂存的已跟踪路径、132 个未跟踪文件。原有改动保留。测试启动前检查回环监听；未复用或操作用户的 8000／5173。官方 E2E 使用 Vite **4179** → FastAPI **8079**，补充探针使用 Vite **4183** → FastAPI **8083**，均为 `127.0.0.1`。
- 迁移器与夹具均要求 SQLite v7。运行器只在独有测试目录创建库。验证解析后路径、文件链接数为 1、SQLite 文件头及 PRAGMA 的版本与 `application_id=0x4C4F4532`；后端进程的 `DATABASE_URL` 和实际主库一致。浏览器只访问 Vite 同源 `/api`，健康检查必须经代理返回 200。补充探针重启服务时仍核对同一测试库。
- 真实开发库仅用文件系统观察元数据：启动前及全部测试服务关闭后均为 118,784 字节、UTC 修改时间 `2026-11-15T11:31:26.4548389Z`（北京时间 19:31:26）。最后正式记录为 v5；本轮未打开、读取内容、连接、复制或迁移。未使用持久化人工验收库或真实账号。测试四个端口均已释放。
- 仅对隔离进程设置测试环境、随机签名密钥、测试账号及受信 Origin。使用已有 [后端隔离运行器](../../backend/tests/run_isolated.py)、[E2E 运行器](../../frontend/tests/e2e/fixtures/run.mjs)、[数据库夹具](../../frontend/tests/e2e/fixtures/database.py) 与 [后端 Fake Provider](../../backend/tests/test_daily_brief.py)。未接入 GLM、GNews、正式知识源或 Windows 调度。

## 联合场景与检查项

| 场景 | 核对内容 |
| --- | --- |
| 认证与同源 | 游客访问 Dashboard 跳转登录，未授权 GET／POST 401；前端经 Vite 登录、进入 Dashboard，并以 Bearer 读取简报。开发 Cookie 为 host-only、HttpOnly、SameSite=Lax、Path=/api/auth；生产 Secure／HTTPS 不在本轮。测试 Access Token 实际有效期为 1 分钟，等待到期后旧 JWT 返回 401；浏览器随后只发 1 次 Cookie 续期与 1 次简报 GET（均 200，无额外 POST）。服务端退出 204 后旧凭证 401，重登恢复。专项也验证 Bearer challenge 后丢弃账号切换前的旧响应。 |
| GET pending | Fake 时钟模拟上海 06:00 前，真实 GET 返回 pending，本地笑话标识为「本地备用」。刷新重新 GET，观察期间未自动轮询或 POST；调用前后两张简报表为空。另在真实采集占有租约期间观察 pending。 |
| GET unavailable | 未采集时显示重试；Fake Provider 失败后真实 POST 返回 200 unavailable，页面显示本地笑话和当日次数用完，没有伪造新闻。刷新未 POST；失败行无子条目。 |
| GET ready | 真实 HTTP 与数据库对照 4 条的 ID、分类、顺序、标题、摘要、正文、来源、原文链接和时间；Chromium 默认 2 条，多余条目展开／收起，最多展开一张。浏览器刷新后仍一致。原文新标签页以路由拦截提供测试页面，并验证 `window.opener` 为 null；未访问实际外部来源。 |
| POST 手动采集 | 浏览器快速双击只发 1 次 POST，请求挂起时按钮加载且禁用。另一账号并发请求收到真实 202 pending，未另起采集；持有者随后收到 200 ready，已发布后再次 POST 回放相同内容。专项分别验证浏览器对 202、200 ready／unavailable、POST 超时及挑战的呈现。 |
| 已提交但响应丢失 | 用 Chromium 拦截转发到真实 Vite／FastAPI，服务器返回并提交 ready 后才断开浏览器响应。前端显示「无法确认采集结果」，不自动重发；「刷新简报」恰好 1 次 GET，找回原记录和条目。库中只有一次手动占位，Fake 生成日志当天一次。 |
| 双账号 | 不同浏览器 Context、不同测试账号；A 启动，B 读取 pending，发布后 A／B 的条目和 ID 一致。后端同日期唯一，无按账号复制。专项中注入迟到的旧账号数据，切号后 UI 仍只显示当前 GET 的结果。补充探针核对退出 A 后独立的 B 仍可读取。 |
| 异常与恢复 | 实际关闭本轮 FastAPI，Vite 到上游返回错误；已有浏览器会话中的 Dashboard 仍能显示统计及本地笑话。用同一隔离库重启并手动刷新，恢复原 ready。补充验证真实 Chromium 离线、注入 500／503 及恢复；专项验证畸形 JSON、非法 ready 字段、GET 超时与 POST 超时拒绝写入错误内容。浏览器注入结束后移除／耗尽匹配规则并走真实正常流。 |
| Dashboard | 1280×800、1440×900、1920×1080 的 ready、pending、unavailable 均检查无横向溢出；已有统计保持可用，工作区正常。真实浏览器检查习惯、计划、任务统计、History 入口与回到 Dashboard；全量验证现有 History 实时数据链路。7 张视觉图只生成候选，未批准或更新基准。 |

## 数据库变化与验收门禁

补充探针从 `daily_briefs=0 / daily_brief_items=0` 开始，使用受控上海日期。专项和补充探针在测试实例结束后再用只读连接检查；全量库单独复核。

| 上海测试日期 | 变化原因 | 主记录 | 条目 | 手动／定时 |
| --- | --- | --- | ---: | --- |
| 11-16，06:00 前 | pending 与刷新均只读 | 无 | 0 | 0／0 |
| 11-16，06:00 后 | Fake 失败并用完当天手动名额 | 1 条 failed | 0 | 1／0 |
| 11-17 | 可控租约并发；第二个请求 202；随后第一请求发布 | 1 条 published | 4 | 1／0 |
| 11-18 | 真实 POST 已提交，浏览器响应丢失；GET 找回，停服和重启后仍是原内容 | 1 条 published | 4 | 1／0 |

官方专项和全量固定场景仅包括前两天，各为 2 条主记录、4 条明细。补充探针最终 3 条主记录、8 条明细。数据库校验按日期核对行数、每行尝试占位、条目归属、清空的执行令牌／租约、无重复发布和无孤立明细。后端专项另验证定时和手动各一个名额、已发布不可更新、写入中间失败完整回滚、进程重启的租约恢复。服务关闭后的 5 个 E2E 库均为 v7、标记相符、`integrity_check=ok`、外键违规 0。[只读复核日志](../../frontend/.e2e/t004-6135f/database-final.log)

## 本轮命令与结果

| 从相应目录执行 | 通过／失败／跳过 | 退出码 | 数据库／证据 |
| --- | --- | ---: | --- |
| backend：`& .\.venv\Scripts\python.exe -B -u tests/run_isolated.py tests.test_daily_brief` | 15／0／0 | 0 | `%TEMP%/lifeos-unittest-5tn503ru/default.sqlite`，[日志](../../frontend/.e2e/t004-6135f/backend-special.log) |
| backend：`& .\.venv\Scripts\python.exe -B -u tests/run_isolated.py` | 162／0／0 | 0 | `%TEMP%/lifeos-unittest-oopobmxb/default.sqlite`，[日志](../../frontend/.e2e/t004-6135f/backend-back.log) |
| frontend：`npm test` | 48／0／0 | 0 | Node 单元测试，不连接数据库 |
| frontend：`npm run type-check` | 通过，不按测试项计 | 0 | 不连接数据库 |
| frontend：`npm run build` | 通过，不按测试项计 | 0 | 不连接数据库 |
| frontend：`npm run test:e2e -- daily-brief.spec.ts` | 13／0／0 | 0 | `frontend/.e2e/run-8YBUw8/lifeos-e2e.sqlite`，[Chromium 专项报告](../../frontend/playwright-report/run-8YBUw8/index.html) |
| frontend：`npm run test:e2e` | 131／0／0 | 0 | `frontend/.e2e/run-4jLyI1/lifeos-e2e.sqlite`，1 worker，9.8 分钟，[Chromium 全量报告](../../frontend/playwright-report/run-4jLyI1/index.html) |
| frontend：`node .e2e/t004-6135f/probe.mjs` | 6／0／0 | 0 | `frontend/.e2e/run-t004-QvWCDS/lifeos-e2e.sqlite`，[最终探针日志](../../frontend/.e2e/t004-6135f/probe-final.log) |

后端和浏览器运行设置 `PYTHONUTF8=1`；官方 Chromium 命令另使用 `DEBUG=pw:webserver` 记录启动门禁。以上所有有数据库的运行使用 v7、`0x4C4F4532`。后端临时目录由项目运行器管理；报告与补充探针放在既有忽略目录。控制实验只对新建测试资源启停和注入。

### 初轮失败与复验

- 后端初次在默认沙箱通过路径／v7 标记校验，但两次 TestClient 分别停在首个或第二个用例。主动中断，退出 1；专项中断前 0 项已通过、全量 1 项已通过，无已判定失败或跳过，其余未执行／未完成。放开所需本机通信后，原断言与业务代码未变，两组分别 15/15、162/162。
- 独立补充探针[首轮](../../frontend/.e2e/t004-6135f/probe-first.log)，`run-t004-XfLIn4`：5／1／0，退出 1。认证末段遇到预期 401 但收到 200；脚本以页面跳转代替服务端撤销确认，未排除异步退出竞争。[Auth Store](../../frontend/src/stores/auth.ts#L205)会先清本地会话，再请求服务端撤销。最终以真实 logout 204 为界复查，旧 JWT 401；未发现退出确认后凭证仍有效。
- [第一次复验](../../frontend/.e2e/t004-6135f/probe-recheck.log)，`run-t004-ylpwR9`：首组导航等待 30 秒超时，0／1／0，剩余 5 组未运行，退出 1。FastAPI 健康但未进入业务流程；最终轮给测试 Vite 分配独立缓存并调整浏览器导航等待，仍复用项目代理配置，6／0／0、退出 0。前两轮留存日志与数据库；测试探针改动未进入业务代码。

## 问题、范围与交付边界

- **P0、P1、P2、P3：未发现本轮新增的产品问题。** 首轮中断和探针失败是执行环境或探针观察边界问题，原证据保留。历史问题不改级别。
- 本地同源验证不代表正式反向代理、HTTPS 生产 Cookie、外部供方或长期调度验收。未启用 T005／T006，未迁移真实库，未办理独立用户人工确认。
- 交付仅为本报告和 [Daily Brief 台账](../features/daily-brief/TASKS.md)、[项目状态](../context/PROJECT_STATUS.md)、[路线图](../context/DEVELOPMENT_ROADMAP.md)、[上下文索引](../context/CONTEXT_INDEX.md)。需求、设计和 API 契约无变更；无业务代码、数据库结构、视觉基准或 Git 暂存改动。
