# SQLite v17 目标结构

核对日期为 2026-11-28（北京时间）。表、字段、主键、复合外键和索引取自当前 [Migration](../backend/app/db/migrations.py) 在受限内存 SQLite 中生成的结构，并对照 [SQLAlchemy 模型](../backend/app/models/)。本次仅允许连接 `:memory:`，目标版本 17，共 37 张业务、认证和内部控制表。外键检查无违规，完整性返回 `ok`。运行环境、真实文件与操作授权见 [启动说明](../README.md#隔离开发环境) 和 [数据库手册](DATABASE_RUNBOOK.md)。

## 字段、关系与约束说明

- 下表按 SQLite 声明类型记录，`必填` 和 `可空` 采用 DDL 声明。主键仍受 SQLite 行标识语义约束。没有列出的默认值表示 DDL 无默认，应用侧可在写入事务中赋值。脚本使用 `table_xinfo`、`foreign_key_list`、`index_list`、`index_info` 和 `sqlite_schema`，外键的列顺序保留原样。
- 业务日期如 `start_date`、`scheduled_date`、`checkin_date` 使用北京时间日历日，日期字段可空时表示未设置或证据不足，依契约解释。计划执行日、截止日、安排日分别保存。`time` 是对应业务日的可空墙上时刻。旧表的 `DATETIME` 以 UTC 解释，新状态和审计整型事件时刻使用 UTC Epoch 微秒。旧 done 的 `completed_at=NULL` 表示完成时间未知。
- `life` 描述生命周期，`confirmation` 或 `outcome` 描述完成维度。软删除通过 `deleted_at` 表示，归档保留实体和引用。恢复保持原 ID。最终回收须用户主动确认、满足期限及引用检查，并在服务端写事务内复查。审计、已存快照和必要规则历史独立保留。
- `user_id` 取自已验证会话。跨实体关系以端点复合外键或等价约束保护账号；带阶段的 Plan 关系还绑定 `(phase_id, plan_id, user_id)`。旧 `plans`、长期 `project_plans`、`daily_plan_arrangements` 分属不同身份。Habit 来源独立于打卡结果，定向撤销保留其他来源。
- `history_snapshots.payload` 存原始冻结正文及创建时生成的兼容投影。v1 保留旧记录，v2 分开任务计划率与实际完成，v3 额外冻结日历史、关系路径与知识状态。进度快照具有独立日键和公式版本。源实体变更不覆盖冻结正文。[快照契约](BACKEND_API_CONTRACT.md#v10-第五批历史与回收站sqlite-v14)
- `create_idempotency` 保存账号范围内的原请求摘要和响应。响应为空可表示过期键已保留身份而清理正文。成功回执与业务写入共事务；生命周期动作收据按操作事件 ID 读取。导入表独立记录批次、回执与键映射。[写入与导入契约](BACKEND_API_CONTRACT.md)

### 关键字段语义

| 范围 | 字段语义 |
| --- | --- |
| 写入和关系 | `revision` 是实体或所属聚合的并发版本；关系的 `phase_id` 可空，空值表示直接属于该长期计划。软删除 `deleted_at` 可空表示当前未进入回收站。 |
| 任务与周期 | `due` 是截止日，`scheduled_date` 是计划执行日，安排另存于 `daily_plan_arrangements`。`current_completion_id` 指向关联审计事件，`completion_time_known` 区分实际完成时刻是否有证据。`anchor_date` 保留原周期锚点，`slot_key` 标识模板的执行槽，`template_revision` 和 `rule_snapshot` 记录生成采用的版本与规则。 |
| 习惯打卡 | 同一个 `habit_id`、`checkin_date` 对应一个打卡结果。`source_event_id` 追踪生成来源，`kind` 区分来源类型，`effect` 区分该来源是否产生打卡效果，`released_by` 指向解除该来源的审计事件。 |
| 审计与历史 | `subject_kind`、`subject_key` 标识事件主体；`related_event_id` 指向被完成撤销、重开等操作关联的原事件。`before_json` 可空，`after_json`、`result_json` 分别保存事后状态和操作结果。`history_coverage.started_at` 记录可核对的历史覆盖起点，`history_snapshots.schema_version` 约束冻结正文的读取方式。 |
| 认证与创建 | `refresh_digest` 与 `digest` 存 Refresh 摘要，`replaced_by_digest` 追踪轮换，`revoked_at` 为空表示未写入撤销时刻。创建的 `operation` 区分路径，`key` 是客户端提交标识，`request_sha256` 用于确认重试是否采用同一请求。 |
| 导入与简报 | `file_sha256` 核对原文件，`data_sha256` 核对数据内容，`preview_id` 绑定预检；`source_key` 与 `target_key` 记录导入前后的实体标识。Daily Brief 的 `lease_expires_at` 管生成租约，不影响个人统计。 |

### 主要关系

图展示业务身份及所属关系，复合外键、可空阶段和账号约束见各表明细。

```mermaid
erDiagram
    goals ||--o{ milestones : 包含
    goals ||--o{ goal_tasks : 直接关联
    tasks ||--o{ goal_tasks : 被引用
    goals ||--o{ goal_plans : 直接关联
    project_plans ||--o{ goal_plans : 被引用
    milestones ||--o{ milestone_plans : 核对成果
    project_plans ||--o{ milestone_plans : 被引用
    project_plans ||--o{ plan_phases : 包含
    project_plans ||--o{ plan_tasks : 关联
    tasks ||--o{ plan_tasks : 被引用
    plan_phases o|--o{ plan_tasks : 可选归属
    project_plans ||--o{ plan_habits : 关联
    habits ||--o{ plan_habits : 被引用
    plan_phases o|--o{ plan_habits : 可选归属
    goals ||--o{ goal_habits : 直接关联
    habits ||--o{ goal_habits : 被引用
    tasks ||--o{ task_habits : 关联
    habits ||--o{ task_habits : 被引用
    tasks ||--o{ daily_plan_arrangements : 安排
    task_templates ||--o{ task_occurrences : 生成
    tasks ||--o| task_occurrences : 对应实例
    habits ||--o{ habit_checkins : 按日记录
    habits ||--o{ habit_plan_links : 旧版关联
    plans ||--o{ habit_plan_links : 旧日程引用
```

## 表目录

| 表 | 职责 |
| --- | --- |
| [audit_events](#audit_events) | 不可变业务事件及动作收据，保留事件类型、主体、前后状态和结果 |
| [auth_refresh_uses](#auth_refresh_uses) | 已消费的 Refresh 摘要、轮换链和重放识别 |
| [auth_sessions](#auth_sessions) | 服务端认证会话、当前 Refresh 摘要、空闲判断和撤销 |
| [categories](#categories) | 账号主分类与系统分类，归档后退出候选 |
| [create_idempotency](#create_idempotency) | 旧创建及 v2 创建的请求摘要、冻结响应和过期边界 |
| [daily_brief_items](#daily_brief_items) | 全局简报的来源、排序和展示内容 |
| [daily_briefs](#daily_briefs) | 全局业务日简报及发布、重试、租约控制 |
| [daily_plan_arrangements](#daily_plan_arrangements) | Task 在某业务日的独立安排、可空钟点和删除版本 |
| [data_import_batches](#data_import_batches) | 已提交导入批次、预检绑定、摘要、提交回执和覆盖边界 |
| [data_import_keys](#data_import_keys) | 源键到目标键的导入映射及导入保护 |
| [goal_habits](#goal_habits) | 目标与习惯关联，进度仅供参考 |
| [goal_plans](#goal_plans) | 目标与长期计划关联 |
| [goal_progress_snapshots](#goal_progress_snapshots) | 按日冻结目标进度及公式版本 |
| [goal_tasks](#goal_tasks) | 目标与任务的直接关联 |
| [goals](#goals) | 长短目标、时间范围、分类、状态与提醒 |
| [habit_checkin_sources](#habit_checkin_sources) | 单日打卡的独立、任务或旧来源及撤销审计 |
| [habit_checkins](#habit_checkins) | 单习惯单日的打卡结果和审计时间 |
| [habit_plan_links](#habit_plan_links) | 习惯与旧每日独立日程的关系 |
| [habit_rule_versions](#habit_rule_versions) | 同一习惯按生效日保存名称、频率及状态变化 |
| [habits](#habits) | 习惯身份、基础字段及软删除 |
| [history_coverage](#history_coverage) | 已知历史观察的全局起点 |
| [history_snapshots](#history_snapshots) | 同账号同日期的不可变 D1 快照，v1/v2/v3 |
| [milestone_plans](#milestone_plans) | 里程碑与长期计划的成果关联 |
| [milestones](#milestones) | 目标内的里程碑、预计日和确认完成时间 |
| [plan_habits](#plan_habits) | 长期计划与习惯的关系和可空阶段 |
| [plan_phases](#plan_phases) | 长期计划内阶段、日期、顺序、生命周期与完成确认 |
| [plan_progress_snapshots](#plan_progress_snapshots) | 按日冻结长期计划进度及公式版本 |
| [plan_tasks](#plan_tasks) | 长期计划与共享 Task 的关系和可空阶段 |
| [plans](#plans) | 旧每日独立日程的标题、业务日、时间与勾选 |
| [project_plans](#project_plans) | 长期计划的类型、日期、分类、状态和提醒 |
| [task_habits](#task_habits) | Task 与已有 Habit 的多对多关系 |
| [task_occurrences](#task_occurrences) | 周期槽到真实 Task 的唯一映射及单次覆盖标记 |
| [task_template_revisions](#task_template_revisions) | 周期模板规则和状态的不可变版本 |
| [task_templates](#task_templates) | 周期规则、锚定日、可选结束日及运行状态 |
| [tasks](#tasks) | 同一账号的任务身份、计划与到期、生命周期及执行状态 |
| [user_preferences](#user_preferences) | 账号的周首日偏好和更新时间 |
| [users](#users) | 账号身份、名称和密码哈希 |

## 字段与约束

索引部分列出列顺序、唯一性和部分索引条件；主键／唯一约束由 SQLite 自动生成的索引按来源标记。复杂 CHECK、触发器条件和历史迁移仍以源码为准。

### audit_events

不可变业务事件及动作收据，保留事件类型、主体、前后状态和结果。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `id` | `TEXT` | 必填 | — | 1 |
| `user_id` | `INTEGER` | 必填 | — | — |
| `event_type` | `TEXT` | 必填 | — | — |
| `subject_kind` | `TEXT` | 必填 | — | — |
| `subject_key` | `TEXT` | 必填 | — | — |
| `business_date` | `TEXT` | 必填 | — | — |
| `recorded_at` | `INTEGER` | 必填 | — | — |
| `actor_kind` | `TEXT` | 必填 | — | — |
| `request_hash` | `TEXT` | 必填 | — | — |
| `result_json` | `TEXT` | 必填 | — | — |
| `before_json` | `TEXT` | 可空 | — | — |
| `after_json` | `TEXT` | 必填 | — | — |
| `related_event_id` | `TEXT` | 可空 | — | — |
| `import_id` | `TEXT` | 可空 | — | — |

外键

- `related_event_id, user_id` → `audit_events(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `import_id` → `data_import_batches(id)`，更新 NO ACTION，删除 RESTRICT。
- `user_id` → `users(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- `ix_audit_import` `(import_id)`，条件 `import_id IS NOT NULL`。
- `ux_retired_occurrence_slot` `(user_id, json_extract(result_json,'$.occurrence.template_id'), json_extract(result_json,'$.occurrence.slot_key'))`，唯一，条件 `event_type='entity.purge' AND json_type(result_json,'$.occurrence')='object'`。
- `ix_audit_business_history` `(user_id, business_date, recorded_at, id)`。
- `ux_audit_task_transition` `(user_id, subject_key, json_extract(after_json, '$.revision'))`，唯一，条件 `subject_kind='task' AND event_type IN ('task.complete', 'task.reopen', 'task.skip', 'task.restore-skip', 'task.soft-delete', 'task.restore-from-trash','migration.baseline')`。
- `ux_audit_consumed_target` `(related_event_id, user_id)`，唯一，条件 `event_type IN ('task.reopen','task.restore-skip')`。
- `ix_audit_related` `(related_event_id, user_id)`。
- `ix_audit_subject` `(user_id, subject_kind, subject_key, recorded_at, id)`。
- 唯一约束索引 `(id, user_id)`。
- 主键索引 `(id)`。

### auth_refresh_uses

已消费的 Refresh 摘要、轮换链和重放识别。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `digest` | `VARCHAR(64)` | 必填 | — | 1 |
| `session_id` | `VARCHAR(32)` | 必填 | — | — |
| `issued_at` | `INTEGER` | 必填 | — | — |
| `used_at` | `INTEGER` | 必填 | — | — |
| `expires_at` | `INTEGER` | 必填 | — | — |
| `replaced_by_digest` | `VARCHAR(64)` | 必填 | — | — |

外键

- `session_id` → `auth_sessions(id)`，更新 NO ACTION，删除 CASCADE。

索引

- `ix_auth_refresh_uses_session` `(session_id)`。
- 主键索引 `(digest)`。

### auth_sessions

服务端认证会话、当前 Refresh 摘要、空闲判断和撤销。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `id` | `VARCHAR(32)` | 必填 | — | 1 |
| `user_id` | `INTEGER` | 必填 | — | — |
| `refresh_digest` | `VARCHAR(64)` | 必填 | — | — |
| `remember_me` | `BOOLEAN` | 必填 | — | — |
| `created_at` | `INTEGER` | 必填 | — | — |
| `issued_at` | `INTEGER` | 必填 | — | — |
| `last_activity_at` | `INTEGER` | 必填 | — | — |
| `expires_at` | `INTEGER` | 必填 | — | — |
| `revoked_at` | `INTEGER` | 可空 | — | — |

外键

- `user_id` → `users(id)`，更新 NO ACTION，删除 CASCADE。

索引

- `ix_auth_sessions_expiry` `(expires_at)`。
- `ix_auth_sessions_user` `(user_id)`。
- 唯一约束索引 `(refresh_digest)`。
- 主键索引 `(id)`。

### categories

账号主分类与系统分类，归档后退出候选。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `id` | `TEXT` | 必填 | — | 1 |
| `user_id` | `INTEGER` | 必填 | — | — |
| `name` | `TEXT` | 必填 | — | — |
| `name_key` | `TEXT` | 必填 | — | — |
| `system_key` | `TEXT` | 可空 | — | — |
| `archived_at` | `INTEGER` | 可空 | — | — |
| `deleted_at` | `INTEGER` | 可空 | — | — |
| `revision` | `INTEGER` | 必填 | `1` | — |

外键

- `user_id` → `users(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- 唯一约束索引 `(user_id, system_key)`。
- 唯一约束索引 `(user_id, name_key)`。
- 唯一约束索引 `(id, user_id)`。
- 主键索引 `(id)`。

### create_idempotency

旧创建及 v2 创建的请求摘要、冻结响应和过期边界。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `user_id` | `INTEGER` | 必填 | — | 1 |
| `operation` | `TEXT` | 必填 | — | 2 |
| `key` | `TEXT` | 必填 | — | 3 |
| `request_sha256` | `TEXT` | 可空 | — | — |
| `response_json` | `TEXT` | 可空 | — | — |
| `expires_at` | `INTEGER` | 必填 | — | — |

外键

- `user_id` → `users(id)`，更新 NO ACTION，删除 CASCADE。

索引

- `ix_create_idempotency_expiry` `(expires_at)`，条件 `response_json IS NOT NULL`。
- 主键索引 `(user_id, operation, key)`。

### daily_brief_items

全局简报的来源、排序和展示内容。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `id` | `VARCHAR(36)` | 必填 | — | 1 |
| `brief_id` | `VARCHAR(36)` | 必填 | — | — |
| `category` | `VARCHAR(12)` | 必填 | — | — |
| `title` | `VARCHAR(160)` | 必填 | — | — |
| `summary` | `VARCHAR(400)` | 必填 | — | — |
| `content` | `TEXT` | 必填 | — | — |
| `source_name` | `VARCHAR(100)` | 必填 | — | — |
| `source_url` | `VARCHAR(2048)` | 可空 | — | — |
| `published_at` | `DATETIME` | 可空 | — | — |
| `display_order` | `INTEGER` | 必填 | — | — |
| `created_at` | `DATETIME` | 必填 | — | — |
| `material_id` | `VARCHAR(128)` | 可空 | — | — |

外键

- `brief_id` → `daily_briefs(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- 唯一约束索引 `(brief_id, display_order)`。
- 唯一约束索引 `(brief_id, material_id)`。
- 主键索引 `(id)`。

### daily_briefs

全局业务日简报及发布、重试、租约控制。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `id` | `VARCHAR(36)` | 必填 | — | 1 |
| `brief_date` | `DATE` | 必填 | — | — |
| `timezone` | `VARCHAR(32)` | 必填 | — | — |
| `status` | `VARCHAR(10)` | 必填 | — | — |
| `fetched_at` | `DATETIME` | 可空 | — | — |
| `published_at` | `DATETIME` | 可空 | — | — |
| `created_at` | `DATETIME` | 必填 | — | — |
| `updated_at` | `DATETIME` | 必填 | — | — |
| `scheduled_attempted_at` | `DATETIME` | 可空 | — | — |
| `manual_attempted_at` | `DATETIME` | 可空 | — | — |
| `attempt_id` | `VARCHAR(36)` | 可空 | — | — |
| `lease_expires_at` | `DATETIME` | 可空 | — | — |
| `retry_not_before` | `DATETIME` | 可空 | — | — |
| `last_error_code` | `VARCHAR(32)` | 可空 | — | — |

索引

- 唯一约束索引 `(brief_date)`。
- 主键索引 `(id)`。

### daily_plan_arrangements

Task 在某业务日的独立安排、可空钟点和删除版本。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `id` | `TEXT` | 必填 | — | 1 |
| `user_id` | `INTEGER` | 必填 | — | — |
| `task_id` | `VARCHAR(36)` | 必填 | — | — |
| `arrangement_date` | `TEXT` | 必填 | — | — |
| `time` | `TEXT` | 可空 | — | — |
| `deleted_at` | `INTEGER` | 可空 | — | — |
| `revision` | `INTEGER` | 必填 | `1` | — |

外键

- `task_id, user_id` → `tasks(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `user_id` → `users(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- `ux_arrangements_active` `(user_id, task_id, arrangement_date)`，唯一，条件 `deleted_at IS NULL`。
- `ix_arrangements_task` `(task_id, user_id)`。
- `ix_arrangements_user_day` `(user_id, arrangement_date)`。
- 唯一约束索引 `(id, user_id)`。
- 主键索引 `(id)`。

### data_import_batches

已提交导入批次、预检绑定、摘要、提交回执和覆盖边界。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `id` | `TEXT` | 必填 | — | 1 |
| `user_id` | `INTEGER` | 必填 | — | — |
| `operation_id` | `TEXT` | 必填 | — | — |
| `preview_id` | `TEXT` | 必填 | — | — |
| `file_sha256` | `TEXT` | 必填 | — | — |
| `data_sha256` | `TEXT` | 必填 | — | — |
| `format_version` | `INTEGER` | 必填 | — | — |
| `committed_at` | `INTEGER` | 必填 | — | — |
| `coverage_started_at` | `INTEGER` | 必填 | — | — |
| `result_json` | `TEXT` | 必填 | — | — |

外键

- `user_id` → `users(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- 唯一约束索引 `(user_id, format_version, data_sha256)`。
- 唯一约束索引 `(user_id, operation_id)`。
- 唯一约束索引 `(id, user_id)`。
- 主键索引 `(id)`。

### data_import_keys

源键到目标键的导入映射及导入保护。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `import_id` | `TEXT` | 必填 | — | 1 |
| `user_id` | `INTEGER` | 必填 | — | — |
| `namespace` | `TEXT` | 必填 | — | 2 |
| `kind` | `TEXT` | 必填 | — | 3 |
| `source_key` | `TEXT` | 必填 | — | 4 |
| `target_key` | `TEXT` | 必填 | — | — |
| `protected_revision` | `INTEGER` | 可空 | — | — |
| `protected_until` | `INTEGER` | 可空 | — | — |

外键

- `import_id, user_id` → `data_import_batches(id, user_id)`，更新 NO ACTION，删除 RESTRICT。

索引

- `ix_import_keys_target` `(user_id, kind, target_key, protected_revision)`。
- 主键索引 `(import_id, namespace, kind, source_key)`。

### goal_habits

目标与习惯关联，进度仅供参考。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `goal_id` | `TEXT` | 必填 | — | 1 |
| `habit_id` | `VARCHAR(36)` | 必填 | — | 2 |
| `user_id` | `INTEGER` | 必填 | — | — |

外键

- `habit_id, user_id` → `habits(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `goal_id, user_id` → `goals(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `user_id` → `users(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- `ix_goal_habits_habit_history` `(habit_id, user_id)`。
- 主键索引 `(goal_id, habit_id)`。

### goal_plans

目标与长期计划关联。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `goal_id` | `TEXT` | 必填 | — | 1 |
| `plan_id` | `TEXT` | 必填 | — | 2 |
| `user_id` | `INTEGER` | 必填 | — | — |

外键

- `plan_id, user_id` → `project_plans(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `goal_id, user_id` → `goals(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `user_id` → `users(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- `ix_goal_plans_plan_id_user_id` `(plan_id, user_id)`。
- `ix_goal_plans_goal_id_user_id` `(goal_id, user_id)`。
- `ix_goal_plans_user_id` `(user_id)`。
- 主键索引 `(goal_id, plan_id)`。

### goal_progress_snapshots

按日冻结目标进度及公式版本。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `id` | `TEXT` | 必填 | — | 1 |
| `user_id` | `INTEGER` | 必填 | — | — |
| `goal_key` | `TEXT` | 必填 | — | — |
| `as_of_date` | `TEXT` | 必填 | — | — |
| `captured_at` | `INTEGER` | 必填 | — | — |
| `schema_version` | `INTEGER` | 必填 | — | — |
| `formula_version` | `INTEGER` | 必填 | — | — |
| `payload` | `TEXT` | 必填 | — | — |

外键

- `user_id` → `users(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- 唯一约束索引 `(user_id, goal_key, as_of_date)`。
- 主键索引 `(id)`。

### goal_tasks

目标与任务的直接关联。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `goal_id` | `TEXT` | 必填 | — | 1 |
| `task_id` | `VARCHAR(36)` | 必填 | — | 2 |
| `user_id` | `INTEGER` | 必填 | — | — |

外键

- `task_id, user_id` → `tasks(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `goal_id, user_id` → `goals(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `user_id` → `users(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- `ix_goal_tasks_task_history` `(task_id, user_id)`。
- 主键索引 `(goal_id, task_id)`。

### goals

长短目标、时间范围、分类、状态与提醒。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `id` | `TEXT` | 必填 | — | 1 |
| `user_id` | `INTEGER` | 必填 | — | — |
| `name` | `TEXT` | 必填 | — | — |
| `description` | `TEXT` | 可空 | — | — |
| `time_type` | `TEXT` | 必填 | `'long'` | — |
| `start_date` | `TEXT` | 必填 | `date('now', '+8 hours')` | — |
| `target_date` | `TEXT` | 可空 | — | — |
| `category_id` | `TEXT` | 可空 | — | — |
| `completed_on` | `TEXT` | 可空 | — | — |
| `life` | `TEXT` | 必填 | `'not_started'` | — |
| `confirmation` | `TEXT` | 必填 | `'active'` | — |
| `completed_at` | `INTEGER` | 可空 | — | — |
| `remind_on` | `TEXT` | 可空 | — | — |
| `deleted_at` | `INTEGER` | 可空 | — | — |
| `revision` | `INTEGER` | 必填 | `1` | — |

外键

- `category_id, user_id` → `categories(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `user_id` → `users(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- `ix_goals_category_id_user_id` `(category_id, user_id)`。
- `ix_goals_user_id` `(user_id)`。
- 唯一约束索引 `(id, user_id)`。
- 主键索引 `(id)`。

### habit_checkin_sources

单日打卡的独立、任务或旧来源及撤销审计。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `source_event_id` | `TEXT` | 必填 | — | 1 |
| `habit_id` | `VARCHAR(36)` | 必填 | — | 2 |
| `checkin_date` | `DATE` | 必填 | — | 3 |
| `kind` | `TEXT` | 必填 | — | — |
| `effect` | `TEXT` | 必填 | — | — |
| `released_by` | `TEXT` | 可空 | — | — |
| `user_id` | `INTEGER` | 必填 | — | — |

外键

- `habit_id, checkin_date, user_id` → `habit_checkins(habit_id, checkin_date, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `released_by, user_id` → `audit_events(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `source_event_id, user_id` → `audit_events(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `user_id` → `users(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- `ux_habit_sources_task` `(user_id, source_event_id, habit_id)`，唯一，条件 `kind='task'`。
- `ux_habit_sources_manual` `(user_id, habit_id, checkin_date)`，唯一，条件 `kind='manual' AND released_by IS NULL`。
- `ix_habit_sources_release` `(released_by, user_id)`。
- `ix_habit_sources_event` `(source_event_id, user_id)`。
- `ix_habit_sources_day` `(user_id, habit_id, checkin_date)`。
- 主键索引 `(source_event_id, habit_id, checkin_date)`。

### habit_checkins

单习惯单日的打卡结果、进度数值、并发版本和审计时间。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `habit_id` | `VARCHAR(36)` | 必填 | — | 1 |
| `checkin_date` | `DATE` | 必填 | — | 2 |
| `completed` | `BOOLEAN` | 必填 | `1` | — |
| `created_at` | `DATETIME` | 可空 | — | — |
| `updated_at` | `DATETIME` | 可空 | — | — |
| `user_id` | `INTEGER` | 必填 | — | — |
| `state` | `VARCHAR(8)` | 必填 | `actual` | — |
| `value` | `FLOAT` | 可空 | — | — |
| `revision` | `INTEGER` | 必填 | `1` | — |

约束

- `completed IN (0, 1)`。
- `state IN ('actual', 'expected', 'missed', 'skipped')`。
- `value IS NULL OR value >= 0`。
- `completed` 为 `state == 'actual'` 的投影（仅 `actual` 时为真）。
- `revision` 为正整数并发令牌；无行时客户端 `expected_revision=0`，新行从 `1` 起。

外键

- `habit_id, user_id` → `habits(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `user_id` → `users(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- `ix_checkins_user_day` `(user_id, checkin_date)`。
- 唯一约束索引 `(habit_id, checkin_date, user_id)`。
- 主键索引 `(habit_id, checkin_date)`。

### habit_plan_links

习惯与旧每日独立日程的关系。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `habit_id` | `VARCHAR(36)` | 必填 | — | 1 |
| `plan_id` | `VARCHAR(36)` | 必填 | — | 2 |
| `user_id` | `INTEGER` | 必填 | — | — |

外键

- `plan_id, user_id` → `plans(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `habit_id, user_id` → `habits(id, user_id)`，更新 NO ACTION，删除 RESTRICT。

索引

- `ix_habit_plan_links_plan` `(plan_id)`。
- 主键索引 `(habit_id, plan_id)`。

### habit_rule_versions

同一习惯按生效日保存名称、频率及状态变化。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `habit_id` | `VARCHAR(36)` | 必填 | — | 1 |
| `effective_from` | `DATE` | 必填 | — | 2 |
| `status` | `VARCHAR(8)` | 必填 | — | — |
| `name` | `VARCHAR(30)` | 必填 | — | — |
| `note` | `VARCHAR(60)` | 可空 | — | — |
| `frequency_kind` | `VARCHAR(6)` | 必填 | — | — |
| `weekly_target` | `INTEGER` | 可空 | — | — |
| `created_at` | `DATETIME` | 可空 | — | — |

外键

- `habit_id` → `habits(id)`，更新 NO ACTION，删除 CASCADE。

索引

- 主键索引 `(habit_id, effective_from)`。

### habits

习惯身份、基础字段及软删除。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `id` | `VARCHAR(36)` | 必填 | — | 1 |
| `user_id` | `INTEGER` | 必填 | — | — |
| `name` | `VARCHAR(30)` | 必填 | — | — |
| `note` | `VARCHAR(60)` | 可空 | — | — |
| `created_on` | `DATE` | 必填 | — | — |
| `deleted_at` | `INTEGER` | 可空 | — | — |
| `revision` | `INTEGER` | 必填 | `1` | — |

外键

- `user_id` → `users(id)`，更新 NO ACTION，删除 NO ACTION。

索引

- `ux_habits_id_user` `(id, user_id)`，唯一。
- `ix_habits_user_id` `(user_id)`。
- 主键索引 `(id)`。

### history_coverage

已知历史观察的全局起点。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `id` | `INTEGER` | 主键语义 | — | 1 |
| `started_at` | `INTEGER` | 必填 | — | — |

### history_snapshots

同账号同日期的不可变 D1 快照，v1/v2/v3。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `id` | `VARCHAR(36)` | 必填 | — | 1 |
| `user_id` | `INTEGER` | 必填 | — | — |
| `record_date` | `DATE` | 必填 | — | — |
| `schema_version` | `INTEGER` | 必填 | — | — |
| `payload` | `JSON` | 必填 | — | — |
| `created_at` | `DATETIME` | 必填 | — | — |

外键

- `user_id` → `users(id)`，更新 NO ACTION，删除 CASCADE。

索引

- 唯一约束索引 `(user_id, record_date)`。
- 主键索引 `(id)`。

### milestone_plans

里程碑与长期计划的成果关联。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `milestone_id` | `TEXT` | 必填 | — | 1 |
| `plan_id` | `TEXT` | 必填 | — | 2 |
| `user_id` | `INTEGER` | 必填 | — | — |

外键

- `plan_id, user_id` → `project_plans(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `milestone_id, user_id` → `milestones(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `user_id` → `users(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- `ix_milestone_plans_plan_id_user_id` `(plan_id, user_id)`。
- `ix_milestone_plans_milestone_id_user_id` `(milestone_id, user_id)`。
- `ix_milestone_plans_user_id` `(user_id)`。
- 主键索引 `(milestone_id, plan_id)`。

### milestones

目标内的里程碑、预计日和确认完成时间。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `id` | `TEXT` | 必填 | — | 1 |
| `user_id` | `INTEGER` | 必填 | — | — |
| `goal_id` | `TEXT` | 必填 | — | — |
| `name` | `TEXT` | 必填 | — | — |
| `description` | `TEXT` | 可空 | — | — |
| `expected_on` | `TEXT` | 可空 | — | — |
| `completed_at` | `INTEGER` | 可空 | — | — |
| `deleted_at` | `INTEGER` | 可空 | — | — |
| `revision` | `INTEGER` | 必填 | `1` | — |

外键

- `goal_id, user_id` → `goals(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `user_id` → `users(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- `ix_milestones_goal_id_user_id` `(goal_id, user_id)`。
- `ix_milestones_user_id` `(user_id)`。
- 唯一约束索引 `(id, user_id)`。
- 主键索引 `(id)`。

### plan_habits

长期计划与习惯的关系和可空阶段。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `plan_id` | `TEXT` | 必填 | — | 1 |
| `habit_id` | `VARCHAR(36)` | 必填 | — | 2 |
| `phase_id` | `TEXT` | 可空 | — | — |
| `user_id` | `INTEGER` | 必填 | — | — |

外键

- `phase_id, plan_id, user_id` → `plan_phases(id, plan_id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `habit_id, user_id` → `habits(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `plan_id, user_id` → `project_plans(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `user_id` → `users(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- `ix_plan_habits_phase` `(phase_id, plan_id, user_id)`。
- `ix_plan_habits_habit` `(habit_id, user_id)`。
- `ix_plan_habits_plan` `(plan_id, user_id)`。
- 主键索引 `(plan_id, habit_id)`。

### plan_phases

长期计划内阶段、日期、顺序、生命周期与完成确认。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `id` | `TEXT` | 必填 | — | 1 |
| `user_id` | `INTEGER` | 必填 | — | — |
| `plan_id` | `TEXT` | 必填 | — | — |
| `name` | `TEXT` | 必填 | — | — |
| `start_date` | `TEXT` | 必填 | — | — |
| `end_date` | `TEXT` | 可空 | — | — |
| `position` | `INTEGER` | 必填 | — | — |
| `life` | `TEXT` | 必填 | `'not_started'` | — |
| `confirmation` | `TEXT` | 必填 | `'active'` | — |
| `completed_at` | `INTEGER` | 可空 | — | — |
| `remind_on` | `TEXT` | 可空 | — | — |
| `deleted_at` | `INTEGER` | 可空 | — | — |
| `revision` | `INTEGER` | 必填 | `1` | — |

外键

- `plan_id, user_id` → `project_plans(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `user_id` → `users(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- `ix_plan_phases_plan_id_user_id` `(plan_id, user_id)`。
- `ix_plan_phases_user_id` `(user_id)`。
- 唯一约束索引 `(id, plan_id, user_id)`。
- 唯一约束索引 `(id, user_id)`。
- 主键索引 `(id)`。

### plan_progress_snapshots

按日冻结长期计划进度及公式版本。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `id` | `TEXT` | 必填 | — | 1 |
| `user_id` | `INTEGER` | 必填 | — | — |
| `plan_key` | `TEXT` | 必填 | — | — |
| `as_of_date` | `TEXT` | 必填 | — | — |
| `captured_at` | `INTEGER` | 必填 | — | — |
| `schema_version` | `INTEGER` | 必填 | — | — |
| `formula_version` | `INTEGER` | 必填 | — | — |
| `payload` | `TEXT` | 必填 | — | — |

外键

- `user_id` → `users(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- 唯一约束索引 `(user_id, plan_key, as_of_date)`。
- 主键索引 `(id)`。

### plan_tasks

长期计划与共享 Task 的关系和可空阶段。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `plan_id` | `TEXT` | 必填 | — | 1 |
| `task_id` | `VARCHAR(36)` | 必填 | — | 2 |
| `phase_id` | `TEXT` | 可空 | — | — |
| `user_id` | `INTEGER` | 必填 | — | — |

外键

- `phase_id, plan_id, user_id` → `plan_phases(id, plan_id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `task_id, user_id` → `tasks(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `plan_id, user_id` → `project_plans(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `user_id` → `users(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- `ix_plan_tasks_user` `(user_id)`。
- `ix_plan_tasks_phase` `(phase_id, plan_id, user_id)`。
- `ix_plan_tasks_task` `(task_id, user_id)`。
- `ix_plan_tasks_plan` `(plan_id, user_id)`。
- 主键索引 `(plan_id, task_id)`。

### plans

旧每日独立日程的标题、业务日、时间与勾选。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `id` | `VARCHAR(36)` | 必填 | — | 1 |
| `user_id` | `INTEGER` | 必填 | — | — |
| `plan_date` | `DATE` | 必填 | — | — |
| `title` | `VARCHAR(40)` | 必填 | — | — |
| `time` | `VARCHAR(5)` | 可空 | — | — |
| `done` | `BOOLEAN` | 必填 | `0` | — |
| `deleted_at` | `INTEGER` | 可空 | — | — |
| `revision` | `INTEGER` | 必填 | `1` | — |

外键

- `user_id` → `users(id)`，更新 NO ACTION，删除 NO ACTION。

索引

- `ux_plans_id_user` `(id, user_id)`，唯一。
- `ix_plans_user_date` `(user_id, plan_date)`。
- 主键索引 `(id)`。

### project_plans

长期计划的类型、日期、分类、状态和提醒。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `id` | `TEXT` | 必填 | — | 1 |
| `user_id` | `INTEGER` | 必填 | — | — |
| `name` | `TEXT` | 必填 | — | — |
| `description` | `TEXT` | 可空 | — | — |
| `start_date` | `TEXT` | 必填 | — | — |
| `end_date` | `TEXT` | 可空 | — | — |
| `kind` | `TEXT` | 必填 | — | — |
| `category_id` | `TEXT` | 可空 | — | — |
| `life` | `TEXT` | 必填 | `'not_started'` | — |
| `confirmation` | `TEXT` | 必填 | `'active'` | — |
| `completed_at` | `INTEGER` | 可空 | — | — |
| `remind_on` | `TEXT` | 可空 | — | — |
| `deleted_at` | `INTEGER` | 可空 | — | — |
| `revision` | `INTEGER` | 必填 | `1` | — |

外键

- `category_id, user_id` → `categories(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `user_id` → `users(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- `ix_project_plans_category_id_user_id` `(category_id, user_id)`。
- `ix_project_plans_user_id` `(user_id)`。
- 唯一约束索引 `(id, user_id)`。
- 主键索引 `(id)`。

### task_habits

Task 与已有 Habit 的多对多关系。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `task_id` | `VARCHAR(36)` | 必填 | — | 1 |
| `habit_id` | `VARCHAR(36)` | 必填 | — | 2 |
| `user_id` | `INTEGER` | 必填 | — | — |

外键

- `habit_id, user_id` → `habits(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `task_id, user_id` → `tasks(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `user_id` → `users(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- `ix_task_habits_habit` `(habit_id, user_id)`。
- `ix_task_habits_task` `(task_id, user_id)`。
- 主键索引 `(task_id, habit_id)`。

### task_occurrences

周期槽到真实 Task 的唯一映射及单次覆盖标记。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `task_id` | `VARCHAR(36)` | 必填 | — | 1 |
| `user_id` | `INTEGER` | 必填 | — | — |
| `template_id` | `TEXT` | 必填 | — | — |
| `slot_key` | `TEXT` | 必填 | — | — |
| `template_revision` | `INTEGER` | 必填 | — | — |
| `rule_snapshot` | `TEXT` | 必填 | — | — |
| `instance_overridden` | `INTEGER` | 必填 | `0` | — |

外键

- `template_id, template_revision, user_id` → `task_template_revisions(template_id, revision, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `template_id, user_id` → `task_templates(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `task_id, user_id` → `tasks(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `user_id` → `users(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- `ix_task_occurrences_revision` `(template_id, template_revision, user_id)`。
- `ix_task_occurrences_user` `(user_id, template_id)`。
- 唯一约束索引 `(template_id, slot_key)`。
- 主键索引 `(task_id)`。

### task_template_revisions

周期模板规则和状态的不可变版本。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `template_id` | `TEXT` | 必填 | — | 1 |
| `user_id` | `INTEGER` | 必填 | — | — |
| `revision` | `INTEGER` | 必填 | — | 2 |
| `effective_on` | `TEXT` | 必填 | — | — |
| `event` | `TEXT` | 必填 | — | — |
| `recorded_at` | `INTEGER` | 必填 | — | — |
| `snapshot` | `TEXT` | 必填 | — | — |

外键

- `user_id` → `users(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- `ix_task_template_revisions_user` `(user_id)`。
- 唯一约束索引 `(template_id, revision, user_id)`。
- 主键索引 `(template_id, revision)`。

### task_templates

周期规则、锚定日、可选结束日及运行状态。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `id` | `TEXT` | 必填 | — | 1 |
| `user_id` | `INTEGER` | 必填 | — | — |
| `title` | `TEXT` | 必填 | — | — |
| `description` | `TEXT` | 可空 | — | — |
| `note` | `TEXT` | 可空 | — | — |
| `priority` | `TEXT` | 必填 | `'medium'` | — |
| `frequency` | `TEXT` | 必填 | — | — |
| `anchor_date` | `TEXT` | 必填 | — | — |
| `end_date` | `TEXT` | 可空 | — | — |
| `state` | `TEXT` | 必填 | `'active'` | — |
| `revision` | `INTEGER` | 必填 | `1` | — |
| `deleted_at` | `INTEGER` | 可空 | — | — |

外键

- `user_id` → `users(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- `ix_task_templates_user` `(user_id, state)`。
- 唯一约束索引 `(id, user_id)`。
- 主键索引 `(id)`。

### tasks

同一账号的任务身份、计划与到期、生命周期及执行状态。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `id` | `VARCHAR(36)` | 必填 | — | 1 |
| `user_id` | `INTEGER` | 必填 | — | — |
| `title` | `VARCHAR(40)` | 必填 | — | — |
| `priority` | `VARCHAR(6)` | 必填 | `'medium'` | — |
| `due` | `DATE` | 可空 | — | — |
| `note` | `TEXT` | 可空 | — | — |
| `created_at` | `DATETIME` | 必填 | — | — |
| `updated_at` | `DATETIME` | 必填 | — | — |
| `description` | `TEXT` | 可空 | — | — |
| `scheduled_date` | `TEXT` | 可空 | — | — |
| `category_id` | `TEXT` | 可空 | — | — |
| `life` | `TEXT` | 必填 | `'not_started'` | — |
| `outcome` | `TEXT` | 必填 | `'open'` | — |
| `completed_at` | `INTEGER` | 可空 | — | — |
| `remind_on` | `TEXT` | 可空 | — | — |
| `completion_time_known` | `INTEGER` | 必填 | `0` | — |
| `current_completion_id` | `TEXT` | 可空 | — | — |
| `deleted_at` | `INTEGER` | 可空 | — | — |
| `revision` | `INTEGER` | 必填 | `1` | — |

外键

- `current_completion_id, user_id` → `audit_events(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `category_id, user_id` → `categories(id, user_id)`，更新 NO ACTION，删除 RESTRICT。
- `user_id` → `users(id)`，更新 NO ACTION，删除 RESTRICT。

索引

- `ix_tasks_completion` `(current_completion_id, user_id)`。
- `ix_tasks_category` `(category_id, user_id)`。
- `ix_tasks_user_scheduled` `(user_id, scheduled_date)`。
- `ix_tasks_user_due` `(user_id, due)`。
- 唯一约束索引 `(id, user_id)`。
- 主键索引 `(id)`。

### user_preferences

账号的周首日偏好和更新时间。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `user_id` | `INTEGER` | 必填 | — | 1 |
| `week_start` | `INTEGER` | 必填 | — | — |
| `updated_at` | `DATETIME` | 必填 | — | — |

外键

- `user_id` → `users(id)`，更新 NO ACTION，删除 CASCADE。

### users

账号身份、名称和密码哈希。

| 字段 | SQLite 类型 | 空值 | SQL 默认 | 主键顺序 |
| --- | --- | --- | --- | --- |
| `id` | `INTEGER` | 必填 | — | 1 |
| `username` | `VARCHAR(50)` | 必填 | — | — |
| `nickname` | `VARCHAR(30)` | 可空 | — | — |
| `password_hash` | `VARCHAR(255)` | 必填 | — | — |
| `created_at` | `DATETIME` | 可空 | `CURRENT_TIMESTAMP` | — |
| `updated_at` | `DATETIME` | 可空 | `CURRENT_TIMESTAMP` | — |

索引

- `ix_users_username` `(username)`，唯一。
- `ix_users_id` `(id)`。

## DDL 核对入口

- [迁移入口及启动验证](../backend/app/db/migrations.py)维护从旧结构到目标版本的顺序、事务及结构校验。v14 交付历史和回收，v15 扩展创建及恢复收据，v16 加入数据可移植性底座，v17 包含后续导入约束。每版本精确增量依迁移注册表和 [迁移契约](BACKEND_API_CONTRACT.md#当前版本与部署顺序)。
- 统计约束、软删和历史保全依赖联合外键、索引及触发器共同实现。ORM 声明是应用映射，检查唯一性或并发时还需阅读实际迁移的 CHECK、部分 UNIQUE、触发器和服务事务。
