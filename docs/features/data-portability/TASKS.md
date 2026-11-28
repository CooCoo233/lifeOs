# LifeOS 用户业务数据可移植性任务

| 任务 | 批准范围 | 状态与依据 |
| --- | --- | --- |
| B-DATA-01A | 现状审计、方案和三项决策冻结 | 产品决策已冻结。[冻结设计](../../architecture/LifeOS_USER_DATA_PORTABILITY_DESIGN.md) |
| B-DATA-01B | 用户业务数据导出，修正 Daily Brief 归属与空账号判断 | 实施由 B-DATA-01B 指令批准。已通过自动化验收，人工验收延期。[API 契约](../../BACKEND_API_CONTRACT.md#用户业务数据导出b-data-01b) · [隔离验收](../../../backend/tests/test_data_export.py) |
| B-DATA-01C-A | 最小迁移、只读预检与隔离演练 | 已授权。迁移与诊断专项通过，历史装载演练仍受冻结格式限制。 |
| B-DATA-01C-A1 | 判定依据可移植性、V1/V2 诊断及隔离判定重建 | 本轮独立指令批准，自动化已验证。正式提交及成功收据留待后续授权。 |
| B-DATA-01C-B0 | 正式导入事务与兼容性设计审核 | 已完成设计与静态核对。v17、封存次序、来源扩展、验收矩阵见[实施方案](../../architecture/LifeOS_USER_DATA_PORTABILITY_DESIGN.md#9-b-data-01c-b0-正式导入实施方案)。 |
| B-DATA-01C-B | v17、空账号原子导入、V3 历史来源、回收保护与可重放收据 | 用户已授权实施，人工验收待完成。验证及部署限制见下文。 |

## B-DATA-01B 验证

在 `backend/` 运行 `python -B tests/run_isolated.py tests.test_data_export` 执行专项。省略模块参数执行后端全量。运行器使用路径守卫、临时 SQLite 和 v15 标记。并发写用例只对自己的临时库启用 WAL。恢复压测、业务导入和真实用户数据导出属于本批范围之外。

- **导出专项**：9/9 通过，失败和跳过均为 0。包含 OpenAPI、认证与双账号、实体和多对多边、打卡来源、软删除、已回收周期槽、D1 三版本及模板和实例规则快照原文、重复摘要、并发一致性、1700 条业务行多批读取、限额、暂存故障和危险历史字段拒绝。隔离夹具 `integrity_check` 和 `foreign_key_check` 通过。
- **后端隔离全量**：313/313 通过，含既有 304 项与新增 9 项，失败和跳过均为 0。最高 Migration 为 v15，真实开发库 SHA-256 前后一致。

## B-DATA-01C-A 验证

专项 `python -B tests/run_isolated.py tests.test_data_import_preview` 7/7。验证 v15 → v16、DDL 中断后整文件一致、外部审计不作为操作收据、跨账号标记拒绝、新保留期不改写原删除时间、跨账号预检查询隔离、损坏及超限拒绝和关系校验。Plan 拒绝依据的回归验证提交阻断。未实施业务还原和原子收据，不存在导入往返或正式提交故障回滚的测试结果。

迁移和收据专项复跑 34/34，v11 兼容与 01C-A 专项合跑 16/16。全量复跑前更新了当前版本表集合的精确断言，并为 v11 历史夹具保留无外部来源列时的旧行为。本批代码入口为 [v16 DDL](../../../backend/app/db/portability_v16.py)、[诊断路由](../../../backend/app/routers/data_import.py)、[预检服务](../../../backend/app/services/data_import_preview.py)、[回收服务](../../../backend/app/services/recycle_bin.py)和[诊断与迁移回归](../../../backend/tests/test_data_import_preview.py)。

最终隔离全量 320/320，含原有 313 项和新增 7 项，失败和跳过均为 0。真实开发库 SHA-256 前后一致，迁移只在隔离夹具执行。该结果覆盖本批已交付范围，正式导入的验收关口仍处于阻塞状态。

## B-DATA-01C-A1 验证

检查入口为[依据模型与重建](../../../backend/app/services/confirmation_evidence.py)、[运行时提议与决定](../../../backend/app/services/core_api.py)、[导出审计投影](../../../backend/app/services/export_history.py)、[预检和目标映射](../../../backend/app/services/data_import_preview.py)与[永久回归](../../../backend/tests/test_data_import_preview.py)。隔离装载测试只写判定所需的目标事件和映射，完整包导入、导入成功收据与客户端重放留待后续。SQLite 保持 v16，V2 包版本独立于数据库版本。

导入预检、导出、V2 集成和性能专项合跑 40/40。验证原提议绑定、目标事件 ID 重建、重新完成后可再次提议、嵌套 Goal／Phase 依据、V1 精确恢复及不可恢复诊断、V2 引用隔离和重复拒绝、D1 原文与确定性摘要。现有 v16 成功批次只允许记录包版本 1，正式接入 V2 仍须在下一阶段处理该约束。

最终隔离全量 327/327，包含原有 320 项和新增 7 项，失败与跳过均为 0。完整性检查及外键检查在隔离夹具通过，真实开发库未访问。

本批新增 `backend/app/services/confirmation_evidence.py`。修改 `backend/app/services/` 下的 `core_api.py`、`data_export.py`、`export_history.py` 与 `data_import_preview.py`，`backend/app/routers/` 下的 `data_export.py` 与 `data_import.py`，以及 `backend/app/schemas/data_export.py`。回归位于 `backend/tests/test_data_export.py` 和 `backend/tests/test_data_import_preview.py`。同步更新数据可移植性设计、API 契约、本页和项目状态。

## B-DATA-01C-B0 审核记录

按本批设计授权核对 v16 实际 CHECK、入向 FK、迁移严格校验、A1 重建函数、v11/v12 在线写保护和 v14 观察器。设计覆盖集合写入顺序、事务内资格复查、收据先于空账号判断、保护期限、混合来源快照及历史覆盖空档。推荐普通来源账号沿用 V2，导入账号再次导出使用带来源元数据的包 V3，随 B 实施授权确认。技术设计、任务台账及项目状态为本轮全部修改。

本轮做文档与源码核对，另读取项目 Python 所链接的 SQLite 库版本 3.45.1，未打开数据库。已检查本批文档链接目标和标题锚点，`git diff --check` 通过。最近一次后端全量仍是 A1 的 327/327；本轮没有执行后端测试、DDL 或导入。自动化验收条件列在[故障与并发矩阵](../../architecture/LifeOS_USER_DATA_PORTABILITY_DESIGN.md#97-故障并发与发布门槛)。人工验收延期。

## B-DATA-01C-B 实施与验证

- v17 空库、v15 前向升级及非空 v16 升级通过。v16 批次、映射、审计行序、外部标记、保护期限和收据对账一致。DDL 后注入中断回到 v16，重复升级通过。
- 正式导入依次在写连接读取收据、复查目标资格、写身份映射、审计、核心数据、关系、打卡与来源、冻结快照、回收保护和成功结果。独立内存 SQLite 先演练一次。映射、事件、实体、关系、打卡、打卡来源、冻结快照及最终批次/收据处的注入故障均整单回滚。
- V1 的可验证旧包、V2 和 V3 各有成功用例。并发提交中一批成功，同号重放和收据查询返回初次结果，改摘要冲突。A→B→C 往返核对集合数量、不同的实时键、Phase 归属、原提议与拒绝、已释放 Habit 来源、原始删除时刻、进度快照主体索引和 D1 三版正文。隔离数据库的 `integrity_check` 为 ok，`foreign_key_check` 零行。
- 后端隔离最终全量 334/334，失败与跳过均为 0，包含 A1 的 327 项和本批新增 7 项。首次运行在既有 Daily Brief 子进程启动等待用例中断，该项单独复跑及两次全量复跑通过。包含解析预算扫描与八阶段故障注入的导入/导出专项为 29/29，随后新增的预检后目标出现软删除数据用例单测 1/1，最终全量包含该用例。
- 实际工作区迁移链到 v17。真实开发库未打开，版本和 SHA-256 未在本轮重验。预检工件在同进程内有效，正式提交的持久收据独立于工件。最大规格包资源基准、跨工作进程工件回收和独立解析进程硬内存限制尚未完成。人工验收待进行。[部署边界](../../architecture/LifeOS_USER_DATA_PORTABILITY_DESIGN.md#10-b-data-01c-b-实施边界与运维)

### B 批修改文件

| 范围 | 文件 |
| --- | --- |
| 迁移 | `backend/app/db/portability_v17.py`（新增）、`migrations.py`、`core_entities_v10.py`、`history_v14.py`。后两项扩展结构校验入口，旧版本的升级 SQL 保留。 |
| 路由 | `backend/app/routers/data_import.py`、`data_export.py` |
| Schema | `backend/app/schemas/data_import.py`（新增）、`data_export.py`、`history_v14.py` |
| 导入和来源 | `backend/app/services/data_import.py`、`data_import_receipts.py`、`import_provenance.py`（三项新增），`data_import_preview.py` |
| 导出和历史 | `backend/app/services/data_export.py`、`export_history.py`、`daily_history.py`、`history_timeline.py` |
| 回归 | `backend/tests/test_data_import_preview.py` |
| 文档 | `docs/architecture/LifeOS_USER_DATA_PORTABILITY_DESIGN.md`、`docs/BACKEND_API_CONTRACT.md`、`docs/context/PROJECT_STATUS.md`、`docs/features/data-portability/TASKS.md` |
