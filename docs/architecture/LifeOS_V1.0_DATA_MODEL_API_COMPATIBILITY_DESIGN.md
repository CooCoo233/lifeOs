# LifeOS V1.0 数据模型与 API 兼容设计

**架构与兼容契约设计冻结 · 2026-11-18。** 产品第十节 10.1～10.6 已由用户确认。本文第 1～9 节规定工程映射、旧客户端行为和实施验收条件，第 10 节为决议索引。表名、命令字段、索引和事务策略属于工程设计。V1.0 新结构及 `/api/v2` 尚未实施，当前 API 与历史证据仍按各自版本解释。

## 1. 身份边界与四份基线

| 基线 | 可以据此断言的事实 |
| --- | --- |
| Git HEAD `e9c3764` | 已提交实现到 SQLite v5。含独立任务、每日计划、认证会话、手动历史快照、账号周起始日。 |
| 实际开发库 `backend/lifeos.db` | 前阶段只读实测 v5。2 个账号、49 条每日 Plan、2 条独立 Task、9 个 Habit、66 条打卡。2 条 Task 分别为 todo 和 doing，其中一条无截止日。D1 快照和偏好各 0 行。 |
| 未提交工作区 | 程序要求 v9。v6 有创建幂等，v7/v8 有全站 Daily Brief，v9 有 Habit 规则版本、取消打卡保留和同账号 Habit–每日 Plan 关系。启动校验会拒绝上述 v5 文件。 |
| 产品规格 V1.0 | 定义了 Goal、阶段、跨计划共享任务、周期执行、快照与回收等交付目标。产品第十节为六项冻结规则。前阶段的数量是验收样例，其他库必须自行盘点。 |

证据入口覆盖[产品规格](../../LifeOS%20产品规格.md)、[项目状态](../context/PROJECT_STATUS.md)、[版本迁移链](../../backend/app/db/migrations.py)、[每日计划模型](../../backend/app/models/plan.py)、[任务模型](../../backend/app/models/task.py)和[习惯关联模型](../../backend/app/models/habit.py)。

| 身份问题 | 事实与冻结边界 |
| --- | --- |
| 既有 Plan 是什么 | `plans.id` 标识“一位用户在某一天的一条日程”。同日同标题、同一时刻均可有多条。它有自己的勾选值，未记录长期项目身份、任务 ID 或完成时刻。 |
| 长期 Plan | `project_plans` 管理目标、任务、习惯及可选阶段。三类长期计划共用此资源，独立于旧日程。 |
| Daily Plan Arrangement | `daily_plan_arrangements` 的每条记录把一个已存在的 Task 安排到一个上海业务日。它有自己的 ID、日期和可选时刻，无独立勾选状态。旧 `plans` 不迁入此表。 |
| 共享与重复安排 | 长期 Plan 与 Task 多对多，Phase 归属在计划关联上。同一 Task 可安排多日，同日默认至多一条有效安排。提前完成保留未来安排行，待办读取将其排除。周期中的两次独立义务各用一个 Occurrence。 |
| 49 条日程与 2 条 Task | 49 个日程 ID、owner、业务日、时刻、标题、勾选值逐行保留。两条任务保持各自 ID、owner、三态、due 与备注。**可证明的旧 Task–Plan 边为 0**。两个业务日相同、标题相近或列表相邻均不得用作回填依据。 |
| 旧 Habit 边 | v5 没有此表。已有 v9 库原样保留 `habit_plan_links.plan_id → plans.id`，长期计划另用 `plan_habits`。两条关系不互相推导。 |
| 旧 `/api/plans` | 只管理旧日程资源和响应形状。新空间 `/api/v2/plans` 表长期 Plan，`/api/v2/arrangements` 表每日安排。三类资源不能用未标明类型的同一 ID 推断对方含义。详见第 7 节。 |

## 2. 核心实体及 SQLite 列约定

以下为冻结的目标数据字典。共用约定也是表定义的一部分。每个表的专有字段、引用与约束见相应行。`?` 表示允许 NULL，其余核心字段为 NOT NULL。旧列名保持原样。新增的实体 ID 使用服务端生成的稳定 UUID 文本，外键列与父列采用相同类型与 BINARY 排序规则。除 User 等原有整数键外，新 ID／枚举／业务日／载荷为 TEXT，计数、版本、布尔值为 INTEGER；JSON 字段校验 json_valid 并验证预期对象结构。关系用自然复合键时无需另造 UUID。

- **账号归属**。下文 `U` 代表 `user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT`。新业务主表一律有 U、稳定主键和 `UNIQUE(id,user_id)`。记号“→ X”表示 `(x_id,user_id) REFERENCES X(id,user_id) ON DELETE RESTRICT`。必要时给旧父表补同序唯一键。账号 ID 及所有对象身份字段建成后不可改。现有认证表的级联规则维持其既有用途。
- **时间和标量**。业务日使用严格合法的 `YYYY-MM-DD`，事件对外用 ISO UTC `Z`。新增事件列建议统一存 UTC epoch 微秒 INTEGER；现有 DATETIME 经适配器按原 UTC 语义读取。日历日列在 Schema 严格解析，DDL 检查规范格式、年份范围及 SQLite 日期规范化后的往返相等，显式排除解析为 NULL；可空列另行允许 NULL。布尔字段 `CHECK IN (0,1)`。名称非空、去空白，沿用旧接口标题和备注长度。日期区间有两端时须 `end >= start`。
- **可回收对象**。下表标“软删”者含 `deleted_at?`（UTC），原状态与归属保留；事件记录操作者和原因。新可变主对象有 `revision INTEGER NOT NULL DEFAULT 1 CHECK(revision>=1)` 供条件更新。快照、事件、复合键关联不套用此字段组。解除关系产生独立事件。归档、软删和物理回收的操作语义见第 6 节。
- **状态字段组**。`life` 为 `not_started/in_progress/on_hold/archived`，`confirmation` 为 `active/pending/completed`。Goal、Plan、Phase 各自维护这两列与 `completed_at?、remind_on?`，枚举用 CHECK；新对象确认完成才允许有完成时刻。Goal 的实际完成业务日从确认事件按上海时区取值并保留。`needs_review` 由目标日和当前状态派生。规则拒绝完成的判定依据见第 4 节。

