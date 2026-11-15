# LifeOS 项目状态

核对日期：**2026-11-12（Asia/Shanghai）**。本页维护唯一当前状态。[正式接手入口](CODEX_HANDOFF.md)

- **当前阶段**：D1 History 快照前后端已实现，待最终验收。Context Engineering V3.0.1 已按 A 结论冻结。C1.3 退出撤销 P1 已修复，独立复验结论为 B（有条件通过）；本地 FastAPI、Vite 和真实 v3 库的认证验收见下方记录。[Tasks 台账](../features/tasks/TASKS.md)
- **技术基线**：Vue 3、TypeScript、Vite、Pinia、Ant Design Vue，Python 3.11+、FastAPI、SQLAlchemy、SQLite 和 Playwright。浏览器使用内存 Access JWT 加 HttpOnly Refresh Cookie。当前 D2 后端启动要求 v5，真实开发库仍为 v3。[迁移契约](../BACKEND_API_CONTRACT.md#当前版本与部署顺序)
- **已交付**：Auth、Habits、Plans、Tasks、History 快照和 Settings 偏好已接真实 API（23 条已验证业务路由）。Tasks C1 已人工验收，登录修复 C1.2.1 已验收。Dashboard／History 实时聚合，冻结快照单独查看。账号周起始偏好已通过隔离 v5 持久化与 History 联动验证。
- **D1 当前进度**：HIST-T001／T002 后端已实现并通过隔离测试；HIST-T003 前端已接入，真实开发库仍未升级。[需求](../features/history/REQUIREMENTS.md) · [设计](../features/history/DESIGN.md) · [任务台账](../features/history/TASKS.md)
- **D2 当前进度**为 SET-T001 至 SET-T005 已通过隔离验证，等待最终验收。[正式契约](../BACKEND_API_CONTRACT.md#settings用户偏好) · [实施台账](../features/settings/TASKS.md)
- **下一项已批准的业务工作**为无。D1／D2 最终验收、真实库升级、生产代理验证和视觉基准仍待单独确认。[路线图](DEVELOPMENT_ROADMAP.md)

## 验证与已知缺口

- **SET-T005 真实联调（2026-11-12）** Node 29/29，类型检查及构建通过。Windows Chromium 经 Vite 连接真实 FastAPI，[Settings 与 History 专项](../../frontend/playwright-report/run-A4pSxv/index.html) 13/13，[完整 E2E](../../frontend/playwright-report/run-y7lo2Q/index.html) 84/84，均无失败或跳过，退出码 0。两轮独占隔离库均为 SQLite v5，核对默认 GET 不建行、写入持久化、账号隔离和异常核对。真实开发库只读取文件字节，版本前后均为 v3，SHA-256 均为 `74fc5aebd7dfb3b13aae8e11c09ad200aa9d22e39fc6ea1510c424c363ac67bc`。[验证与接续](../features/settings/TASKS.md#set-t005-跨页联调与回归验收)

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
- **仍需关注**：退出撤销未确认时发起标签页仅在本地退出，并记录诊断；服务端会话可能仍有效。普通续期失败可能留下失效 Cookie。会话历史缺定期清理，生产反向代理、非 Chromium、真机和原生密码提示未验收。Habits／Plans 响应校验、缓存和写入重试策略仍有改进空间。
