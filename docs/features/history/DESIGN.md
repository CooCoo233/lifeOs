# History D1 技术方案

状态：**前后端已实现，待最终验收**。[需求](REQUIREMENTS.md) · [联调证据与验收](TASKS.md)。当前真实开发库版本见[项目状态](../../context/PROJECT_STATUS.md)。

## HIST-D001 数据模型与冻结口径

新增 `history_snapshots`：`id` UUID 主键、`user_id` 用户外键（账户删除时级联）、`record_date` DATE、`schema_version` INTEGER（初始 1）、`payload` JSON、`created_at` UTC 时间，均非空。`UNIQUE(user_id, record_date)` 同时服务本人按日查找；首期无需同列额外索引。内嵌源条目 ID 是冻结值，不设源表外键。SQLite schema v4 和 payload v1 分别管理；新增 payload 版本保留旧解码，不用实时数据重构旧快照。

一次服务端投影产生 `record` 和 `summary`，二者存入同一 JSON。B1-B 起新快照使用当日有效的 active/daily 规则及完成打卡，历史名称和备注取当日版本，连续天数在遇到未完成或无日义务时停止，最多 365 天。weekly 目标独立，不计入该快照总数；旧 D1 快照仍使用保存时数据。习惯保留 `id/name/note?/createdAt/completed/streak`；计划按 `plan_date`，任务按 `due`，不包含未安排任务、审计时间和动态逾期。沿用源排序：习惯按创建日和 ID、计划按时间（无时间最后）和 ID、任务按创建时间和 ID。