| 实体、表及主键 | 核心字段、外键与唯一性 | CHECK、删除行为与设计理由 |
| --- | --- | --- |
| Goal · `goals`，PK id | U、name、description?、time_type、start_date、target_date?、category_id? → categories、状态字段组 | time_type 为 long/short/custom，起日默认上海创建日，三类均可无截止日；区间有效。软删。目标与计划独立。 |
| Milestone · `milestones`，PK id | U、goal_id → goals、name、description?、expected_on?、completed_at? | 完成标志由完成时刻是否为空派生。软删。允许无预计日；用户勾选里程碑，关联 Plan 的状态不能写它。 |
| Plan · `project_plans`，PK id | U、name、description?、start_date、end_date?、kind、category_id? → categories、状态字段组 | kind 为 staged/ongoing/temporary；以类型和日期表达业务区别，阶段独立可选。软删。有子对象或引用时限制物理删除。 |
| Phase · `plan_phases`，PK id | U、plan_id → project_plans、name、start_date、end_date?、position、状态字段组；**额外 UNIQUE(id,plan_id,user_id)** | position 为非负整数；区间有效。软删。启用阶段时在事务内创建一个继承 Plan 当时日期的默认阶段；普通 Plan 无须预造阶段。阶段所属 Plan 不可改。 |
| Task · `tasks`，PK 原 id | 保留 U、title、priority、note?、due?、created_at、updated_at；增 description?、scheduled_date?、category_id? → categories、life、outcome、completed_at?、remind_on?、completion_time_known、current_completion_id? → audit_events。旧 status 在切换后由适配器投影 | outcome 为 open/pending/completed/skipped。优先级 high/medium/low。CHECK 允许三种组合：(completed,known=1,时刻非空)、(completed,known=0,时刻空)、(其他 outcome,known=0,时刻空)。第二种仅供迁入旧 done，普通完成写入口必须提供服务端时刻。completed 时必须指向本账号本 Task 的当前 task.complete 或 B1 基线；其他 outcome 的指针为空。写事务校验事件类型和目标，重开清指针并追加关联事件，历史事件保持只读。软删。多个入口只改这一个执行对象。 |
| 子任务 · `task_steps`，PK id | U、task_id → tasks、name、done、position | 布尔检查、position 非负；父字段只能指向 Task。软删。单层勾选清单，Goal、Plan、Habit 边均不能指向 step。 |
| Habit · `habits`，PK 原 id | 原 U、name、note?、created_on、唯一 (id,U)；加软删标记。`habit_rule_versions` 继续以 (habit_id,effective_from) 为 PK | 日／周、active/paused/archived 仍按有效期投影。保留 v9 对已生效规则的删除保护与基线未知时间。Habit 的生命周期以规则为准。 |
| 旧每日 Plan · `plans`，PK 原 id | 保留 U、plan_date、time?、title、非空布尔 done 及 (id,U) 唯一，扩展软删和版本 | 继续作为旧 API、D1 v1 和 `habit_plan_links` 的日程对象。无 Task FK，旧勾选没有可推定的完成事件。 |
| 新每日安排 · `daily_plan_arrangements`，PK id | U、task_id 非空 → tasks、arrangement_date 非空、time?、软删、revision | 有效行上建立部分唯一索引 `UNIQUE(user_id,task_id,arrangement_date) WHERE deleted_at IS NULL`。允许同任务跨日。无 done 字段，提前完成不删除或挪动安排，改安排也不改 Task 日期。 |
| Category · `categories`，PK id | U、name、name_key、system_key?、archived_at?；UNIQUE(U,name_key)、UNIQUE(U,system_key) | name_key 为服务端统一规范化、非空的匹配名；system_key 仅限 health/study/work/life/finance/creation。按账号初始化六类，自定义行 system_key=NULL。旧引用可读；归档后禁止新分配。软删，仍有引用不得物理回收。 |
| Tag · `tags`，PK id | U、name、name_key、archived_at?；UNIQUE(U,name_key) | 非空，规则同分类。账号内全局扁平复用，无 parent。软删。改名保持 ID，旧快照保留原名。 |
| Task Template · `task_templates`，PK id | U、title、description?、note?、priority、frequency、anchor_date、end_date?、state、revision | frequency 为 daily/weekly/monthly/yearly；state 为 active/paused/archived。日期范围有效。软删。有已生成执行时限制回收。anchor 是重复规则锚点。 |
| Task Occurrence · `task_occurrences`，PK task_id | U、task_id → tasks、template_id → task_templates、slot_key、template_revision、rule_snapshot、instance_overridden（布尔）；UNIQUE(template_id,slot_key) | 每个周期执行是一个 Task 的一对一扩展，task_id 同时是执行 ID。slot_key 为不可变的名义周期槽，按天、ISO 周、年月或年份编码，含频率前缀；template_revision>=1，rule_snapshot 为有效 JSON 对象。状态、实际日期、软删均在 Task。软删不释放槽，恢复同次执行。已生成行的执行语义不依赖重读模板。 |

按上海日历日从模板原始 anchor_date 计算名义槽和本次实际日期。月锚点 29/30/31 在短月夹到月末，下个月再从原锚点算；2 月 29 日年锚点在平年取 2 月 28 日，闰年恢复。槽键与实际日期分离。在同一事务创建 Task 与 Occurrence，重复生成返回已有槽，不遗留额外 Task；改期或软删也不释放槽。频率变更按生效边界分段，不能与已分配周期重叠。

单独编辑实例时持久标记 instance_overridden。批改只触及范围内未来、Not Started、未软删且无实例覆盖的执行；曾完成后重开也保留其执行历史。In Progress、On Hold、Skipped、Completed、已归档及用户单独修改的实例受保护。模板暂停不删除已生成实例。记录暂停和恢复生效边界，恢复后从下一个符合规则的槽继续，默认不补暂停期。GET 只读，生成与批改是显式写事务。

### 关联表字典

下列每张边表均含非空 U；每个端点都按上文复合 FK 引用，端点列均非空。每对端点只保存一条当前边，主键已经实现唯一约束。无额外业务枚举的边不设多余 CHECK。新边的所有 FK 为 RESTRICT。可按另一端及 U 建反查索引，用于进度聚合、删除影响和归属核查。

| 表 | 主键、其他字段及引用 | 用途与删除行为 |
| --- | --- | --- |
| `plan_tasks` | PK(plan_id,task_id)；→ project_plans、tasks；phase_id?；(phase_id,plan_id,U) → plan_phases(id,plan_id,U) | 一条共享 Task 在各 Plan 可有不同阶段。换阶段更新这一行；显式解绑删除这一行并记事件。 |
| `plan_habits` | PK(plan_id,habit_id)；→ project_plans、habits；与 PlanTask 同样的可空阶段复合 FK | 仅表示长期 Plan 对 Habit 的引用。解绑不动 Habit 规则／打卡。 |
| `habit_plan_links`（现有） | PK(habit_id,plan_id)；(habit_id,U) → habits，(plan_id,U) → 旧 plans | 保留已有边和旧查询方向。v9 日程端为 CASCADE；V1 启用物理回收前改为 RESTRICT，显式解除后记事件。旧日程软删原子冻结并移出当前边；可恢复关系和草稿判定见第 6 节 B3。 |
| `goal_plans` | PK(goal_id,plan_id)；→ goals、project_plans | 同一 Plan 可支撑多个 Goal，解绑仅去掉这一条路径。 |
| `goal_tasks` | PK(goal_id,task_id)；→ goals、tasks | 表示直接路径，不将经 Plan 的间接路径预写到本表。 |
| `goal_habits` | PK(goal_id,habit_id)；→ goals、habits | 目标直接参考关系，合并间接路径后按 Habit ID 去重。 |
| `milestone_plans` | PK(milestone_id,plan_id)；→ milestones、project_plans | 仅提供执行安排入口，解绑不改变里程碑完成结果。 |
| `task_habits` | PK(task_id,habit_id)；→ tasks、habits | 提供完成时的候选勾选项。解绑保留过去完成动作的结果。 |
| `goal_tags`、`plan_tags`、`task_tags` | 分别 PK(goal_id,tag_id)、(plan_id,tag_id)、(task_id,tag_id)；分别 → goals/project_plans/tasks，均 → tags | 三张具体关系表，可由数据库直接验证两端。每个对象的主分类由自身一个可空 FK 保证至多一个。 |

SQLite 遇到可空复合 FK 中任何一列为 NULL 会跳过该 FK。因此 PlanTask/PlanHabit 除阶段 FK 外，**始终另设** `(plan_id,user_id)` 和 `(task_id,user_id)` 或 `(habit_id,user_id)` 两条非空 FK。例：甲账号的 Plan A 引用乙的任务必须失败；甲的 Plan A 引用同为甲所有、实属 Plan B 的 Phase 也必须失败；有效的 Plan A 与 Task 在 phase_id=NULL 时须成功。写 API 在事务内同时按 CurrentUser 查询两端，未知和越权均返回 404。数据库复合约束独立承担最后校验。

