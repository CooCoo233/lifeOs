# LifeOS · 正式 UI 实施索引

2026-11-27 用户确认最新 Page 1 人工审核通过。正式实施以《LifeOS_UI_FINAL_人工审核》中的主画面、交互画面和节点层级为准。最新人工验收反馈确认侧栏二级顺序为「任务、目标、计划」，历史单日详情沿用现有内容。[F-UI-02 实施和验收证据](F_UI_02.md) · [交互细节整改](F_UI_02_DETAILS.md)

2026-11-28 新版独立任务清单可在可写模式下创建任务。简洁与高级设置复用正式帧，完成确认按现有习惯联动交互实现。[F-INT-02B 验证](F_INT_02B.md)

F-INT-02C 的四类规划创建与共用反馈使用 [目标简洁（49:1174）](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc?node-id=49-1174)、[目标更多设置（49:1210）](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc?node-id=49-1210)、[里程碑（72:40）](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc?node-id=72-40)、[计划简洁（49:1259）](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc?node-id=49-1259)、[计划更多设置（49:1295）](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc?node-id=49-1295)、[计划阶段（72:84）](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc?node-id=72-84)及[反馈与定位（72:129）](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc?node-id=72-129)。[前端实现与验收](F_INT_02C.md)

UI-FIX-01 是 2026-11-25 的历史设计记录。现行导航已在 F-UI-02 及 F-INT-02B-FIX 落地，旧顺序和历史门禁以下方当时记录为准。UI-FINAL-02 的操作效率原则继续适用。

原始设计为 Figma [Page 1](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=0-1)，File Key 为 `vCqz1OewaJXm4daky9ehmc`，Page ID 为 `0:1`。主页面以 1440 × 900 为基准。交互状态为可编辑原生图层，入口及返回说明留在设计注释。UI-FINAL-01 的原尺寸截图属于历史审阅证据。本索引及实时 Figma 是后续实现基线。

