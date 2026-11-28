# 业务写入响应校验与恢复台账

## SYS-001 待恢复创建与已有记录写操作解耦

- **状态：已验证，等待统一验收。** 2026-11-16 用户消息《LifeOS SYS-001：待恢复创建与已有记录写操作解耦》明确批准需求、局部实现和隔离 v6 验证；只修 SYS-001，沿用 REL-004，不触碰后端、正式契约与真实库。
- **根因与边界：** 创建与已有记录共用恢复状态，刷新后缺少原表单时无法退出该状态，即使列表正常也无法操作已有记录。[原始审查与复现](../../audits/SYSTEM_ROBUSTNESS_POST_REL004.md#sys-001一个无法恢复的创建草稿会锁住同模块的其他写入)；[锁与核对设计](DESIGN.md#write-d002-会话锁和读回r002r003)；[REL-004 客户端约定](../create-idempotency/DESIGN.md#rel-004-d004-客户端与上线顺序)。
- **实现：** `frontend/src/stores/{sessionWriteLock,habits,plans,tasks}.ts` 分离恢复状态与列表操作门槛；`frontend/src/views/{Habits,Plans,Tasks}View.vue`、`frontend/src/components/{common/WriteRecoveryNotice,habits/HabitFormCard,plans/PlanFormCard,tasks/TaskFormCard}.vue` 提供明确恢复入口和状态，不保存原表单。检查失败或一次 `404` 不产生新键；已登记键到期仍按 REL-004 的 `410` 流程。Dashboard／History 的统计保护、会话代次及跨标签页失效机制沿用原逻辑。
- **验证入口：** [Store 与续期断言](../../../frontend/tests/workspace.test.mjs)、[三模块真实 HTTP 专项与既有幂等回归](../../../frontend/tests/e2e/functional/create-idempotency.spec.ts)、[超时、刷新与跨页统计](../../../frontend/tests/e2e/functional/write-recovery.spec.ts)。
- **复验过程：** [首轮 Chromium 定向](../../../frontend/playwright-report/run-lxiJO7/index.html) 15 通过、3 失败、0 跳过，退出 1。修正新增 Tasks 用例的行内按钮定位，以及 Tasks 创建表单没有绑定独立锁导致 `409`／`410` 后仍显示可提交的问题；Store 一直拒绝这两种状态下的提交。保留原断言，隔离运行器已清理失败运行的临时库。
- **定向结果：** `npm test` 48 通过、0 失败、0 跳过；`npm run type-check` 和 `npm run build` 通过；`npm run test:e2e -- functional/create-idempotency.spec.ts functional/write-recovery.spec.ts` [18 通过、0 失败、0 跳过](../../../frontend/playwright-report/run-vX05q8/index.html)。均退出 0。独立 v6 库的版本与标记 `0x4C4F4532` 经文件头复核。三个模块均验证刷新可继续写已有记录；同时验证总览快捷完成、相同输入复用键、不同输入不发 POST、同账号重新登录、切号、旧响应隔离、续期以及迟到请求只回放。原始 GET 故障、断网、超时、401 挑战、503、409 和 410 分别纳入定向用例。
- **完整回归：** `npm run test:e2e` [118 通过、0 失败、0 跳过](../../../frontend/playwright-report/run-2XMi3K/index.html)，退出 0。实测 Chromium 经 Vite 回环代理访问 FastAPI，单 worker；第二份隔离库同样为 v6，标记 `0x4C4F4532`。未批准或更新视觉基准。真实库只核对文件元数据，未连接、读取内容、写入或迁移。
- **剩余边界：** 不能根据列表确定请求归属；原内容无法重输、且服务端尚未给出确定回执时，本标签页的创建意图保持待确认。`sessionStorage` 只为同一标签页刷新及重新登录提供恢复，不承诺关闭标签页或浏览器清理存储后的恢复。UI 继续冻结，未人工验收。

## WRITE-T001 写响应与只读核对

- 状态：已验证（2026-11-15），未进行人工验收。对应 [WRITE-R001–R004](REQUIREMENTS.md) 和 [WRITE-D001–D003](DESIGN.md)。
- 确认一：2026-11-15 用户消息《LifeOS 前端下一阶段：写操作响应校验与数据一致性》明确写接口范围、契约优先、GET 核对、未知创建不能盲重试、会话与冻结快照边界，以及验收标准。
- 确认二：同一消息授权继续实施前端、测试和规格，本批结束即停止。只用隔离 SQLite v5；无真实库操作、后端变更、Git 提交或人工验收授权。
- 实现与测试入口：[请求层](../../../frontend/src/utils/apiClient.ts)、[会话写入锁](../../../frontend/src/stores/sessionWriteLock.ts)、[业务前端单测](../../../frontend/tests/workspace.test.mjs)、[Chromium 定向](../../../frontend/tests/e2e/functional/write-recovery.spec.ts)。
- 改动：`frontend/src/stores/{habits,plans,tasks}.ts` 加入指定范围 GET 核对；`frontend/src/views/{Habits,Plans,Tasks}View.vue` 复用 [WriteRecoveryNotice](../../../frontend/src/components/common/WriteRecoveryNotice.vue)；[Dashboard 任务概览](../../../frontend/src/components/dashboard/TaskSummary.vue)在快捷操作存在未确认结果时锁定并引导前往任务页。
- 测试和文档：扩充上述单测并新增写入恢复 Chromium 用例。`functional/tasks.spec.ts` 保留草稿、原任务与删除确认的断言，明确拒绝用例改注入契约内的 422，另测 5xx 结果未知。维护本目录规格、Tasks 需求／设计／台账、项目状态／索引／路线图及 [E2E 手册](../../../frontend/docs/E2E_TESTING.md)。
- 验证历史：实现初期 Node 31 通过、2 失败、0 跳过，退出 1；调整两个旧用例的模拟响应使其遵循正式契约，未削弱断言。扩大 Chromium 定向首轮 25 通过、1 失败、0 跳过，退出 1；失败为新用例调用了要求统计就绪的导航助手。修正后，[首批三个新用例](../../../frontend/playwright-report/run-XlKxYH/index.html)全部通过，退出 0。补上 Dashboard 快捷入口后，主动停止前一版全量回归，退出 1，停止前记录 19 项通过。
- 最终版本：`npm test` 36 通过、0 失败、0 跳过，退出 0；`npm run type-check` 和 `npm run build` 均退出 0。`npm run test:e2e -- tests/e2e/functional/write-recovery.spec.ts` [定向报告](../../../frontend/playwright-report/run-DOeGIx/index.html) 4 通过、0 失败、0 跳过，退出 0；`npm run test:e2e` [完整报告](../../../frontend/playwright-report/run-G7Bfnu/index.html) 96 通过、0 失败、0 跳过，退出 0。浏览器验证覆盖 1280／1440／1920 px，确认实时完成率从 38% 更新至 63%，旧快照仍为 38% 且响应对象完整一致。创建超时用例校验服务端只有一条记录。范围内真实写接口未发现与契约不一致。
- 隔离与收尾：定向和全量各使用独立 SQLite v5，标记 `0x4C4F4532`。真实开发库只比较文件元数据，未打开内容、连接、写入或迁移。分支 `feature/auth`、HEAD `e9c3764` 与空暂存区保持原样；无 Git 提交。`git diff --check` 和本批文档相对链接检查通过。恢复提示仅保存在当前前端会话；后端无创建幂等键，跨会话不能证明某次未知创建已成功。后续工作无授权，停止。