## 3. 日期、事件与打卡来源的数据字典

| 名称 | 存储、归属及可空语义 |
| --- | --- |
| Scheduled Date | `tasks.scheduled_date?` 表示计划执行的日历日，允许缺省和更改。修改它不新增安排、不改截止日。 |
| Arrangement Date | `daily_plan_arrangements.arrangement_date` 是新任务安排日。原每日 Plan 独立沿用 `plans.plan_date`。 |
| 事件业务日 | `task.complete.business_date` 由服务端把本次真实 completed_at 转为 Asia/Shanghai 得出。Task 完成命令不接收覆盖统计日的 execution_date。Habit 独立历史补记仍明示目标日并走 v9 校验。 |
| Due Date | `tasks.due?` 继续表示截止日，无值表示未设期限。与 scheduled_date 独立，也可以与所有安排日不同。 |
| Completed At | 服务端确认任务完成的 UTC 时间戳。每次真正完成各有一个事件。重新打开只清当前完成投影，事件留存。迁入旧 done 可以只有状态、没有此时间。 |
| Recorded At | 每条事件由服务器赋予的写入时刻。正常实时完成时等于该次 completed_at。创建／编辑的 updated_at 只表示记录被改动。 |

上海 11 月 18 日安排、19 日完成，只能在 19 日取得一个实际完成事件。旧日程勾选和旧 done 只证明观察到的状态，不能反推出哪一天完成。

| 实体及表 | 主键、关键字段、外键与唯一性 | CHECK、删除行为及理由 |
| --- | --- | --- |
| 操作事件 · `audit_events` | PK id（操作 UUID）、U、event_type、subject_kind、subject_key、business_date、recorded_at、actor_kind、request_hash、result_json、before_json?、after_json、related_event_id? → 同账号事件；UNIQUE(id,U) | event_type 和 subject_kind 按本批支持动作列举，actor_kind=user/system/migration；JSON 必须有效。task.complete 的不可变结果含实际 UTC completed_at 及对应上海业务日，task.reopen 的 related_event_id 指向被重开的完成事件或首次旧基线；基线不填完成时刻。subject_key 是发生时冻结的标识，服务端从已授权对象生成；保留活源的依赖另见第 6 节。用触发器禁止普通 UPDATE/DELETE。既是审计记录也是已提交命令的幂等收据。系统评估可提议待确认，actor=system 不得产生用户确认完成。 |
| 打卡当前结果 · `habit_checkins`（扩展） | 保留 PK(habit_id,checkin_date)、completed 和可空的 created_at/updated_at；保留 v9 触发器。提供复合父键供来源引用，增 U 并从 Habit 确定性回填，FK(habit_id,U) → habits，UNIQUE(habit_id,checkin_date,U) | 沿用布尔检查及禁止硬删。取消仍是一行 completed=false。增来源能力后，所有打卡入口共享同一事务服务；不对同一 Habit 日重复计数。 |
| 打卡来源 · `habit_checkin_sources` | PK(source_event_id,habit_id,checkin_date)，U；复合 FK → 本账号事件及本账号打卡日；kind、effect、released_by? → 本账号事件。kind ∈ manual/task/legacy，effect ∈ generated/supported | generated 表示本次实际让该日从未完成变为完成（含首次插入）；supported 表示确认使用已有完成结果。保留被解除行，只允许 released_by 从 NULL 改为一次撤销事件 ID，禁止删除／复活。按 (U,habit_id,checkin_date) 索引；部分唯一索引保证每个 Habit 日至多一个未释放的 manual 来源。另设 `UNIQUE(user_id,source_event_id,habit_id) WHERE kind='task'`，已释放也不释放唯一性。任务来源的 checkin_date 必须等于完成事件冻结的上海业务日。任务身份取自已校验的 task.complete 事件，触发器检查 kind 与事件类型一致。 |
| 手动日快照 · `history_snapshots` | 复用 PK id、账号 FK、UNIQUE(user_id,record_date)、schema_version、payload、created_at。v1/v2 写入共用原日期唯一键 | 新写入用 CHECK 范围和 JSON 校验，旧正文先验证、原样保留。普通路径禁止改写／删除；未来账号删除不能绕过引用保护。详情与兼容视图见第 7 节。 |
| Goal 进度快照 · `goal_progress_snapshots` | PK id、U、goal_key（冻结 ID）、as_of_date、captured_at、schema_version、formula_version、payload；UNIQUE(U,goal_key,as_of_date)。可按 (U,goal_key,as_of_date) 查询 | schema_version 与 formula_version 为正整数，payload 为有效对象。只追加，禁止覆盖。以 Goal 在采样时的同账号权限写入，持久依赖见第 6 节。源消失后用冻结 ID 和名称查趋势。 |

幂等收据按账号读取。客户端提供稳定操作 UUID；未知是否提交时用原 ID、原目标和原参数重发。相同签名原样返回首发结果，签名包含动作、目标及调用方给出的日期、勾选和撤销选项；服务器首次确定的 completed_at 和上海日保存于收据，重放不重新计时；不同签名返回 409。外部传入的操作 ID 不能读取其他账号收据。在分配 ID 冲突时不给出外账号信息。批量关联或打卡可以由一个完成事件承载多项结果；同一事务写入收据、业务行与来源行。认证刷新和现有 REL-004 创建重放仍使用各自原有机制。

## 4. 生命周期、完成与撤销事务

| 对象或操作 | 接受的动作与状态变化 | 事务与审计要求 |
| --- | --- | --- |
| Goal / Plan | 创建默认 not_started、active。开始、暂停、归档、恢复只动 life；用户确认完成才置 confirmation=completed。到目标日未完成的 Goal 在详情派生 Needs Review。 | 拒绝待确认使对象回到进行中并清除待确认；同一组依据在无新变化时不应立即重复提议。用事件中的条件摘要比对。忽略仅变更 remind_on，默认 7 天，可自定；恢复再评估。记录前后状态与用户选择。 |
| Phase / Plan | Phase 有任务且全部完成，或到了结束日期，可提议待确认。空任务集不能以“全部完成”触发。启用阶段的 Plan 在所有有效阶段达到系统条件时可待确认，阶段 pending 可计入。 | 确认 Plan 不改任何 Phase 或 Task。Plan 完成后抑制阶段主动提醒；允许在详情处理。Phase 完成不迁走未完成 Task，转移需显式命令并修改对应 PlanTask。 |
| Goal 触发 | 仅有里程碑时全部完成；仅有 Plan 时所有 Plan 达系统条件；两类都有时满足任一组；两类均空不触发。 | 忽略 Habit。暂停或归档时不主动置顶或改确认态。进度贡献与提议分开计算。零有效贡献不触发自动完成，系统提议或百分比均不能当作用户确认。 |
| Task | start/hold/archive 改 life；complete 将 outcome 置 completed、记录 completed_at；reopen 指向当前完成依据（普通完成事件或下述旧 done 专用基线）并清除当前 completed_at。skip/restore-skip 各有事件，restore-skip 明确恢复到未开始或进行中。 | 父 Task 的有效子项非空且全部完成仅进入 pending，用户可提前确认。可见主状态先按归档／暂停、再按完成／跳过、最后按 life 展示，并单独返回结果和待确认徽标。旧事件保留。soft-delete/restore-from-trash 与 restore-skip 各自独立。 |
| Habit | 沿用 v9 按 effective_from 生效的 active/paused/archived 规则；draft 仍由尚无当前规则派生。 | 打卡校验**目标日**有效规则、频率和非未来日期。weekly 按现有分段计数并封顶，不向每日义务分母追加 weekly。取消保留原日与审计时间。 |

