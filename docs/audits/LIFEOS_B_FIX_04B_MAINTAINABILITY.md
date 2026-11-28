# B-FIX-04B 后端可维护性

本轮范围为 P2-03、P2-04、P2-05、P3-01。人工验收继续延期。重构前隔离全量 302/302 通过。

## 职责与兼容

| 原依赖 | 本轮职责 | 维护收益 |
| --- | --- | --- |
| Goal、Plan、Task、快照等借用 Habit 写事务或重复执行 `BEGIN IMMEDIATE`。多个 Router 借用 Habit 统计的私有读事务。 | `db/transactions.py` 负责 SQLite 写事务、读快照及 busy 判定。`services/transactions.py` 映射既有 API 重试错误。 | 事务启动、提交、回滚及 SQLite 扩展错误码判定集中维护。旧 Task 保留其 409、503 和 Retry-After；幂等提交继续把业务行与收据放在同一事务。 |
| 核心生命周期从回收站获取归属查询及私有冻结字段函数。公共审计写入挂在 Habit 模块。 | `services/entities.py` 负责账号和软删除过滤。`services/audit.py` 负责收据和既有事件字段投影。`core/business_time.py` 负责上海业务日。 | 核心生命周期不用加载回收站。回收站继续负责草稿、引用、删除和恢复，调用公开模板版本记录函数。保留已有 Habit 夹具调用的薄兼容入口。 |
| 旧 Task 与 v2 的写入入口各持有事务规则。 | 共用事务和归属查询。旧 Task 保留三态适配、习惯联动的升级冲突及已有动作审计。 | 共享资源的锁和归属边界一致。v2 的 revision 和显式联动确认继续由各自命令处理。 |
| PlanTask 的 OpenAPI 请求模型名为 PlanHabitUpdate。 | PlanTaskUpdate 和 PlanHabitUpdate 共用两字段的 PlanPhaseAssignment，保留独立的公开模型名。 | 字段校验只有一处。路径、请求字段、可空和可省略规则均保留。 |

公共层采用小函数、类型参数和窄 Schema。认证会话、后台简报与迁移各自的事务生命周期维持原有边界。

## 审计时间线

`history_timeline.py` 在筛选和游标分页中只展示一次可确认的业务变更。对于 SQLite 生成的状态观察，核对前一条同账号、同实体事件是否为命令收据，并核对观察的前后字段。吻合时以命令收据代表该次变更，单独的数据库观察仍可见，标记为 `observed`。对于模板恢复，按账号、模板、记录时间和 revision 将模板恢复边界与对应收据归并；没有匹配收据的旧版本边界继续显示。用户和系统命令仍是 `recorded`，迁移基线仍是 `unknown`。

两套原始审计表、收据读取、冻结快照和实时日历史的状态回放保持原样。游标结构、账号过滤和日期过滤保留。补充用例在同一账号验证数据库仍有三条核心更新证据，分页只返回命令和确实独立的编辑。另验证跨账号及模板恢复边界保留。[集成回归](../../backend/tests/test_v2_integration.py)

## 依赖与验证

在全新 Windows x64／CPython 3.11 虚拟环境安装运行组合，再加入测试依赖。两个阶段 `pip check` 均通过，25 个项目依赖精确匹配。已查询 PyPI 与 OSV 并记录安装工具链公告。[安装与更新流程](../BACKEND_DEPENDENCIES.md)

相关隔离回归 65/65，包含事务、旧 Task、v2 命令、Habit 联动、历史快照与回收、OpenAPI 和并发重放。

全新环境的后端隔离全量为 304/304，原有 302 项及新增 2 项全部通过，失败和跳过均为 0。重构前后套件均使用 `backend/tests/run_isolated.py`。迁移仍为 v15，真实开发库文件哈希一致。

## 文件清单

| 范围 | 文件 |
| --- | --- |
| 新增公共模块 | `app/core/business_time.py`、`app/db/transactions.py`、`app/services/transactions.py`、`app/services/entities.py`、`app/services/audit.py` |
| Service | `core_api.py`、`create_idempotency.py`、`habit_audit.py`、`habit_checkins.py`、`habit_linkage.py`、`habit_rules.py`、`habit_stats.py`、`history_relationships.py`、`history_snapshots.py`、`history_timeline.py`、`progress_history.py`、`recurring_tasks.py`、`recycle_bin.py`、`task_v2.py` |
| Router | `core_api.py`、`habits.py`、`history.py`、`history_records.py`、`recurrence.py`、`task_v2.py`、`tasks.py` |
| Schema | `common.py`、`habit_linkage.py`、`history_v14.py` |
| 依赖和测试 | `backend/requirements.txt`、`backend/requirements-lock.txt`、`backend/requirements-test.txt`、`backend/pyproject.toml`、`backend/tests/test_v2_integration.py` |
| 文档 | `README.md`、`docs/ARCHITECTURE.md`、`docs/BACKEND_API_CONTRACT.md`、`docs/BACKEND_DEPENDENCIES.md`、`docs/context/PROJECT_STATUS.md` 与本页 |