`summary` 含 `habits/plans/tasks/overall` 四组 `{done,total,rate}`。总完成率按总计数算，使用与 JS `Math.round` 一致的非负半入取整，零条目时为 `{done:0,total:0,rate:0}`。创建时由同一批条目计算；GET 直接返回冻结值。[API 契约](../../BACKEND_API_CONTRACT.md#history实时聚合与手动快照)定义响应的 `record` 和 `summary`。

## HIST-D002 API、归属与并发

| 接口 | 请求 | 成功 | 业务错误 |
| --- | --- | --- | --- |
| `GET /api/history/snapshots/{date}` | 路径工作日期，无请求体 | `200 HistorySnapshotResource` | `404` 无本人该日快照（即使别人有）；`422` 日期非法 |
| `POST /api/history/snapshots` | 严格 JSON `{"date":"2026-11-11"}`，拒绝额外字段 | `201 HistorySnapshotResource` | `409` 同日已存在；`422` 字段或日期非法、未来日；可识别的 SQLite 写锁超时返回 `503` |

`HistorySnapshotResource` 为 `{id,date,created_at,schema_version,record,summary}`；`created_at` 返回带时区的 UTC 时间；`record.date` 与外层 `date` 一致；可选项遵循 `DailyRecord`。两个接口复用 `CurrentUser` 和严格 `WorkDate`，未认证返回现有 `401` 与 Bearer 头，私有响应设 `Cache-Control: no-store`。错误沿用字符串 `detail`，不暴露数据库信息；其他持久化错误不映射为冲突。GET 合法未来日可照常查，不写入；不提供按 ID 访问、列表或修改接口。服务器时钟按已确认的产品时区判定创建资格，浏览器不作为唯一裁决方。

写入使用请求会话。取得可信用户 ID 后，先结束鉴权开启的只读事务，再于首次业务源查询前执行 SQLite `BEGIN IMMEDIATE`。先检查是否已存在，再读取业务源，使用复合唯一约束作为最终防线（仅针对该唯一键处理冲突）；成功提交才返回 201。异常回滚，不重试整笔写操作；只有明确锁超时才按可重试错误处理。无客户端幂等键：自然键保证无重复；POST 结果未知时先 GET，已有记录则显示原结果，确认 404 后才允许手动重试。

## HIST-D003 前端与受影响模块

HIST-T003 复用请求层与认证，后端契约不变。

- 在现有 API 配置和 `apiClient` 下接入按日 GET 和 POST；快照 Store 改为当前认证会话的按日缓存。选日或打开实时详情时查询；会话变更同步清空缓存，弹窗关闭。按日期隔离请求并以状态锁阻止同日并发，旧日期的响应不改变当前展示，会话代次丢弃旧账号的迟到响应。已有快照可独立于实时聚合失败打开。
- 保留现有按钮位置、月历与当日详情。添加「实时记录」和「已保存快照」说明；快照详情显示冻结统计与保存时间。保存中禁用并在处理函数加锁；201 显示保存成功，409 查回并提示已有快照，超时按上节核对，查询失败提供重试。实时数据未就绪时保留现有保存门槛，持久化正文由服务端生成，可能比浏览器缓存更新。
- Habits、Plans、Tasks 只作为读取来源，不改 CRUD 或日期口径。源操作继续更新实时 History 和 Dashboard，不影响已冻结内容。Dashboard 继续使用 `useDailyRecord`，不查询快照；Settings 不受影响。共用统计行为用前后端相同边界样例验证，避免 12.5% 等半入边界不一致。
- FIX-003 在 API 边界校验 v1 的外层、冻结条目与统计一致性。无效数据进入现有查询失败和重试流程。冻结完成率校验采用 v1 与后端相同的整数半入公式。FIX-001 重新校验正浏览的月份与全局选中日，为实时日率取新值。[问题与验收证据](../../audits/FRONTEND_RELIABILITY.md)

## HIST-D004 SQLite v3 → v4 与恢复

复用[版本化迁移](../../adr/0001-sqlite-versioned-migrations.md)、[迁移模块](../../../backend/app/db/migrations.py)与[迁移 CLI](../../../backend/scripts/migrate.py)：新增仅创建快照表的 v4 函数及必要元数据，接入现有事务和版本检查；不改五张业务表或两张认证表、不回填。验证 v3→v4、空库逐级初始化、v4 重跑、故障回滚、七表结构和记录一致、外键与完整性。启动当前只检查版本，加入 v4 后的后端会拒绝 v3。

开发和 E2E 只迁移隔离库。真实升级须另行授权：留存并先验证与 v3 兼容的 C1.3 后端及配套前端，停写、用 Backup API 生成外部一致性备份并验证版本、完整性、外键与记录，再运行现有 CLI 及 `--check`。升级失败保留现场，先查版本、完整性和事务结果；若 v4 已成功但新版不可用，先保全 v4 文件和升级后快照，经授权把已验证的 v3 备份恢复到新路径，配套运行 v3 应用。不得把旧 v3 文件直接交给 v4 应用，也不自动降级或覆盖真实库。

## HIST-D005 V1.0 历史、审计与回收站

- 实时日历史将北京时间业务日的安排、计划日和任务事件按当时状态投影。v14 登记审计覆盖时间并记录迁移时的观察值。证据不足的日期保留未知值，已知的完成事件仍可逐条查询。
- D1 v3 冻结日历史及多条 Plan／Phase 路径，v1／v2 正文与解码继续保留。Goal 和长期 Plan 使用独立的进度快照，保存采样日期及计算口径。快照的数据库触发器禁止修改与删除。
- 历史时间线复用 AuditEvent 和模板版本，由数据库保留新实体及关联前后值。Task 完成、重开及 Habit 打卡来源沿用原事务。历史读取使用原操作或冻结内容中的身份和名称。
- 回收站读取软删除标记及引用摘要。最终回收以 UTC 微秒计算 30 天，用户明确提交操作 ID 和预期版本。在 `BEGIN IMMEDIATE` 内重查实际引用并先写审计收据，数据库外键和触发器共同保护删除。周期执行回收后由不可变收据保留原周期槽。[V1.0 第五批契约](../../BACKEND_API_CONTRACT.md#v10-第五批历史与回收站sqlite-v14)
