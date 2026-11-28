# History D1 任务台账

## HIST-T005 V1.0 后端第五批

- 用户确认周期任务第四批通过，授权完善实时历史、独立快照、审计和回收站。
- v14 增加历史覆盖登记、Goal／Plan 进度快照、GoalTask 和 GoalHabit。D1 v3 保存日历史与多 Plan／Phase 路径，继续读取既有 D1 v1／v2；Task、Habit 和模板复用原有审计。旧日程和长期 Plan 分别恢复，最终回收只处理明确确认的实体。
- 迁移、日历史和回收站专项见[隔离用例](../../../backend/tests/test_history_recycle_v14.py)。运行入口为 `backend/` 下的 `.venv/Scripts/python.exe tests/run_isolated.py`。测试运行器限制 SQLite 路径和 `ATTACH`，真实开发库未访问。
- 隔离全量 267/267 通过，包含既有 260 项和新增 7 项，失败和跳过均为 0。覆盖空库及 v5／v9／v10／v11／v12／v13 升级、迁移中断回滚、外键和完整性，以及快照独立读取和恢复／回收竞争。
- 覆盖起点前的操作和计划成员若无证据，响应保留未知。周与月的进度从已有日样本取值。用户在第六批授权中确认该批通过。[设计](DESIGN.md#hist-d005-v10-历史审计与回收站) · [API 契约](../../BACKEND_API_CONTRACT.md#v10-第五批历史与回收站sqlite-v14)

接续点：2026-11-12，HIST-T001／T002 后端已通过隔离测试；HIST-T003 已完成专项和全量浏览器回归，等待最终验收。真实库校验值差异待确认；迁移仍未授权。[需求](REQUIREMENTS.md) · [设计](DESIGN.md)

## 审批证据记录

| 审批 | 日期 | 范围与技术方案 | 用户确认依据 |
| --- | --- | --- | --- |
| 确认一：需求、设计和验收 | 2026-11-12 | HIST-R001–R006、HIST-D001–D004；完整冻结展示数据，按上海时区判断未来日 | 本轮用户消息《LifeOS D1 正式实施授权：HIST-T001、HIST-T002》第一、三节 |
| 确认二：实施批次 | 2026-11-12 | 仅 HIST-T001、HIST-T002；只在隔离库实施和验证，不含前端和真实库升级 | 同一用户消息第二、四节 |
| 确认二：前端联调批次 | 2026-11-12 | HIST-T003；沿用已批准的需求和设计，只在隔离 SQLite v4 联调，不迁移真实库 | 用户消息《LifeOS HIST-T003：History 快照前端接入与联调》 |

按[维护流程](../../context/CONTEXT_MAINTENANCE.md#规格驱动开发)记录两道批准；真实库升级另行批准。

## HIST-T001 隔离库迁移与模型

- **状态：已验证，待验收。** 对应 HIST-R001、R005、R006 / HIST-D001、D004。
- **实际文件：** [模型](../../../backend/app/models/history_snapshot.py)、[模型导出](../../../backend/app/models/__init__.py)、[迁移](../../../backend/app/db/migrations.py)、[迁移测试](../../../backend/tests/test_migrations.py)。
- **验收：** 已填充 v3 副本（含认证数据）升到 v4，七张原表结构和所有记录不变，新表为空，完整性、外键、唯一约束正确；账户删除按外键规则处理；空库建到 v4；重复执行无副作用；模拟失败时 v3 和原记录完整、无半张表；v4 应用对 v3 给出明确启动错误。未通过不得接入应用。
- **实际结果：** 迁移模块 14 通过、0 失败、0 跳过。证据为 `test_v4_preserves_all_seven_v3_tables_and_rows`、`test_v4_rolls_back_ddl_and_rows_when_migration_fails`、`test_v4_startup_refuses_v3_without_writing` 和 `test_snapshot_constraint_and_account_delete`；原版本兼容测试保留。

## HIST-T002 快照投影和 API

- **状态：已验证，待验收。** 依赖 HIST-T001；对应 HIST-R001–R006 / HIST-D001、D002。
- **实际文件：** [Schema](../../../backend/app/schemas/history_snapshot.py)、[服务](../../../backend/app/services/history_snapshots.py)、[History 路由](../../../backend/app/routers/history.py)、[路由注册](../../../backend/app/routers/api.py)、[API 测试](../../../backend/tests/test_history_snapshot_api.py)、[API 契约](../../BACKEND_API_CONTRACT.md#history实时聚合与手动快照)。
- **验收：** 覆盖 200/201/401/404/409/422 与可控锁超时 503、额外字段、严格日期、闰日和上海午夜；双账号可保存同日且互不可读；并发仅一条 201，其他成功进入检查的请求返回 409；故障不留行。空快照和 404 可区分；冻结内容与保存时的源一致（含 365 天连续上限和完成率半入边界），源改名、取消打卡、完成、改期、删除后冻结值不变；重启和重登仍可取回。
- **执行命令（从 `backend/`）：** `& ./.venv/Scripts/python.exe -B tests/run_isolated.py test_migrations test_history_snapshot_api`，随后 `& ./.venv/Scripts/python.exe -B tests/run_isolated.py`。Windows TestClient 需要本地事件循环套接字；执行时保留 SQLite 隔离守卫。
- **实际结果：** History API 10 通过、0 失败、0 跳过；合并专项 24 通过，完整后端 110 通过，均 0 失败、0 跳过。并发四请求为一条 201、三条 409；写锁超时为 503；插入后构造响应失败无残留。冻结内容经源记录改期、改名、删除、重启和重新登录验证。

## HIST-T003 前端联调与浏览器验收

- **状态：已实现，隔离联调已验证，待最终验收。** 真实开发库的前后哈希一致性检查未通过。依赖已验证的 HIST-T002；对应 HIST-R001–R006 / HIST-D002、D003。
- **实际文件：** [API 路径](../../../frontend/src/config/api.ts)、[请求层](../../../frontend/src/utils/apiClient.ts)、[类型](../../../frontend/src/types/index.ts)、[快照 Store](../../../frontend/src/stores/historySnapshots.ts)、[History 页面](../../../frontend/src/views/HistoryView.vue)、[Node 回归](../../../frontend/tests/workspace.test.mjs)、[History 专项](../../../frontend/tests/e2e/functional/history.spec.ts)、[E2E 隔离库夹具](../../../frontend/tests/e2e/fixtures/database.py)。复用当日详情组件，未修改认证、后端或实时统计。
- **验收：** Chromium 经 Vite 与隔离 FastAPI 验证保存、刷新、重新登录读回、切号不泄露、快速切日期、失败重试和重复点击。模拟提交已落库但客户端未收到响应，核对 GET 找回原记录。任务改期后实时与快照分别正确；月历、选日、分类、弹窗、逾期、周起始、Dashboard 和 Habits/Plans 跨页回归，375px 下按钮与错误反馈可用。
- **验证命令（实施后，从 `frontend/`）：** `npm test`、`npm run type-check`、`npm run build`、`npm run test:e2e -- tests/e2e/functional/history.spec.ts`，再运行 `npm run test:e2e`。使用[现有 E2E 运行器](../../../frontend/docs/E2E_TESTING.md)。隔离失败或现有实时功能回归时停止。
- **专项证据：** Node 16 通过、0 失败、0 跳过，类型检查及构建通过。隔离 SQLite v4 的 [History Chromium 报告](../../../frontend/playwright-report/run-bsifHD/index.html) 7 通过、0 失败、0 跳过。真实代理/API 流量覆盖 404、201、200、409、422；注入保存响应超时和核对 GET 500，验证结果核对及手动重试。双账号、375px、键盘、过去补存、空快照和源记录删除／改期均在报告中。沙箱内两次启动因回环连接权限未执行用例，获准后使用原隔离运行器通过。
- **全量证据：** [Chromium 全量报告](../../../frontend/playwright-report/run-ePtBk3/index.html) 78 通过、0 失败、0 跳过。专项与全量各用独占创建、带测试标记的 v4 文件，启动前显式覆盖 `DATABASE_URL`；真实 v3 库未作为测试目标。
- **真实库只读核验：** `backend/lifeos.db` 首读 SHA-256 为 `260d04499a4edcd6b8687bb48114a4aeee4fe043d623910f5a09f7a1348f999f`，全量结束后两次读取均为 `74fc5aebd7dfb3b13aae8e11c09ad200aa9d22e39fc6ea1510c424c363ac67bc`。两次均为 v3，收尾确认无快照表、`quick_check=ok`、无外键违规。收尾文件最后修改时间和最新认证轮换记录均为 14:37（Asia/Shanghai），早于本次浏览器测试。未发现测试指向真实库，差异成因未确定，不能宣称文件前后一致。未对真实库执行写入、迁移或恢复；停在最终验收。

**后端批次历史记录（HIST-T001／T002）：** 当时真实库只读确认版本 3、无快照表，完整性为 `ok`、无外键违规；前后 SHA-256 均为 `260d04499a4edcd6b8687bb48114a4aeee4fe043d623910f5a09f7a1348f999f`。该批次未写入或迁移真实库，也未执行前端联调。当前状态见[项目状态](../../context/PROJECT_STATUS.md)。

## 2026-11-15 桌面 UI 修正

分类摘要提前至快照说明前，月历日率更易读。跨月浏览时显示下方摘要和详情仍对应的选中日期。复测包含选日、实时详情、周起始日及快照保存和恢复。该批属于展示调整，原有 History 功能验收结论沿用本台账。[桌面专项和截图](../desktop-ui/TASKS.md)

## 2026-11-15 前端可靠性

FIX-001 让实时聚合响应标签页数据失效。FIX-003 拒绝不符合 v1 契约的冻结快照，校验失败可以重新查询。本批只做自动化验证，D1 人工验收状态沿用。[问题与验证记录](../../audits/FRONTEND_RELIABILITY.md)