**写入顺序。** 用同一请求 Session 结束鉴权产生的只读事务，在 `BEGIN IMMEDIATE` 内先查重放收据，再读本人对象、版本、引用和状态；校验、事件、当前状态、选中打卡及其来源在一次提交内完成。重复相同操作成功重放；不同操作对同一旧 revision 竞争只允许一个生效，过期返回 409。临时锁忙返回可重试的 503，结果未知时先按原操作 ID 查询。没有选中 Habit 的完成同样生成事件。

**B1 · 旧 done 的首次重开。** 每个迁入的旧 done 在同一事务登记一条同账号、同 Task 的 `migration.baseline`，记录“迁移时观测为 done”，冻结原 ID、原状态和未知完成时刻。用事件 ID 作为当前完成依据（completion-options 返回 target_completion_id、类型 legacy_baseline、completed_at=null）。它不是 Completion Event，不产生打卡来源，也不进入任何日期的实际完成量。

首次 reopen 仅在该任务仍是这条基线所代表的 completed、revision 匹配且没有后续有效完成事件时，接受此基线 ID，写独立 task.reopen、清当前完成态和指针；以指向基线的重开事件记录它已被消费，基线本身保持只读。无可撤销 Habit 项。在旧接口中对 done → todo/doing 的 PATCH 使用同一适配，保留请求指定的目标状态。原 operation_id 可重放，已消费的基线或其他任务的事件不能再开；再次完成由新 Completion Event 提供真实时刻。禁止用 updated_at、迁移时刻或重开时刻回填 completed_at。

**10.4 来源事务与 B2 独立取消。**

1. complete 接受 operation_id、expected_revision 和 selected_habit_ids（允许空数组）。服务端读取一次 UTC 实际完成时刻，派生上海日期，再按当前 Task–Habit 边、账号、v9 当日有效规则预校验选项。工程契约采用原子提交；不合法返回逐项原因，用户可改选后提交新命令。网络重试重放首发时刻和结果，跨午夜也不改日。
2. 以 (habit_id,checkin_date) 取得当天唯一打卡行，从未完成变为完成记 generated，已完成记 supported。不同 Task 的操作各留一条来源。除第 3 节任务来源唯一索引外，以同账号事件外键和写入校验保证动作类型、目标 Habit 和日期一致。
3. 用户独立打卡留 manual 来源，迁入的已完成打卡留 legacy（原来源未知）；两者均受 Task 撤销保护。重复相同手动操作只重放原结果。 用户在已由 Task 完成的日期显式手动确认时，若尚无有效 manual 仍登记独立来源，即使日结果本来就是 true。
4. task.reopen 默认 keep，保留当天的结果及原来源。显式选择 undo_habit_ids 时只能释放目标完成事件在选定 Habit 日的有效来源。仍有其他任务、manual 或 legacy 来源时维持 true；最后一个来源被显式解除时置 false。原记录及已释放来源均保留。重开其他 Task 或重放旧请求均不能撤销后续新来源。
5. **从 Habit 页取消**是用户直接修改该日结果的独立命令，与重开 Task 的选择权区分。按 owner 和目标日校验，在同一事务将当时所有有效依据标记由本次 habit.cancel 结束，并将当天行置 false，保留各原事件、来源种类及取消 ID。只有一个已重开保留的 generated 来源也可取消。仍完成的 Task、GET、刷新或旧完成请求重放都不能重建打卡。只有后续真实的新打卡／新完成操作才能建立新来源；旧事件无权清除它。旧 v1 布尔 PUT 使用同一服务；同值重放不制造取消事件，v2 依 operation_id 精确去重。

## 5. 统计、实时 History 和冻结口径

**Plan 的任务进度。** 在同一账号、同一观察时点，从当前 PlanTask 边得到不同 task_id。以第 4 节可见主状态分类：Completed 贡献 1/1（分子/分母），Not Started、In Progress、On Hold 各贡献 0/1，Skipped、Archived、软删不计入。父任务的子项不另计，Habit 不计权。Plan 的用户完成确认与任务比例分别返回。

**Goal 的有效集合。** 先按当前账号与观察时点筛出有效路径，再按 (贡献类型,实体 ID) 去重。直接 GoalTask 和经 GoalPlan → PlanTask 的共享任务取并集。一条间接路径经过软删或已归档 Plan 时不支撑当前活跃目标；同一 Task 若仍有有效直连或另一有效 Plan 路径就计一次。保留各条路径及排除理由。这是当前视图的工程筛选规则，冻结快照用自己的历史路径。

独立 Milestone 权重为 1，已完成为 1/1，未完成为 0/1；仍有 Plan 关联的 Milestone 只展示检查点。对每个有效 Plan **先数现存任务关联，再过滤任务状态**：有边即不另给 Plan 权重，即使所有任务均被排除；确实无 Task 边且用户已确认 Completed 才计一个 taskless_plan（1/1），pending 不贡献该单位。Plan 内任务不因计划确认而改变。Habit 只作参考。返回 done、total、rate、formula_version 与贡献明细。分母为零时 rate=null，显示「暂无可统计事项」，不触发自动完成。

**计数样例。** P1={T1,T2}、P2={T1}，Goal 又直连 T1。T1 完成、T2 暂停，两计划各为 1/2、1/1。独立且已完成 M1 加 1/1，Goal 为 2/3；若 M1 已关联 P1，则为 1/2。再加入用户确认完成、确实无任务的 P3 后为 2/3。若 P3 只是 pending，或 P3 有边但全是 Skipped/Archived，均不额外加权。所有值均由贡献明细推出。

**每日任务的三个读数。** 取上海日 d 的起点及下一日零点作为半开区间，边界转为 UTC 比较。今天截至查询时刻，过去截至当日结束。

- **计划候选与到期列表。** 计划候选只取 scheduled_date=d 或 arrangement_date=d 的 Task，按 task_id 去重并回显 scheduled/arrangement 来源。due=d 单列到期，可共用展示标记，但不因此增加计划分母。未完不顺延。
- **计划完成率。** 重建 d 当时有效的任务、计划日和安排关系（安排新增、改期、取消及任务状态的事件均留存前后值）。已在 d 之前完成且进入 d 时仍为完成的任务保留安排历史，退出 d 待完成分母。当日安排、当日完成计 1/1；当日未完成计 0/1。用当时有效状态而非今天的状态判断；后一天的完成、重开或改期不能反写已结束的计划日。缺历史依据返回 unknown_count 和原因，不能制造精确的过去比例。
- **实际完成量。** 按真实 task.complete 事件的 completed_at 换算上海日计数，操作重放只算一次。可另给 distinct_task_count，重开留独立事件；迁移基线不算完成事件。11 月 18 日安排、19 日完成，18 日仍是 0/1，19 日实际量 +1。无安排完成也只增加实际量。仅有 Due 的任务进入到期清单。
- Dashboard 和 History 共用上述 v2 读数；旧每日 Plan 自有勾选和 v9 Habit 日／周指标各自列示，不把独立日程或周目标当成 Task。上海当日的 Daily Brief 维持既有全站内容。v1 客户端的到期任务、旧日程与 D1 统计按第 7 节原契约读取。