产品原则见[产品规格的操作效率章节](../../../LifeOS%20产品规格.md#功能丰富操作简单)，前端实现约定见[工程手册](../../ENGINEERING.md#41-操作效率与交互验收)。

## 当前实现差异与复验

| 范围 | 当前认定 |
| --- | --- |
| 正式基准 | 最新获批 Page 1 及本索引登记的 Frame。八个主页面对应关系沿用下方登记。现行侧栏一级为总览、习惯、每日计划、目标、历史记录、设置。目标工作区二级为任务、目标、计划，已有详情共享工作区高亮。 |
| F-INT-02C | 规划四类创建及主要 UI 已人工通过。返回按钮、编辑弹窗布局、关联区和解除按钮有人工证据。归档父项的创建提示、收据定位和阶段追加使用现行契约。 |
| 公共反馈 | 日期、单项下拉、模态框、校验与绿色主题复用公共控件。字段反馈和弹窗滚动／定位的后续整改有 Chromium 逐帧证据，等待人工复验。 |
| 审计后交互 | FIX-A 的三方比较、状态未知和创建降级提示，以及 FIX-B 的月历标记、登录反馈区、分页选择与运行态恢复，按源码及审计证据记录为后续实现差异。尚未获独立视觉确认。 |
| 数据管理与未开放入口 | 数据包交互帧仍是设计参考，Settings 未开放导入／导出。计划内新建任务、安排和周期模板首次创建仍受门禁。 |

本轮对照的是现有索引、应用代码和专项报告。人工与自动化状态见 [规划验收](F_INT_02C.md)、[前端审计](../../audits/F_AUDIT_01.md)和[工程手册](../../ENGINEERING.md#4-ui-与验收)。

## UI-FIX-01 交接

以下为历史交接，当前规则见本页开头与当前实现差异。

- **导航取代方案 B。** 一级依次为总览、习惯、每日计划、目标、历史记录、设置。点「目标」默认到目标页。目标工作区的二级依次为目标、任务、计划（长期计划）。三页及详情共用一级「目标」高亮，二级按页面高亮。保留独立任务和真实实体标识。使用原页面路径维护深链接和上下文，实际路由改动待确认。
- **正式主稿。** 共用侧栏已同步到总览 `2:2`、习惯 `8:2`、每日计划 `8:208`、任务 `8:403`、设置 `8:601`、目标 `43:147`、长期计划 `43:263`、任务筛选 `43:379`、历史记录 `49:1032`。任务、目标、计划与任务筛选稿展示各自面包屑和选中态。默认、悬停及选中见 [导航状态 · 57:288](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=57-288)。
- **习惯。** 复用每日计划日期控件，所选日期、跨日与返回今天使用既有样式。在现有 [日期选择 · 49:1665](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1665)和 [历史补记确认 · 49:1752](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1752)之外，加入[历史查看、不可补记和打卡反馈 · 57:32](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=57-32)与[更多操作及生命周期 · 57:103](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=57-103)。打卡控件、编辑和更多菜单独立。暂停走现有规则编辑和生效日，归档／恢复保留管理确认，查看来源及现行条件下的「确认独立打卡」继续可达。处理中、失败和结果待核对以原操作状态呈现。对照 [HabitsView](../../../frontend/src/views/HabitsView.vue)和 [HabitManagement](../../../frontend/src/components/habits/HabitManagement.vue)。
- **任务创建。** 默认 `49:689` 使用可点击的折叠整行。正式[高级展开 · 57:152](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=57-152)覆盖现有截止日期、优先级、状态与备注。旧 `49:725` 继续仅作未开放的新版字段参考。[空名称 · 57:211](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=57-211)与默认弹窗同高。仅在输入框表达必填错误，输入焦点回到名称。[TaskFormCard](../../../frontend/src/components/tasks/TaskFormCard.vue)
- **通用校验。** [必填文本输入四态 · 57:254](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=57-254)覆盖正常、聚焦、错误及恢复。保留可见标签，错误提示用占位、错误图标及供辅助技术读取的关联文本。普通必填错误不增加可见行，复杂错误可正常说明。任务、目标、长期计划、习惯和独立日程复用。
- **待实现边界。** 本轮交付 Figma 原生静态状态及前端契约。任务页持续显示「没有符合条件的已安排任务」仍是独立的运行态排查项。本轮未改其设计或实现，也未开放新功能。

习惯列表可将名称作为相邻打卡控件的可点击标签。编辑、更多与生命周期各有独立的按钮或菜单项。保留每周目标的独立进度展示，日频打卡摘要与每周目标各按原有口径计算。在目标或计划能力未开放的运行模式下，工作区内仍须保留现有任务入口的可达性，实体能力按原门禁处理。

## 核心用户操作步骤

在当前页面打开表单、输入一个必填字段、选择一个对象和提交各计一步。自动带入、自动校验、成功提示或自动返回不计步。下表统计能直接确定日期及上下文的常见路径，额外必填字段、搜索词及主动更改的选项分别计步。重要确认及数据安全操作按风险保留必要步骤。

| 操作 | 入口与步骤 | 必要输入或选择 | 提交与返回 | 当前能力 |
| --- | --- | --- | --- | --- |
| 上一天、下一天、今天 | 页头日期栏点击对应按钮，1 步 | 无额外输入，使用当前业务日 | 直接刷新同一页，日期栏同步。若动作受各模块的日期范围约束则禁用 | [共用日期控件](../../../frontend/src/components/common/DateSwitcher.vue)及模块日期能力已有。两页同一位置、同一交互属设计契约 |
| 选择其他日期 | 点页头日期 → 点日历日期，2 步 | 选择目标业务日 | 选中即切换并关闭浮层，保留页面上下文 | 日期读取已有。统一浮层及取消二次确认属设计契约 |
| 昨天补记 | 从今天点「上一天」→ 对应习惯行点「补记」→「确认补记」，3 步 | 当时有效且可补记的习惯。日期与对象自动带入 | 确认才写入，保留昨天的视图，并回到原习惯行。成功用 Toast | [历史补记](../../../frontend/src/views/HabitsView.vue#L224)已有，当前借助补记对象选择器。行级入口和三步路径待接入 |
| 新建简单任务 | 任务页点「新建任务」→ 输入名称 →「创建任务」，3 步 | 名称 | 使用既有创建逻辑，成功回到原列表及筛选。失败保留草稿 | 旧版已实现，新版创建仍按发布门禁处理 |
| 任务快捷编辑 | 在悬停、键盘聚焦或快捷菜单中点「编辑」→ 修改一个字段 →「保存」，3 步 | 目标任务及变更值。原字段按选中对象带入 | 直接打开编辑态。保存或取消回到原日期、筛选、滚动及触发控件 | [旧版列表编辑](../../../frontend/src/components/tasks/TaskList.vue#L38)已有。[新版列表](../../../frontend/src/views/TaskV2ListView.vue#L45)目前只直达详情，新版行内快捷入口待接入 |
| 计划内关联已有任务 | 「关联已有任务」→ 选一项 →「新增 1 项关联」，3 步 | 选择一个已有任务。阶段可选 | 只写本次新增关系，回到原计划的关联任务区域 | [计划详情关系管理](../../../frontend/src/views/PlanDetailView.vue#L218)已有，沿用当前写入模式 |
| 计划内新建任务 | 关联任务区点「新建任务」→ 输入名称 →「创建」，3 步 | 仅任务名称。带入当前 Plan，只有明确选中 Phase 时才带入该阶段 | 创建及关联由未来获准的写入方案处理，回到原计划或当前阶段。失败或结果未知沿用恢复规范 | 待开放。当前界面只可展示禁用态或隐藏入口，严禁用旧版创建绕过门禁 |
| 总览习惯打卡 | 对少量符合条件的当日习惯点「打卡」，1 步 | 无额外输入。已有 Habit 和当天日期 | 复用打卡写入及反馈，保留总览日期和位置 | 习惯页打卡已有，[总览习惯区](../../../frontend/src/components/dashboard/HabitSummary.vue)目前引导去习惯页，原地打卡待接入 |
| 总览任务完成 | 无额外条件时点「完成任务」，1 步。需要联动时打开既有选择 → 确认，默认值不改时共 2 步，主动改选各另计一步 | 无额外联动时只需任务。需联动时校验并按冻结规则选择 Habit | 复用原任务操作与收据，完成后回到同一总览位置。非当日或任务条件不满足时提供详情入口 | [旧版总览任务操作](../../../frontend/src/components/dashboard/TaskSummary.vue#L35)已有。[新版总览](../../../frontend/src/views/DashboardView.vue#L114)目前跳到详情的完成流程，新版原地执行待接入 |
| Goal → Plan | 点关联计划名称，1 步 | 无，携带已知 `plan_id` | 详情只读入口，无提交。关闭或返回到原 Goal 位置 | [已有身份链接](../../../frontend/src/views/GoalDetailView.vue#L46)，完整上下文恢复属设计契约 |
| Plan → Task | 点关联任务名称，1 步 | 无，携带已知 `task_id` 和来源计划 | 无提交。回到来源 Plan 的关联任务位置 | [已有身份及来源链接](../../../frontend/src/views/PlanDetailView.vue#L53)，完整上下文恢复属设计契约 |
| Task → Plan | 点已确认关联的计划名称，1 步 | 无，使用该关系返回的真实 `plan_id` | 无提交。返回原 Task 详情或来源列表位置 | [已有来源计划回链](../../../frontend/src/views/TaskDetailView.vue#L31)。已确认计划名称可点及全量反向查询分别待接入，关系未知时不猜测目标 |
| Daily Plan → Task | 点时间轴里的任务名称，1 步 | 无，携带真实 `task_id` 和所选业务日 | 无提交。回到相同日期、筛选和时间轴位置 | [已有身份链接](../../../frontend/src/views/PlansView.vue#L249)，时间轴样式及完整上下文恢复属设计契约 |

## 六项局部变更与实现边界

1. **共用日期交互**。习惯 `8:2`、每日计划 `8:208` 共用日期栏及日期浮层 `49:1665`。习惯禁止选择未来的打卡日期，历史补记按当日生效且允许补记的规则校验。选择普通查看日期不触发任何写操作。保留补记确认 `49:1752`。
2. **任务编辑**。任务清单 `8:403` 的 README 行演示悬停或键盘聚焦后出现的「编辑」，保留完整详情 `49:788`。列表和详情复用 `51:314` 编辑表单。触控可由行快捷菜单进入，无需先打开详情。普通行不加常驻编辑按钮。
3. **计划内新建**。`51:449` 将「新建任务」与「关联已有任务」并列。待开放时显示清楚的禁用解释或隐藏。获准后复用 `49:689` 的简洁外壳，使用真实 Plan ID 及明确的 Phase ID，提交后保留原计划及阶段位置。新版高级字段独立留作 `49:725` 状态；旧版创建不会进入新版预览或代替新版写入。
4. **总览快捷操作**。`2:2` 仅演示一个当日适用 Habit 和一个可执行任务。真实对象、可用动作、当天业务日及联动条件据实际数据判断。复用既有服务及状态，按现有口径重新读取统计。确认与核对仍沿用现有流程。
5. **名称直达详情**。Goal 的 `43:147` 与 `51:403`、Plan 的 `51:449`、Task 的 `49:788` 与 `49:914`、Daily Plan 的 `8:208` 用名称表示入口。Vue 用可聚焦的真实链接、真实实体 ID 与可信来源，避免通过名称字符串匹配。同一名称对应多个实体时，仍按实际关联 ID 进入对象。
6. **用户文案与开发注释**。用户只看到操作结果、等待状态及简洁的不可用原因。技术模式、API、实体 ID 和发布门禁留在实现索引或画布外说明。待接入的开发说明不可渲染为产品功能、错误原因或业务数据。

所有弹层关闭及沿来源返回共同恢复选中业务日期、筛选与分页、选中对象、滚动位置和触发焦点。普通成功使用 Toast。视觉上未变化的 Frame 延续 UI-FINAL-01，标为非交付或隐藏的旧图层不作为实现依据。

## UI-FINAL-02 历史变更清单

本地 MCP 回读 Page 1 的 60 个正式 Frame，无新建 Frame。以下 42 个 Frame 的原生节点有变化，具体跳转链接见下方正式清单。

- 局部交互与文案。总览 `2:2`、习惯 `8:2`、每日计划 `8:208`、任务 `8:403`、目标 `43:147`、任务新建 `49:689` 和 `49:725`、任务详情 `49:788` 和 `49:914`、日期选择 `49:1665`、历史补记 `49:1752`、任务编辑 `51:314`、目标直接关联 `51:403`、计划关联任务 `51:449`。
- 仅调整用户可见文案或隐藏旧说明。设置 `8:601`、长期计划 `43:263`、任务筛选 `43:379`、任务删除 `49:881`、目标及计划创建 `49:1174`、`49:1210`、`49:1259`、`49:1295`、习惯来源与分类 `49:1786`、`49:1828`、每日安排 `49:1873`、`49:1924`、`49:1962`、`49:1995`、数据管理 `49:2023`、`49:2056`、`49:2093`、`49:2130`、`49:2165`、`51:174`、`51:208`、`51:239`、`51:274`、回收站 `51:36`、`51:73`、`51:104`、`51:139`、周期编辑范围 `51:362`。

## 主页面及筛选

- [总览 · 2:2](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=2-2)
- [习惯 · 8:2](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=8-2)
- [每日计划 · 8:208](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=8-208)
- [任务 · 8:403](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=8-403)
- [目标 · 43:147](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=43-147)
- [长期计划 · 43:263](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=43-263)
- [历史记录 · 49:1032](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1032)
- [设置 · 8:601](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=8-601)
- [任务筛选展开 · 43:379](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=43-379)

## 交互状态与规范

- [Task / 新建 / 默认 · 49:689](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-689)
- [Task / 新建 / 新版字段参考（待开放） · 49:725](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-725)
- [Task / 详情抽屉 · 49:788](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-788)
- [Task / 完成与习惯联动 · 49:839](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-839)
- [Task / 删除确认 · 49:881](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-881)
- [Task / 详情抽屉 / 已完成 · 49:914](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-914)
- [Task / 重开与打卡来源 · 49:965](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-965)
- [Task / 低频操作菜单 · 49:1001](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1001)
- [Goal / 新建 / 默认 · 49:1174](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1174)
- [Goal / 新建 / 更多设置 · 49:1210](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1210)
- [Plan / 新建 / 默认 · 49:1259](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1259)
- [Plan / 新建 / 更多设置 · 49:1295](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1295)
- [Goal / 关联已有计划 · 49:1348](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1348)
- [Plan / 关联已有任务 · 49:1396](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1396)
- [Goal / 完成确认 · 49:1447](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1447)
- [Plan / 完成确认 · 49:1482](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1482)
- [Goal / 稍后提醒 · 49:1517](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1517)
- [Plan / 解除任务关联 · 49:1550](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1550)
- [Habit / 新建习惯 · 49:1582](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1582)
- [Habit / 频率与规则 · 49:1622](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1622)
- [Habit / 日期选择 · 49:1665](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1665)
- [Habit / 历史补记 · 49:1752](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1752)
- [Habit / 打卡来源抽屉 · 49:1786](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1786)
- [Habit / 分类浏览 · 49:1828](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1828)
- [Daily / 添加已有任务 · 49:1873](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1873)
- [Daily / 编辑安排 · 49:1924](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1924)
- [Daily / 取消安排 · 49:1962](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1962)
- [Daily / 取消安排反馈 · 49:1995](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-1995)
- [数据管理 / 导出确认 · 49:2023](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-2023)
- [数据管理 / 导入文件选择 · 49:2056](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-2056)
- [数据管理 / 导入预检通过 · 49:2093](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-2093)
- [数据管理 / 正式导入确认 · 49:2130](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-2130)
- [数据管理 / 导入失败 · 49:2165](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-2165)
- [通用 / 交互组件规范 · 49:2197](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=49-2197)
- [Recycle / 列表与恢复结果 · 51:36](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=51-36)
- [Recycle / 恢复确认 · 51:73](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=51-73)
- [Recycle / 最终回收资格 · 51:104](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=51-104)
- [Recycle / 最终回收受阻 · 51:139](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=51-139)
- [数据管理 / 预检与导入处理中 · 51:174](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=51-174)
- [数据管理 / 导入成功 · 51:208](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=51-208)
- [数据管理 / 结果未知与原收据 · 51:239](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=51-239)
- [数据管理 / 预检失效 · 51:274](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=51-274)
- [Task / 编辑任务 · 51:314](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=51-314)
- [Task / 周期编辑范围 · 51:362](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=51-362)
- [Goal / 里程碑与直接关联 · 51:403](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=51-403)
- [Plan / 关联任务与阶段详情 · 51:449](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=51-449)
- [Goal & Plan / 生命周期操作规范 · 51:496](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=51-496)
- [Habit / 编辑与管理 · 51:525](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=51-525)
- [History / 单日实时与冻结快照 · 51:575](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=51-575)
- [通用 / 响应式与滚动规范 · 51:628](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=51-628)
- [通用 / 控件与反馈状态 · 51:661](https://www.figma.com/design/vCqz1OewaJXm4daky9ehmc/LifeOS-Dashboard-%C2%B7-UI-Redesign?node-id=51-661)

## 延用示例与发布门禁

- 11 月 10 日为主页面操作前基准，今日任务安排 0 / 1，实际完成 0，习惯 2 / 5，独立日程 1 / 4。README 完成后稿仅是同一任务完成后的状态示例。11 月 12 日的任务安排按历史保留，回收与数据包使用独立示例。
- 目标进度 4 / 8，长期计划 2 / 5。阶段条件、用户确认、Habit 联动与安排统计继续按冻结规则分别展示。
- F3 `read` 下新版入口只读。F3 `core` 下已开放独立任务、目标、目标里程碑、长期计划及计划阶段的创建。其他新版创建、直接新增或取消安排、全量反向关联、搜索和高级筛选扩展、习惯分类及设置页导入导出沿用现有发布门禁。
- 正式导入的后端原子提交和原收据查询已实现。首次提交依赖同进程有效预检工件。大包资源、跨进程及前端接入仍待验收。数据安全操作继续执行现有显式确认及不确定结果核对。
- UI-FIX-01 的原型连线和真实浏览器交互待前端阶段验收。Vue 实施等待独立授权。
