# F-INT-02B 新版任务创建

2026-11-28 用户批准普通任务创建、已有习惯关联与「创建即完成」的即时模式，以及必要的 API 扩展。本批适用于「目标 → 任务」的独立清单。计划内新建、历史完成补录和其他实体创建继续按原范围执行。

## 操作与实现

- 按已审核帧 `49:689`、`57:152` 复用 `TaskFormCard`、`BaseModal`、日期和下拉控件。默认路径为「新建任务 → 输入名称 → 创建任务」。高级区提供截止日期、优先级、初始状态、备注和已有习惯。成功保留原列表筛选及页码，并提供详情入口。
- 选择「已完成」后，提交时重新读取上海业务日与习惯状态，再按 `49:839` 的确认交互展示可打卡习惯。默认勾选可联动项，支持逐项取消。返回修改保留草稿及勾选；未勾选或不可联动的习惯仍可建立关系。普通创建默认未开始。
- 复用 `createKeyedSubmitter` 保留原键、输入摘要和完成确认日。表单打开期间保留原字段。刷新后「查询上次提交」只执行原收据 GET，无需重新输入；只有显式重新提交匹配的原内容才可能同键重放。
- `POST /api/v2/tasks` 的扩展请求复用现有事务和创建收据。服务端统一记录任务、关联、真实完成时刻、事件与适用的打卡来源，保持原重开和其他来源保留规则。旧无键普通创建、原带键普通指纹和响应结构兼容。复用现有 v17，未加迁移。[API 契约](../../BACKEND_API_CONTRACT.md#新版-task-创建与即时完成f-int-02b)
- 新版可写模式下，`GET /api/v2/task-creation-options` 正常返回时启用完整创建。选项读取暂时失败时仍可创建普通任务，习惯选项可重试。即时完成继续读取有效的业务日期和联动资格。缺少接口、响应不兼容及只读模式保持创建门禁。[高优先级整改](../../audits/F_AUDIT_01.md#f-audit-01-fix-a)

## Node 首轮失败排查

F-INT-02A 首轮记录为 56/65，已保留的输出不足以逐项重建九次失败。独立副本对照发现，旧 Node 夹具的 Vite 根目录跟随执行目录。对照脚本从原 frontend 执行时，`/src` 直载落在原目录，`@` 依赖落在副本，实测生成了两个 API 会话提供者。API 失去当前会话时，计划写入、未知创建恢复和快照断言可出现继发失败。模拟 Vite 文件变化事件也证实，同一文件重新求值会替换 SSR 的会话提供者实例。

这三项用例在错根对照为 0/3，给同一份副本配置正确工作目录后为 3/3。另确认 Vite 即使禁用 HMR，默认仍尝试占用 WebSocket 端口，可能与并行探针冲突。本批固定 Vite 根目录，禁用 dotenv、文件监听和 WebSocket。验证使用不同命令目录和继承的 `core`、快照 v3 环境变量。该修复针对已复现的夹具问题，历史首轮其余失败的完整诊断未留存。[模块身份探针](../../../frontend/.e2e/f-int-02b-node-probe.log)

## 专项验证

- 后端 `backend/` 执行 `.\.venv\Scripts\python.exe -B tests/run_isolated.py test_task_creation_v2 test_v2_replay test_v2_integration test_habit_linkage_v12`，36/36，0 失败、0 跳过。其中新增 6 项覆盖普通创建与旧指纹、归属、关联审计、并发同键、跨日回放、打卡来源和事务回滚。首轮发现选项响应要以日期字符串通过契约校验，已修正。随后收紧审计断言以同时检查原有 `entity.create` 与本次关联事件，最终全通过。
- 前端执行 `npm run type-check`、`npm run build`。从仓库根目录执行 `node --test frontend/tests/workspace.test.mjs`，继承 `core` 与快照 v3 的外部设置，65/65，0 失败、0 跳过。
- 前端执行 `npm run test:e2e:current -- task-create.spec.ts core-pages.spec.ts`，设置 `VITE_LIFEOS_F3_MODE=core`，[7/7](../../../frontend/playwright-report/run-v14-2Z9Cwg/index.html)。以 `read` 执行 `task-create.spec.ts`，[1/1](../../../frontend/playwright-report/run-v14-mXbnqq/index.html)。覆盖名称必填、375px 键盘操作、筛选保留、完成确认、取消保留草稿、习惯联动、刷新只查原收据、账号隔离、旧后端门禁和只读门禁。
- 新版 `task-create.spec.ts` 最终定向复验 [4/4](../../../frontend/playwright-report/run-v14-gp8331/index.html)，核对 1440×900 高级设置的主按钮完整可见及 375px 窄屏操作。兼容 `npm run test:e2e -- tasks.spec.ts create-idempotency.spec.ts` 为 [17/17](../../../frontend/playwright-report/run-Wa6Z7c/index.html)。浏览器合计覆盖 25 个不同用例及最后 4 项复验，各组均为 0 失败、0 跳过。全量后端及不相关浏览器矩阵未执行。
- 对照正式简洁、高级画面及本机完成联动导出，保留主题和交互结构。高级弹窗因增加习惯关联适当加高，完成确认显示实际业务日。[简洁创建](../../../frontend/.e2e/f-int-02b/task-create-final-1.png) · [高级设置](../../../frontend/.e2e/f-int-02b/task-create-final-2.png) · [完成确认](../../../frontend/.e2e/f-int-02b/task-create-final-3.png)

## 人工验收

- 从 [固定验收入口](http://127.0.0.1:15732/tasks) 登录 [原验收账号](../../../frontend/.e2e/f-ui-02/review-access.txt)。正常使用顺序为「新建任务 → 输入名称 → 创建任务」。在高级设置可关联习惯及选择已完成，确认前可返回修改。后续按 [F-INT-01](F_INT_01.md) 使用 `--review` 启动。
- 本轮所有业务写入测试使用独立 SQLite v17。固定验收沿用 F-INT-01 的库与端口，已重启并验证 `core`、快照 v3、任务创建契约及代理健康检查。重启前后的任务、习惯、打卡、审计及收据等业务表只读摘要一致。真实库未操作，既有延期 B1D-001 保留。[重启验证](../../../frontend/.e2e/f-int-02b/review-restart.json)