**实时 History** 查询本人原始记录与事件，区分事件业务日、UTC 记录时间、变更前后和当时名称。按日期／模块／类型筛选，按 `(recorded_at,id)` 游标稳定分页。用户修正错误追加引用原事件的 correction，当前投影展示纠正及其记录时间，历史计划日的截止视图排除日后写入，已保存快照保留原结果。未记录过的旧操作返回“历史未知”。

**Goal Progress Snapshot** 需冻结 goal_key 与当时名称、采样业务日和 UTC 时刻、上海时区、schema/formula_version、当时生命周期／确认、综合 done/total/rate、分项及缺失值。payload 保存每条贡献的类型、稳定 ID、当时名称、状态、分子／分母增量、排除理由；保存直接路径、各 Plan/Phase 的当时名称与归属、里程碑连接、去重决策、仅供参考的 Habit 及空 Plan 的处置。历史展示可仅用 payload 解释上述 2/3。建议按上海业务日定点采样，每个 Goal 每日最多一份，捕获时读同一事务视图；周／月取该期已有日样本中最后一次观测并同时给出实际采样日。缺样留空，迟到的采样不能以当前状态回填昨天。公式变更从新快照起生效。趋势只读冻结样本。

## 6. 删除、恢复、引用与 SQLite 约束

**删除流程。** 返回按类型分组的引用摘要、每项 owner 校验结果、可否解绑／软删、阻止回收的原因和当前 revision。软删除仅隐藏明确选中的对象。Plan 仅空或已归档时进入删除流程，拟连带软删的对象须逐项确认、已归档且无其他有效引用。活动共享对象只允许用户显式解除当前关系。仍存在的业务边（包括指向归档或回收站行）仍阻止物理回收。旧日程的适配专见 B3。恢复只恢复选中的对象；所引对象仍在回收站时提示其状态，同日有效安排等唯一性冲突返回 409，不能私自改日期、复活另一对象或丢弃历史。

**物理回收。** 只接受用户显式的最终回收命令。软删时写 UTC 的 deleted_at，最早资格时间为该时刻加满 30 天，按上海时区显示；满期只显示可申请，尚未实际回收仍可按原 ID 恢复。无后台清除任务。在 BEGIN IMMEDIATE 内重读 owner、revision、软删状态和最早资格，复查全部业务引用（含回收站）、可撤销业务操作和历史保全。检查通过才原子写回收审计并删除，否则整体回滚。恢复、新建关系与回收竞争必须串行，FK RESTRICT 作最后屏障。Phase、Milestone 等独立子对象不能被级联删除。保留 v9 已生效规则和打卡保护；D1 对 users 的旧 CASCADE 必须收紧为 RESTRICT 或等效触发器，防止账号操作抹去历史。

**各类依赖与释放条件。**

| 引用或载体 | 是否阻止用户最终回收 | 要保留或释放的证据 |
| --- | --- | --- |
| 当前业务边、父子引用、模板执行、必要的可撤销操作 | 是，包含回收站中仍有效的 FK | 显式解绑或完成业务释放后重查。不可用去掉外键来取得回收资格。 |
| D1 v1/v2、Goal 趋势快照、已封存的审计与幂等收据 | 自足内容不要求原实体永远在库 | 按账号冻结原 ID、名称、时间、状态和当时路径，独立按版本读取。审计间的操作引用保留。若历史不自足且无法安全解释，拒绝回收并记录原因。 |
| Habit 打卡来源与规则 | 仍需要活的 Habit／打卡行时阻止回收 | 沿用 v9 保护。来源引用事件和唯一 Habit 日，不通过快照字面 ID 制造新的永久业务引用。仅未来规则的未生效草稿另见 B3。 |

**B3 · 旧日程删除和 Habit 草稿。** v9 删除旧日程会解除其 habit_plan_links；V1 把物理删除改为软删，但保留同一可见语义。在同一事务冻结每条边的 owner、两端 ID、当时名称和删除操作 ID，再显式移除该日程的当前边并软删日程。历史描述不作为当前 FK。保留其他日程／长期 Plan 的有效边，也不更改 Habit 状态。恢复原 ID 时，只能恢复仍有两个有效端点、未被后来显式解绑的原边；端点已回收时保留历史说明，不重建对象。恢复、解绑和再次删除按操作次序判定，不能复活已明确移除的边。

沿用 v9 草稿条件：从未生效、无打卡、无当前计划关联；V1 再检查新增的其他有效业务引用。只存在已删除日程的历史说明不构成阻塞。旧 DELETE 草稿满足条件返回 204 并进入回收站。在草稿软删事务内按上海日再次确认规则仍全部在未来，把完整规则版本、原键和生效日冻结进删除事件，再从当前规则表显式移出。这样保留期内经过原定生效日，不会因 v9 的保史触发器制造永久引用。恢复时使用原 Habit ID 和冻结规则，在恢复事务内校验并重建时间线；历史读以删除／恢复区间区分，不为回收站期间虚增执行义务或打卡。最终回收仍需用户主动、满 30 天并重验。已生效规则、打卡或其他有效业务引用继续阻止回收。隔离样例应复现旧用例的顺序：删除旧日程 A、显式解除草稿与 B 的关联、删除草稿，再分别验证恢复和最终回收。

**DDL 验收。** 每个连接开启 foreign_keys。父表唯一索引必须与复合 FK 的列序、数量及排序规则匹配，子端为每种反查建立索引。SQLite 的 CHECK 不能查询其他表，使用 FK 检查 owner 和 Phase；对“禁止给已归档的分类建新引用”“不能给已软删对象新增边”用 INSERT/UPDATE 触发器和事务服务双层校验。旧关系仍可读取和解绑。加上快照／事件不可改写、身份不可迁移、来源只释放一次的触发器。在自定义迁移中登记和逐项检查触发器 SQL、列、PK、FK、CHECK 及索引；仅靠 SQLAlchemy metadata 无法部署这些约束。

## 7. API 版本及前端兼容

### 旧 API 的承诺

| 现有契约 | 新后端适配与兼容边界 |
| --- | --- |
| `GET/POST /api/plans`、`PATCH/DELETE /api/plans/{id}` | 所有列表和按 ID 操作只访问当前账号未软删的旧 plans 日程。GET 保留 date 或成对的 start_date/end_date、原排序及无 time 时省略字段。POST 仍只需 date/title 和可选 time，201、done=false。PATCH 保留 title/time/done 的省略和置空语义，不能改日期；不操作长期 Plan 或关联 Task。DELETE 对外仍为 204、随后列表不可见，内部改为软删；这是明确的存储语义变更。 |
| `GET/PUT/DELETE /api/habits/{id}/plans…`、`GET /api/habits?plan_id=…` | 参数与返回 ID 始终解释为旧每日对象，包括反查。两种方向只访问当前旧边和未软删的旧日程。软删后边转历史，直接访问返回 404；草稿删除 204 或有有效引用时 409。按第 6 节 B3 处理恢复。原 v9 rule/stats/weekly-progress DTO、取消记录读取和历史生效区间沿用。 |
| `GET/POST /api/tasks`、`PATCH/DELETE /api/tasks/{id}` | 查询排除软删 Task。GET 返回已有固定 DTO 和三态，仅在可以完整表达时使用。POST/PATCH 的 title、priority、note、due（可显式 null）和排序保持。todo→not_started/open，doing→in_progress/open，done→completed。迁入 done 的首次重开使用 B1 基线。已在目标状态的重复 PATCH 不产生第二次完成事件。旧接口未带 operation_id 时在首次真实状态迁移时由服务端分配；不能对跨越后续用户更改的迟到旧请求承诺 exactly-once。旧写协议未提供 Habit 选择，不能替用户勾选；旧客户端可表达的写入走同一命令服务、选项为空。DELETE 映射为对本人对象的软删。 |
| `POST /api/{habits,plans,tasks}` 创建幂等 | 保留 Idempotency-Key、规范化指纹、24 小时窗口及原 DTO 重放，冲突 409、过期 410。迁移前产生的 response_json 原样重放；新字段或新操作不复用旧 operation 名与指纹。 |
| `POST /api/history/snapshots`、`GET /api/history/snapshots/{date}` | 旧 GET 的成功响应永远返回 v1 可解析正文。旧 POST 仍由服务端在写事务内生成 v1、每账号日期只存一次，确有重复为 409、未来日期为 422；不可表示的首次保存按下文返回 406。已保存旧行不补字段、不升级 JSON。 |
| Auth、Settings、Daily Brief | 会话、偏好与上海当日全站简报契约延续；周起始日继续仅影响月历。不得把私人执行记录写入共享简报、共享缓存或简报发布表。 |

**旧客户端无法表达新状态时。** 三态 Schema 与前端枚举校验都是现存契约。采用两段发布：先升级后端并保持账号处在旧写能力，再部署能读写 v2 的前端。启用该账号的扩展 Task 能力之前，新旧客户端可以混用三态。启用后，旧 Task 列表如不能完整表示当前集合，整次返回 409，提示升级、保留客户端原缓存；不悄悄漏行，也不把 skipped/archived 映成 todo。旧客户端对含扩展状态、子任务待确认或需联动确认的资源发起不安全写入同样返回 409。优先用一次部署的能力开关分批切换，只有确需账号分批时才给账号增加开关列。正式启用前验证旧客户端的错误与升级指引。旧日程 API 和已冻 v1 详情可继续独立使用。切换前后晚到的写入必须重查当前状态；旧 API 不承诺它从未支持的并发版本检查。

**D1 两版共存。** snapshot.schema_version 与数据库版本、formula_version 独立。同账号同日唯一，v1/v2 POST 并发时只有一个提交。旧 GET 已存 v1 永远按原 ID、record_date、schema_version、created_at、record 和 summary 返回冻结 payload，不查实时源。跨版本 GET 也按保存版本解码。旧 POST 和 v2 中保存的 v1 兼容投影只读取当时未软删的旧 plans、原 v1 到期日三态 Task 和旧 Habit 投影，使用 v1 排序、舍入、零分母及字段省略规则；不混入 project_plans 或 daily_plan_arrangements。若 v2 可生成完整旧投影，保存时从同一事务视图一并冻结；旧 GET 直接读此副本。

**不兼容发布门禁。** 对已有 v2 而无完整 v1 投影的日期，旧 GET 返回 406 和字符串 detail 提示升级。旧 POST 对真正已存在的快照返回原重复保存 409；对首次请求但无法完整生成旧 DTO 的日期，在写入前返回 406，不能伪报已有。新前端分别处理 406 和重复保存 409，只有真实重复才核对原快照。现有旧 Store 对出错会再次读取，首次保存若读到空会鼓励重试，因此须先发布能显示升级提示的兼容前端，或在入口强制客户端升级，再开启会产生不可表示数据的写能力。保留可读的历史 v1，即使账户后来启用 v2 也不降级或改写。

证据为[现行 API 契约](../BACKEND_API_CONTRACT.md)、[计划 Schema](../../backend/app/schemas/plan.py)、[Task Schema](../../backend/app/schemas/task.py)、[D1 冻结设计](../features/history/DESIGN.md)与[客户端响应校验](../../frontend/src/utils/apiClient.ts)。

### 新 API 冻结契约（目标版本）

下列路径省略 `/api/v2`。POST 创建返回 201，读与普通更新返回 200，幂等关系写／解绑成功返回 204。命令写入使用明确的 operation_id、expected_revision 和 UTC 结果；只读查询不得触发生成周期实例或补历史。私有 DTO 不接受调用者提供 user_id。列表按账号隔离，实时与冻结数据分别缓存。

| 资源 | 方法、路径、关键请求 | 响应或并发约束 |
| --- | --- | --- |
| 对象与生命周期 | `GET/POST /goals`、`/plans`、`/tasks`；`GET/PATCH /{collection}/{id}`；`POST /{collection}/{id}/actions`。`POST /plans/{id}/phases`、`/goals/{id}/milestones`、`/tasks/{id}/steps` | 读出独立维度、revision、可执行动作。创建 Goal 仅必填名称，服务端提供默认状态、业务起日与时间类型（建议 long）。带阶段开关的创建原子完成默认 Phase。子对象读改按其 owner 与父对象限定。actions 显式区分 confirm、decline、snooze、pause、archive、resume 等。 |
| 当前关系 | `PUT/DELETE /plans/{p}/tasks/{t}`、`/plans/{p}/habits/{h}`；`PUT/DELETE /goals/{g}/{plans,tasks,habits}/{id}`、`/milestones/{m}/plans/{p}`、`/tasks/{t}/habits/{h}` | Plan 关系 PUT 的 {phase_id:null} 表示直接归入 Plan，非空须同 Plan；对整条边作替换。重复 PUT 不重复计权。GET 对应集合返回两端 ID、phase_id 和状态。修改阶段按预期旧值或父 revision 拒绝并发覆盖。 |
| 每日任务安排 | `GET/POST /arrangements`、`PATCH/DELETE /arrangements/{id}` | POST 必须含 task_id、arrangement_date，可选 time，不接收独立 done。按 owner 校验 Task。同日有效重复或恢复撞期返回 409，跨日各有安排 ID。历史查询保留提前完成后的未来安排，待办投影排除。改安排不改 Task 日期。 |
| 完成与重开 | `GET /tasks/{t}/completion-options`、`POST /tasks/{t}/actions`、`GET /operations/{operation_id}` | complete 传 operation_id、expected_revision、selected_habit_ids；服务端生成 completed_at 和上海业务日。reopen 传 target_completion_id，默认 keep，显式撤销传 undo_habit_ids。选项说明目标是完成事件或迁移基线。返回 task_revision、event_id、业务日期和各项 generated/supported/reverted/retained 及原因。 |
| 打卡 | `PUT /habits/{h}/checkins/{day}` | 新 DTO 明确手动确认／取消，返回当前完成值、来源摘要、业务日期和操作 ID，兼容入口经同一服务。服务端依 v9 目标日规则校验；显式手动取消可结束当日全部有效来源并保留审计，见 B2。 |
| 分类、标签 | `GET/POST /categories`、`/tags`；`PATCH /categories/{id}`、`/tags/{id}`；`PUT/DELETE /{goals,plans,tasks}/{id}/tags/{tag_id}` | 主分类经单项 PATCH，显式 null 解除。GET 默认排除归档候选；详情保留既有引用。重命名按稳定 ID 更新实时名称。 |
| 模板与执行 | `GET/POST /task-templates`、`PATCH /task-templates/{id}`、`GET /task-templates/{id}/occurrences` | 写入锚日、基础频率；编辑显式 scope=current/current_and_generated_unfinished/future 和边界执行 ID。current 只改该执行并标记覆盖；批量只改未来未开始且无实例覆盖的执行；返回实际修改与保留的执行 ID／计数。并发生成由 UNIQUE(template_id,slot_key) 兜底。 |
| 统计与历史 | `GET /daily-summary?date=…`、`/plans/{id}/progress`、`/goals/{id}/progress`、`/goals/{id}/progress-snapshots`、`/history/events`；`GET/POST /history/snapshots…` | 响应给出统计口径版本、业务日、分子分母、unknown_count 和去重原因。Goal 趋势按冻结 ID 与账号查询，即便主表已回收。日快照 POST 只接收日期；v2 分列计划日完成率、到期事项、按真实完成时刻归属的事件数。 |
| 回收站 | `GET /{collection}/{id}/delete-impact`、`DELETE /{collection}/{id}`、`GET /recycle-bin`、`POST /recycle-bin/{kind}/{id}/restore` 或 `POST /recycle-bin/{kind}/{id}/purge` | DELETE 软删。响应含原 ID、deleted_at、eligible_at、阻塞引用。仅用户显式 POST purge 可最终回收，携 operation_id 和 expected_revision；未满 30 天、已有引用或版本改变返回 409，认证与归属按通用约束。恢复沿用原 ID。先按账号、操作 ID 和请求签名查收据，成功回收后同一请求重放仍返回原结果。无定时物理回收。 |

例如 `PUT /api/v2/plans/P1/tasks/T1` 提交 `{"phase_id":"F1"}`。F1 属于 P1 且同账号，提交后仅有一行 (P1,T1,F1)；重复提交仍一行。改为 `{"phase_id":null}` 只将该边移出阶段。若同一任务也属于 P2，操作不影响 P2 的阶段。示例 ID 为便于阅读的代号。

完成请求示例为 `{"action":"complete","operation_id":"<操作 UUID>","expected_revision":7,"selected_habit_ids":["H1","H2"]}`。若 H1 当天首次完成、H2 此前手动完成，响应给出 `task_revision=8`，generated 含 H1，supported 含 H2，各项都返回 checkin_date。原请求重试仍返回这份结果。重开默认保留，可选择撤销本次来源；即使 H1 后来被手动确认，重开也保留该日完成并说明独立来源。同账号其他 Task 的完成事件不能作为 target_completion_id；B1 仅允许本 Task 的当前迁移基线。完成、重开、纠错及来源释放均须检查被引用事件的目标、动作、有效次序和本次允许的 Habit 日集合。

公共错误语义为认证失败 401、越权或资源不存在 404、当前版本／状态／引用冲突 409、非法字段／日期 422、锁忙 503。前端先检查 HTTP 状态再解析对应版本的 DTO。v2 请求支持区分“未加载、无数据、未知、零值”；换账号清缓存，以 Task/Arrangement/Plan 各自 ID 为缓存键。一个 Task 完成后失效其各 Plan、Goal、Habit 日期统计和实时 History，已保存的快照缓存无需重算。

## 8. v5 → 工作区 v9 → V1.0 的迁移与对账

| 步骤 | 迁移设计与核对点 |
| --- | --- |
| 盘点与备份 | 确认目标路径、user_version、application_id、表结构、FK、索引、触发器及进程写入状态。用现有 SQLite Backup API 生成新的、一致的备份，校验 integrity_check、foreign_key_check、可读版本与按主键排序的逐表摘要；WAL 模式不能只复制主文件。保留与每个阶段相配的代码和前端。 |
| v5→v8 | 走原 v6 幂等、v7 简报、v8 素材与发布保护。原用户／会话／刷新使用／日程／Task／快照／偏好等的原始列值和主键不变。既有 v7 简报按迁移规则保留旧内容。 |
| v8→v9 | Habit ID、旧创建日、名称、备注原样保留，按既有迁移生成自 created_on 生效的 active/daily 基线。原打卡主键逐项复制，completed=true，未知创建／更新时间为空。保留早于习惯创建日的异常打卡并单列核数。建立规则表、同账号 Habit–日程关联及保护触发器。实库 v5 没有任何 Habit–日程边可回填。 |
| v9→V1 基础 | 在 v9 后连续登记新迁移版本、DDL 与验证函数，保持旧迁移定义。先建新实体与同账号父键，再建关联、事件、快照和来源约束。仅回填有依据的字段，逐表对账后再切换读写适配。 |
| 日程与 Task | 样例中 49 条旧 `plans` 保留 ID、owner、日期、时刻、标题和勾选；不转换为长期 Plan，也不插入新 Arrangement。两条独立 Task 保留 ID、归属与原 due，其中一条 due 仍为 NULL。推断生成的 Task–Plan 边为 0；不从相似标题或日期生成任何关系。 |
| Habit 来源与历史 | 有真实 v9 边的其他库保留所有 (habit_id,plan_id,user_id) 原值。对 v9 当前 completed=true 的打卡设置受保护的 legacy 来源，每条可用一条 migration.baseline 事件记录“在迁移时观测为真”，明确原作者和操作时间未知；false 行保留取消及原时间，不生成有效依据。绝不伪造独立手动打卡、任务完成、过去规则或新长期 Plan 边。 |
| 旧状态与未知项 | todo、doing 映射到进行维度，历史 done 映射 completed、completion_time_known=false、completed_at=NULL；旧 done 未记录完成前的生命周期，同一事务创建 B1 专用 migration.baseline 作为本次完成态的唯一旧依据，记录原值及 unknown，按原 Task 身份校验；它没有 task.complete 语义；如实现需非空 life，可用 not_started 作技术默认且在旧完成详情中不呈现为历史事实。旧 updated_at 可能是改标题、备注或截止日，不能证明完成时刻。scheduled_date 保持 NULL，新安排、周期执行保持无行，due 仅迁截止日。未知值用 NULL＋字段级来源或基线事件说明；“无证据”不呈现为推定日期或已知零次。 |
| D1 与其他表 | 按 ID、U、record_date、schema_version、created_at、payload 原文摘要逐行对账。原 D1 永远按 v1 解码。保留 v9 规则、打卡、REL-004 首发正文及过期键、简报发布冻结和旧账号行为。对有旧快照、done 任务、已取消打卡、活跃幂等键的隔离库另设样例，不能只靠本机零行断言通过。 |
| 提交、失败与恢复 | 暂停写入后在隔离演练通过的显式迁移器运行。每一实际迁移链沿用 BEGIN IMMEDIATE 和事务内版本验证，验证通过才提交。故障注入时应回到本次运行前的版本和记录；跨多次已提交的 CLI 调用不假设自动整体回滚。已提交后若需退版，停写、保全新库与新增数据，用经验证的备份恢复到**新路径**，搭配旧客户端和旧后端比对，再单独决定切换。 |

**SQLite 重建与版本检查。** 现有迁移器按版本精确核对表集。实现须同步更新 ORM、`_MIGRATIONS`、`_VERSION_TABLES`、列与 PK/FK/索引/触发器验证、离线安全校验器及隔离夹具版本。涉及原表 CHECK 或父表重建时，在隔离库演练依赖顺序：先事务内暂存并核对相关子行，新结构复制父行，依次恢复子表及对象名，重建唯一键／索引／触发器，校验行值与外键后才切换。注意 v9 禁删打卡／已生效规则、日程端 CASCADE 和 SQLite 重命名可能改写 FK 目标。重建前明确哪些保护触发器需在事务内按冻结定义重建；已引用旧父表时不能直接 DROP 令其触发级联。迁移不依赖在活动事务里切换 foreign_keys。若任何 DDL 序列无法在外键开启时通过预演，应调整顺序或采用显式新文件构建并完整验证，禁止带失效约束上线。详见[数据库运维手册](../DATABASE_RUNBOOK.md)、[迁移 CLI](../../backend/scripts/migrate.py)、[既有迁移测试](../../backend/tests/test_migrations.py)。

旧打卡可能早于 Habit 创建日。先复制全部原始行（含 false 和 NULL 时间）、旧规则版本及旧边，逐行核对，再装回用于正常写入的日期校验和禁止硬删触发器。切换前核对触发器定义及其所指父表；不得为让回填通过而清理异常旧记录或永久放宽新写入。

**历史查询切换点。** 在迁移版本、时间及来源基线中登记审计覆盖起点；此前没有完成／重开日志的区间不能显示“已知 0 次”。有当前值但历史缺证据时，新 API 以 `value:null, knowledge:"unknown"` 并给出 `reason:"legacy_no_event"`；用户从未设置截止日则是已知 `due:null`。旧 DTO 保持原形状。这一区别同样适用于无法还原的执行日和状态起始日。

**实库样例的验收等式。** 在其副本上预期新旧独立日程 ID 集完全相等且大小 49；Task ID 集相等且大小 2；可空 due 逐行相等；由旧资料回填的 PlanTask、TaskHabit、任务安排和 Occurrence 各 0。Habit 9 个、打卡复合键 66 个且本样例均完成，旧名与旧日相等。v5→v9 后本样例新增 Habit–日程边 0；另造“已有 N 条边”的 v9 隔离样例必须得到相同 N 条**旧边**、0 条推定长期边。所有比对按账号分组并做双向集合差；数量相同但调换 owner、日期或 ID 同样失败。

## 9. 实施验收矩阵与规格一致性

以下为未来隔离验证的判据，本次仅交付设计。

| 场景 | 必须观察到的结果 |
| --- | --- |
| 两账号、两 Plan、两 Phase、一共享 Task | 同任务在两计划各有一条边，各自阶段正确。重复绑定不增加行；合法空阶段可存。API 拒绝越权，直接 SQL 也无法写跨账号或错 Plan 阶段；解绑一侧另一侧与 Task 保留。 |
| 打卡来源与 B2 | 两任务同时完成只产生一个 Habit 日结果、两份来源；同一完成重试不新增事件。重开默认 keep 后，用户从 Habit 页取消可将行置 false，释放当时来源并保留审计。仍完成的其他 Task、旧请求重放和刷新都不能复活它。另测定向 task 撤销保留 manual、legacy、其他 Task 来源；新显式操作可以再打卡，跨账号不能读取收据。 |
| 进度与日期 | 用第 5 节贡献集合核对共享、多条有效／无效路径、暂停 Task、关联 Plan 的里程碑、无任务与仅有无效任务的 Plan、零分母。Scheduled 与 Arrangement 同日只计一次，Due 独立。18 日计划、19 日完成不能回写 18 日；无安排只计完成量。提前完成、跨上海午夜和重开后再完成均按当次事件验证。 |
| 模板、软删与回收 | 29/30/31 日跨短月回原锚点，闰日跨非闰年再回闰年；暂停不补生成、重复或并发生成同槽只有一行。分别验证四个保护状态、实例覆盖和未来 Not Started。未满 30 天拒绝最终回收；到期仍留在回收站，用户显式回收才可删除。并发绑定／恢复／回收不得产生孤立边，历史仍可读。 |
| 快照版本与旧客户端 | 同账号同日 v1/v2 并发保存仅一份。已存 v1 改名、改期、删除后逐字段相等；v2 快照和 Goal 趋势用冻结文本解释分母。模拟只有旧客户端的账号、已切换账号、旧幂等重放、旧 Habit 反查、不可表示的首次保存 406、真实重复 409 和迟到 PATCH。 |
| 迁移故障与恢复 | v5 样例、非空 v9 样例、空库逐版本、各重建步骤故障注入、重复执行、备份新路径恢复各独立验证。数据、索引、触发器、FK 与版本同时正确。 |
| B1 旧 done 专项 | 使用带旧 done 的隔离夹具，首次重开识别本任务的基线，未知 completed_at 保持 NULL，实际完成量不增加。重复重开重放原收据，错误账号／Task／过期目标均不能改变状态；再次完成产生真正带时刻的新事件。 |
| B3 旧日程关系与草稿 | 带两条旧边的未来生效草稿，删除日程 A 后仅剩 B 有效。显式解绑 B 后草稿可删除；历史边可读。恢复仍可用的原 ID 时检查端点和显式解绑。跨过草稿原规则生效日也应可在满 30 天且无引用时主动回收；恢复原 ID 后不为删除期间补记义务。保留的审计可独立读取。 |

## 10. 已确认的产品决策

下列各节与[产品规格第十节](../../LifeOS%20产品规格.md#十六项冻结决策)同号。表名、索引、命令响应与迁移顺序属于工程设计。

### 10.1 实体身份关系

长期 Plan、旧每日 Plan、引用唯一 Task 的 Arrangement 各有身份。多日可分别安排，同一任务同日最多一条有效安排；提前完成保留未来安排历史。旧 Habit 边仍引用每日 Plan，不能推断旧 Task–Plan 边。实体、约束与迁移对账见第 1、2、8 节。

### 10.2 Goal 与 Plan 综合进度

按第 5 节聚合独立任务、独立里程碑和用户确认完成的真正无任务 Plan。任务按 ID 去重，暂停计入分母，跳过和归档排除；有关联 Plan 的里程碑仅展示检查点，有任务 Plan 不另占权重。Habit 仅供参考。零分母显示「暂无可统计事项」，确认 Plan 不改变内部 Task。

### 10.3 每日统计归属

上海业务日内合并 Scheduled Date 与 Arrangement Date，按任务去重；Due Date 单列。提前完成保留历史安排，退出未来待完成分母；未完事项不自动顺延。计划完成率按计划日，实际完成量按完成事件 UTC 时刻对应的上海日。迟到完成不能反向改写昨日比例。日期算例和历史查询见第 3、5、8 节。

### 10.4 Task 与 Habit 联动

一次真实完成对应一个 Completion Event，使用实际完成时的上海日。每 Habit 日一条结果、允许多个来源；重开默认保留，定向撤销只解除指定完成操作的来源。Habit 页直接取消可结束当时的来源且保留审计，不能因 Task 仍完成或重放而自动复活。来源唯一性与 B1/B2 见第 3、4 节。

### 10.5 回收窗口与历史依赖

删除入回收站，满 30 天仅获得回收资格；物理回收须由用户主动执行。恢复保留 ID。按第 6 节在一个事务中复查业务引用、历史保全和实际删除；快照与审计独立可读。B3 区分旧日程的当前边与删除时的历史说明。

### 10.6 周期任务

模板与实例独立，模板只可调整未来未单改的 Not Started 实例。进行中、暂停、已跳过、已完成以及实例级改动保留。暂停停止生成，恢复从下一合规周期开始，默认不补暂停期。周期计算按上海日，短月和非闰年临时取月末，仍保留原锚点；按模板和名义槽保证幂等。数据字典和验收样例见第 2、9 节。

## 11. 冻结范围与实施门禁

本次冻结实体身份、关系与数据约束、统计口径、命令语义、旧协议投影以及迁移保全条件。新增表和 v2 路由尚未交付。后续实施批次须提交逐版本 DDL、索引和触发器定义、完整请求／响应 Schema、客户端能力切换及回退步骤，并用第 9 节矩阵证明。具体门禁包括带旧 done、非空 D1、已取消打卡及旧 Habit 边的隔离样例，迁移中断和备份恢复演练，来源／回收并发、跨日统计及幂等重放回归。真实库迁移独立授权。
