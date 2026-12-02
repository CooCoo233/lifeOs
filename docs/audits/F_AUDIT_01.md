# F-AUDIT-01 · LifeOS 前端全局代码审计

审计日期为 2026-11-28（北京时间）。对象为 `feature/auth` 分支、`ae591e7` 基础提交及审计开始时的实际工作区。用户已验收 F-INT-02C 的主要功能和 UI。本轮审计覆盖现行实现，整改范围待确认。

整改见 [FIX-A](#f-audit-01-fix-a) 和 [FIX-B](#f-audit-01-fix-b)。以下审计记录保留修复前的事实和证据。

## 结论

优先处理并发编辑后的已保存值覆盖。服务端会正确拒绝旧版本，当前部分前端表单在用户选择继续编辑后，又将用户从未修改的旧字段随新版本提交。其次应恢复习惯打卡和任务创建在部分读取失败后的可用性，再处理历史日期与记录提示的差异。

核心链路已有会话隔离、严格响应校验、幂等收据和过期读隔离。公共日期、下拉、表单反馈及弹窗在主要表单得到复用，仍有局部错误恢复和布局行为由页面各自处理。已有回归能支持局部结论，手工使用场景和多端并发需要单独验收。

共记录 11 项。7 项产品缺陷经浏览器或浏览器与 API 联合复现，1 项测试夹具缺陷经运行复现，2 项风险仍需对应数据量或部署配置复核，1 项为工程维护建议。本轮账号切换验证没有观察到旧账号数据或草稿残留。

## 已确认问题

### FA-001 · P0 · 冲突恢复时覆盖已保存的其他字段

- **位置**：[GoalDetailView.vue，保存和恢复](../../frontend/src/views/GoalDetailView.vue#L106)、[恢复按钮](../../frontend/src/views/GoalDetailView.vue#L249)、[PlanDetailView.vue，保存和恢复](../../frontend/src/views/PlanDetailView.vue#L115)、[恢复按钮](../../frontend/src/views/PlanDetailView.vue#L257)、[ArrangementEditor.vue，保存](../../frontend/src/components/plans/ArrangementEditor.vue#L27)和[采用版本](../../frontend/src/components/plans/ArrangementEditor.vue#L66)。对照 [PATCH 字段定义](../../frontend/src/types/planning.ts#L11)及[工程手册的版本条件写入约定](../ENGINEERING.md#31-新版写入与公共表单)。
- **复现 A，目标**：账户 A 在浏览器打开「独立目标」，只修改描述。通过同一账户的独立 API 客户端把该目标改名为「审计诊断并发改名」，版本从 1 到 2。浏览器首次保存返回 409。点击「用当前草稿继续编辑」并再次保存，第二次 PATCH 带旧名称与新描述，返回 200。随后 GET 显示版本 3 的名称已回到「独立目标」。
- **复现 B，任务安排**：浏览器打开「双来源安排」，只把 `09:00` 改为 `09:45`。独立客户端把安排日期从 `2026-11-28` 改到 `2026-12-01`，版本从 1 到 2。浏览器第一次保存收到 409，点击「使用最新版本继续编辑」并保存，第二次 PATCH 带旧日期和新时间。GET 确认版本 3 的日期退回 `2026-11-28`。
- **根因与影响**：目标／里程碑以及长期计划／阶段构造包含未改字段的 PATCH，核对后只更换用于版本校验的对象。安排编辑把整份旧草稿和最新对象做差异比较，将另一端改动误当作本端修改。同账号多标签、多设备或其他客户端并发编辑时，已成功保存的值会从当前业务状态消失。目标、任务安排已用真实浏览器和真实 API 复现，里程碑、长期计划和阶段经源码确认经相同路径，未逐类写入复现。普通任务编辑相较打开时的原值构建差量，未发现这条未改字段覆盖路径。[TaskV2Editor.vue](../../frontend/src/components/tasks/TaskV2Editor.vue#L50)
- **建议**：保留打开时基线、用户改动字段和最新值。仅发送用户实际修改的字段，同一字段被双方修改时展示双方值再确认。安排需保留最初的修改字段集合，规划编辑需按实体字段构建差量。409 和网络结果未知分开处理，核对后判断是否已有相同变化，仍需提交时采用最新版本。

### FA-002 · P1 · 今天的习惯打卡读取失败后显示「当日不打卡」

- **位置**：[HabitsView.vue，日数据订阅](../../frontend/src/views/HabitsView.vue#L49)、[重试区域](../../frontend/src/views/HabitsView.vue#L261)、[按钮与状态](../../frontend/src/views/HabitsView.vue#L294)。
- **复现**：`core` 今天的习惯页只将 `GET /api/habits/checkins` 的一次真实浏览器请求替换为 503，其他请求正常。已生效的「联动习惯」仍在清单中，按钮禁用，标签为「当日不打卡」，页面没有该请求的报错和重试。刷新后同一习惯显示「待打卡」且可操作。
- **根因与影响**：日读取失败时 `entries` 未定义，映射缺少规则和打卡状态。列表把这种未知状态按当日无需打卡处理，显示异常并阻断今日核心操作。现有 `dayError` 和 `reloadDay` 只渲染在当天隐藏的历史补记区域。通过 Chromium 复现，故障为指定资源的一次 503。
- **建议**：让清单区区分加载、失败、未生效及真实打卡状态，局部读取失败时保留安全禁用并提供当日重试。防止依赖未完成时把已打卡呈现为未打卡。

### FA-003 · P1 · 创建选项读取失败后「新建任务」入口消失

- **位置**：[TaskV2ListView.vue，选项订阅](../../frontend/src/views/TaskV2ListView.vue#L58)、[创建入口](../../frontend/src/views/TaskV2ListView.vue#L117)、[选项契约](../BACKEND_API_CONTRACT.md#新版-task-创建与即时完成f-int-02b)。
- **复现**：`core` 任务页传入 `GET /api/v2/task-creation-options` 的一次 503，任务清单正常，页面无「新建任务」、无相关重试。浏览器刷新，第二次请求成功，入口出现。
- **根因与影响**：页面只消费公共查询的 `data`，将选项加载成功同时当成按钮显示条件，未呈现 `error` 或 `retry`。普通任务创建、即时完成及原创建意图的 UI 恢复入口一起受阻。通过 Chromium 复现。
- **建议**：保留 `core` 门禁，给创建区域提供加载状态和局部重试。核实无关联的普通创建能否独立进入，以及原收据查询对选项依赖是否可移除。保持即时完成的业务日期和联动校验。

### FA-004 · P2 · 带日期进入历史记录，切换后刷新回到旧日

- **位置**：[HistoryView.vue，日期初始化](../../frontend/src/views/HistoryView.vue#L40)、[今日和选日处理](../../frontend/src/views/HistoryView.vue#L208)。
- **复现**：用 `/history?date=2025-07-09` 登录回跳，在月历点击 7 月 10 日。摘要显示「7 月 10 日 · 星期四」，地址仍是 `date=2025-07-09`。刷新后显示 7 月 9 日。通过 Chromium 复现。
- **根因与影响**：日期查询只在组件初始化时读取，拾取日期只改 Pinia。刷新或分享当前地址会打开另一天，在同一个视图实例内更新日期查询也没有同步监听。
- **建议**：明确历史选中日期与链接的单一同步方向，区分仅浏览的月份和选中的业务日。覆盖深链接、选日、刷新、回到今天、浏览器前进后退及 `kind`／`id` 趋势参数保留。

### FA-005 · P2 · 历史月历漏标只发生实际完成的日子

- **位置**：[HistoryView.vue，月历标记](../../frontend/src/views/HistoryView.vue#L84)、[圆点说明](../../frontend/src/views/HistoryView.vue#L252)、[useDailyRecord.ts，旧汇总](../../frontend/src/composables/useDailyRecord.ts#L44)、[tasks.ts，以截止日归类](../../frontend/src/stores/tasks.ts#L70)、[MonthCalendar.vue，显示条件](../../frontend/src/components/history/MonthCalendar.vue#L53)。
- **复现**：在空夹具账号即时完成一条无截止日、无安排、无习惯联动的任务。日历史 API 返回一条实际完成事件，计划执行总数为 0。隔离库当天部分时段缺少覆盖，确定的整日实际完成总数为未知，已记录完成事件数仍为 1。Chromium 当日详情显示该完成事件，选中前一天后，完成日没有圆点，日期按钮读作「完成率 0%」。
- **根因与影响**：当前圆点复用旧版月汇总，任务按 `due` 投影，未考虑实际完成事件或新版安排投影。用户按月历提示浏览时会漏过已写入的完成记录。已用真实 API 和浏览器复现一个完成日。其他组合及老记录覆盖策略未逐月验证。
- **建议**：明确圆点表示哪些业务记录。优先在现有功能范围内说明提示来源，评估有界的月级记录标记读取。保留单日 API 的已知／未知边界，避免逐日并发查询整个月或修改已有快照口径。

### FA-006 · P2 · 登录表单首次报错时弹窗纵向移动

- **位置**：[AuthDialog.vue，提交校验](../../frontend/src/components/layout/AuthDialog.vue#L64)、[错误节点](../../frontend/src/components/layout/AuthDialog.vue#L178)、[BaseModal.vue，居中](../../frontend/src/components/common/BaseModal.vue#L19)、[EditorFormCard.vue，固定反馈区域](../../frontend/src/components/common/EditorFormCard.vue#L18)。
- **复现**：在桌面 Chromium 等打开动画稳定后，空表单点击登录。弹窗左坐标始终为 520 px，宽 400 px。错误提示出现后高度约由 403.5 增至 441.9 px，顶部由约 248.2 移至 229.0 px。弹窗内容 `clientWidth`／`scrollWidth` 均为 400 px。
- **根因与影响**：错误提示 `<p>` 条件挂载并增加布局高度，居中弹窗按新高度定位。字段的水平动效与这个纵向位移相互独立。登录已用真实浏览器复现，注册共用组件，未单独量化。
- **建议**：复用表单反馈区域的布局约定，为常见错误留出空间，保持错误提示的无障碍关联。对账号密码同时为空、窄屏、多行错误、错误修正及减少动态效果分别测试。

### FA-007 · P2 · 一次习惯打卡重复触发三项读取

- **位置**：[HabitsView.vue，收据触发重载](../../frontend/src/views/HabitsView.vue#L54)、[useHabitRead.ts，缓存版本触发重载](../../frontend/src/composables/useHabitRead.ts#L12)、[habits.ts，失效和逐习惯规则读取](../../frontend/src/stores/habits.ts#L32)、[versionedCache.ts，通知习惯 Store](../../frontend/src/stores/versionedCache.ts#L63)。
- **复现**：打开今天的习惯页，等待按钮可用后点击一次「打卡 联动习惯」，按钮最终为已打卡。Chromium 记录到同一个日打卡清单、同一份周进度和同一段七日统计，各发出两次 GET。已在隔离库确认。
- **根因与影响**：收据监听直接刷新三个读取，跨 Store 缓存通知又递增习惯缓存代次并重新触发这些读取。`loadDay` 还为每条适用习惯单独读取规则。多余请求增加等待，重复重置读取状态会让行短暂不可用。用户此前提到的偶发页面闪烁仍无稳定独立复现。
- **建议**：保留收据确认后的及时更新，使同一次打卡只触发一次主要读取。不同标签仍按自己的会话重读。对日期、账号及缓存代次保持过期结果保护，并记录请求次数与勾选状态稳定性。

## 待扩证风险与改进

### FA-008 · P2 · 任务详情的计划核对只包含头 50 项

- **位置**：[TaskDetailView.vue，读取目录](../../frontend/src/views/TaskDetailView.vue#L63)及[选择入口](../../frontend/src/views/TaskDetailView.vue#L117)、[同项目分页候选做法](../../frontend/src/composables/useRelationCandidates.ts#L7)。
- **触发与影响**：在有超过 50 条可选计划的账号上，从任务详情点击「核对一个计划」，请求固定使用 `limit: 50` 且无 `offset`，选择器只展示该批。超出该批次的计划无法通过此入口选中。从计划详情进入任务时可以带来源 ID 单独核对。限制由源码确认，未构造 51 条计划进行浏览器验证。
- **建议**：复用既有分页候选交互，让用户能够查找更后批次，并保留来自详情的预选 ID。现有名称筛选是批内筛选，其限制已写入 [F-INT-02A](../features/desktop-ui/F_INT_02A.md)，全库搜索另行评估接口能力。

### FA-009 · P2 · 同主机的多个开发实例存在续期 Cookie 冲突风险

- **位置**：[backend 配置中开发 Cookie 名称和路径](../../backend/app/core/config.py#L31)、[Cookie 写入与属性](../../backend/app/routers/auth.py#L26)、[前端续期](../../frontend/src/stores/auth.ts#L93)。
- **触发与影响**：用同一 Chrome 配置同时登录相同主机名的不同端口。两个开发后端若都下发 `lifeos_refresh_dev`，且 Cookie 路径均为 `/api/auth`，同名 Cookie 不按端口隔离。后登录的实例可能让另一实例不能续期。此处按配置和浏览器 Cookie 作用域判断，未操作人工验收的两个实例，当前部署是否触发待验证。没有越权或跨账号数据混读的证据。
- **建议**：若需要并行人工验收，在隔离沙盒复验两个来源的签发与轮换，再按实际部署选择不同开发主机名或开发实例专用 Cookie 名。保留可信来源、会话匹配和现有退出保护。

### FA-010 · P2 · 浏览器夹具组合能让业务测试在关键断言之前失效

- **位置**：[v14_database.py，种子分支](../../frontend/tests/e2e/fixtures/v14_database.py#L293)、[core-pages.spec.ts，预期种子](../../frontend/tests/e2e-v14/core-pages.spec.ts#L48)、[beijing-workspace.spec.ts，导航数据断言](../../frontend/tests/e2e-v14/beijing-workspace.spec.ts#L56)。
- **复现**：将现有 `core-pages` 和导航用例与 `LIFEOS_F3_WORKFLOW_FIXTURES=1` 放在同一首次诊断运行。三个业务用例查找「共享目标」提前失败，导航用例已进入 `/goals`，随后同名目标断言失败。工作流夹具选择的是另一条种子分支。
- **影响与建议**：已确认测试工具链问题。用对应默认 `core` 夹具原样复跑，三个核心用例和两个导航／时区用例共 5 项全部通过。把夹具配置写成显式运行分组或先校验必需的种子，再进入交互断言。保留真实数据断言并区分「点入路由」与「数据已加载」。

### FA-011 · P3 · 旧版与新版业务集中在同一页面组件

- **位置**：[PlansView.vue](../../frontend/src/views/PlansView.vue#L24)、[HistoryView.vue](../../frontend/src/views/HistoryView.vue#L40)、[apiClient.ts](../../frontend/src/utils/apiClient.ts#L83)。
- **证据与影响**：约 769 行的每日计划页同时负责旧日程、当日执行、周期面板、日期路由及写入恢复。约 636 行的历史页同时承担月历、旧聚合、新版日统计和三种快照投影。约 775 行的 API 模块同时放置传输、验证和多领域适配。行数仅定位阅读成本，目前没有由文件体积导致的用户故障。
- **建议**：仅在相关整改时把可独立验证的界面或领域适配移至现有模块目录。保留既有 API 入口和跨模式测试，无需一次性重写。

## 页面覆盖

| 页面 | 重点核对 | 实证及范围 |
| --- | --- | --- |
| 总览 | 日统计、旧独立日程、简报过期、昼夜时钟。计划执行日、截止日和实际完成日分开。 | 三个统计口径对应各自字段。原 Chromium 用例在洛杉矶设备时区覆盖北京时间跨年午夜、历史选择和日期浮层。专项延迟前一日真实响应，其已记录完成次数为 0，当前日为 3。迟到响应后仍显示当前日。简报的过期计时、聚焦校对和作用域释放经代码核对。 |
| 习惯 | 当前规则、当日打卡、历史补记、周统计、归档和来源回执。 | 验证了今日打卡数据的单资源失败及刷新恢复。归档和快照的完整历史组合沿用已有测试证据，本轮未重做。 |
| 每日计划 | 计划执行、截止日、完成量、独立日程、版本冲突、周期模板。 | 收到了真实安排版本 409，确认再次保存会覆盖日期。日统计 503 后，可在到期事项区点击「重试」恢复统计。周期规则和其他恢复路径经源码和现有覆盖核对。 |
| 任务 | 模式路由、状态、创建、幂等、编辑、关联。 | 复现创建选项失败。原专项验证六种状态走精确动作，保留旧完成时间未知，普通任务的版本冲突与部分更新覆盖仍有效。 |
| 目标 | 列表、详情返回、里程碑、关联任务去重、创建后定位。 | 播放真实侧栏导航和浏览器返回，读取目标数据。原用例验证跨计划共享任务不重计。新增复现目标并发恢复覆盖。 |
| 长期计划 | 计划详情、阶段归属和关联、默认阶段收据、编辑恢复。 | 验证导航和现有阶段归属。默认阶段及恢复 UI 核对源码与已有用例，未重跑四类创建矩阵。 |
| 历史记录 | 月历、日期链接、实时与冻结统计、空状态、审计和周起始。 | 实测选日后刷新回跳，以及已有单日完成事件但月历无记录提示。静态确认 v1／v2／v3 冻结分流、原日期和会话隔离。未在本轮重做冻结快照全链路。 |
| 设置 | 周起始日、偏好加载和保存、会话切换、回收站及导入导出门禁。 | 从已有账户选未保存的周日，退出后登录夹具 B，确认仍为周一、无可保存的旧草稿，并且目标页没有前一账户的目标。数据包入口提示尚未开放，回收站实体操作仅作代码和现有覆盖核对。 |

在 Chromium 用实际侧栏进入八页，在 1440×900、375×812、320×812 共 24 个页面与视口组合等待对应业务数据或偏好控件显示，再比对页面和主内容区的 `scrollWidth` 与 `clientWidth`。测量范围内没有横向溢出。该检查采用普通种子记录，主要创建弹窗的横向动效验收见逐帧专项。

## 共享层与测试评估

- **请求和响应**：`apiClient` 有 15 秒限时、传输与 HTTP 分类和会话续期保护，Wire 层校验经过关键读取与收据。`versionedCache` 按资源与查询范围共享在途读取，检查会话及条目身份。`useWorkspaceQuery` 和 `useHabitRead` 用清理与代次防旧请求污染当前结果。发现的缺陷主要发生在消费层如何显示已知错误，或如何用已确认的最新版本重新构造写入。[请求层](../../frontend/src/utils/apiClient.ts#L83) · [版本缓存](../../frontend/src/stores/versionedCache.ts#L42) · [公共读取](../../frontend/src/stores/versionedWorkspace.ts#L31)
- **生命周期**：检查业务时钟、每日简报、跨标签缓存、字段动画和详情会话重置。时钟与简报在退出作用域时清理计时器、焦点和可见性监听。跨标签缓存关闭频道，清除计时。字段反馈仅对命中控件的节点调用动画，对同节点的再提交会取消上次动画，使用弱引用记录并遵循减少动态效果。当前没有确证的持续性内存泄漏。本轮没有长时间堆快照，活动会话中不同查询键逐步累积的规模尚未测量。[业务时钟](../../frontend/src/composables/useBusinessClock.ts#L7) · [简报](../../frontend/src/composables/useDailyBrief.ts#L73) · [跨标签缓存](../../frontend/src/stores/businessCacheSync.ts#L66) · [字段反馈](../../frontend/src/composables/useFormFieldFeedback.ts#L17)
- **账号与门禁**：路由先确认会话，回跳地址校验工作区路径；`core`、`read`、`legacy` 的可写入口分离。访问令牌保留在内存，续期用 HttpOnly Cookie。检查到客户端会移除旧本地 JWT。会话存储保存创建恢复元数据而非表单明文，按账号及操作范围识别；依然需要服务端保持权限和版本校验。本轮没有发现越权证据，浏览器换号结果只覆盖报告列出的页面和请求。[安全回跳](../../frontend/src/router/workspaceGuard.ts#L7) · [运行模式](../../frontend/src/config/api.ts#L7) · [会话 Store](../../frontend/src/stores/auth.ts#L35) · [创建意图](../../frontend/src/stores/createIntent.ts#L10)
- **公共组件覆盖**：登录注册、任务创建编辑、习惯编辑或管理、独立日程、规划创建编辑、安排、周期、审计日期等使用公共字段反馈。日期和单选下拉主要走 `BaseDatePicker` 与 `BaseSelect`。`MonthCalendar` 是展示历史的月历。原生 `time`、数字、复选框、搜索输入和少量 `textarea` 仍按实际用途存在，部分表单使用自身布局和错误行。三个主要创建弹窗的逐帧测试覆盖实际输入节点、部分日期和多字段、重复提交、窄屏与减少动态效果。三条弹窗用例的结果不能外推到登录、编辑或其他浏览器。[日期组件](../../frontend/src/components/common/BaseDatePicker.vue#L36) · [下拉组件](../../frontend/src/components/common/BaseSelect.vue#L21) · [公共弹窗](../../frontend/src/components/common/BaseModal.vue#L19) · [表单容器](../../frontend/src/components/common/EditorFormCard.vue#L18)
- **已有测试的盲区**：并发用例一般确认收到 409、保留草稿和锁定操作，需补「不同字段分别修改、确认版本后两边改动都保留」。写入或请求成功率不能代替“失败仍有明确恢复入口”。月历和日期深链接应分别断言 URL、选中日期、请求日期、可交互标记及实际汇总。单元测试适合验证旧响应丢弃、收据安全及时间函数，浏览器适合验证真实焦点、悬浮层、滚动范围及错误反馈。常规旧模式响应式套件与新版 `core` 用例使用不同配置，固定人工验收端口也有独立数据与浏览器配置。[任务冲突回归](../../frontend/tests/e2e-v14/core-pages.spec.ts#L110) · [安排回归](../../frontend/tests/e2e-v14/daily-execution.spec.ts#L65) · [动效逐帧用例](../../frontend/tests/e2e-v14/modal-field-motion.spec.ts#L117) · [旧模式运行器](../../frontend/tests/e2e/fixtures/run.mjs#L34)

## 验证记录

Chromium 158.0.8127.18 通过 Vite 同源代理访问真实 FastAPI。每次浏览器运行创建各自的 `.e2e/run-v14-*` SQLite 库，隔离夹具检查了 SQLite v17、`application_id=0x4C4F4532`、外键与完整性。模式为 `core`，快照协议为 v3，浏览器单 worker。指定 503 与迟到响应由 Playwright 局部注入，其余访问走真实 API。没有接入人工验收环境、其数据库或真实数据库。

| 检查 | 实际命令或运行范围 | 结果 |
| --- | --- | --- |
| 类型检查 | `npm run type-check` | 通过。 |
| 生产构建 | `core` 和 v3 环境下运行 `node node_modules/vite/bin/vite.js build --outDir .e2e/f-audit-01/dist` | 通过。首次通过 npm 传递 `--outDir` 时参数被转成位置参数，入口解析失败，随后用 Vite CLI 将产物定向至隔离目录。 |
| Node 定向 | `node --test --test-name-pattern='keyed create\|scoped forms\|late \|route guard\|stored JWT\|transport distinguishes\|command recovery\|preferences waits' tests/workspace.test.mjs` | 13 收集并执行，13 通过，0 失败，0 跳过。仅覆盖正则匹配范围。 |
| 现有 Chromium · 核心业务、导航和时区 | `VITE_LIFEOS_F3_MODE=core`，默认夹具，`npm run test:e2e:current -- core-pages.spec.ts beijing-workspace.spec.ts` | 5 收集，5 通过，0 失败，0 跳过。[JSON](../../frontend/test-results/run-v14-BPbbdp/report.json) |
| 现有 Chromium · 三个创建弹窗 | `node .e2e/f-audit-01/run.mjs` 首轮中的 `modal-field-motion.spec.ts` | 该文件 5 收集，5 通过，0 失败，0 跳过。覆盖绝对坐标、字段目标、横向溢出、复触发和减少动态效果。同一次运行的其他文件存在夹具不匹配，见下文。[本机 JSON](../../frontend/.e2e/f-audit-01/.e2e/run-v14-f-audit-01-82Dr9o/report.json) |
| 临时 Chromium 诊断 | `node .e2e/f-audit-01/run.mjs audit.spec.ts`，后续用 `--grep` 复核具体疑点 | 12 个不同诊断场景分批取得有效结果。诊断断言观测预期缺陷时，通过表示成功复现。[临时脚本](../../frontend/.e2e/f-audit-01/audit.spec.ts) · [并发覆盖与换号](../../frontend/.e2e/f-audit-01/.e2e/run-v14-f-audit-01-T32vY0/report.json) · [登录定位和迟到响应](../../frontend/.e2e/f-audit-01/.e2e/run-v14-f-audit-01-9WUyaM/report.json) · [打卡重复请求与重试](../../frontend/.e2e/f-audit-01/.e2e/run-v14-f-audit-01-6N4jWB/report.json) · [历史完成日](../../frontend/.e2e/f-audit-01/.e2e/run-v14-f-audit-01-aJFtMP/report.json) · [真实侧栏与三档宽度](../../frontend/.e2e/f-audit-01/.e2e/run-v14-f-audit-01-bYSJAb/report.json) |

首轮混合 Chromium 共 13 项，8 通过、5 失败、0 跳过。4 个已有用例混用工作流夹具，拆回原夹具复验通过。1 个临时用例拦截路径写成了 `/api/v2/tasks/creation-options`，依据真实契约和浏览器请求改正为 `/api/v2/task-creation-options` 后复验。后续只纠正诊断自身的问题，包括等待实际错误就绪、匹配 Ant Design Vue 可访问名称中的字间空格、统计真实 `/weekly-progress` 路径，以及用已记录事件而非整日确定总量验证历史覆盖不足的日期。没有更改既有用例及阈值。

临时诊断后续各组的执行结果按顺序为 10 通过／0 失败、5／3、4／1、1／1、1／0，均无跳过。历史标记用例改用可见关闭按钮，验证了完成事件确实显示在详情、从完成日移开选中状态后仍无圆点。连续整页跳转的布局诊断在 320 px 每日计划页遇到 Chromium `net::ERR_INSUFFICIENT_RESOURCES`，开发态动态模块加载失败，页面文档与会话续期请求返回 200。改用实际侧栏复核后完成全部 24 个组合。当前证据不足以认定生产环境有同样的故障。

`read` 和 `legacy` 门禁经源码及现有测试检查，本轮浏览器专测使用 `core`。人工环境使用的浏览器配置、全量兼容回归、产品视觉基准、完整后端套件以及长时间性能剖析未纳入本轮。已有业务与 UI 测试保持原状。忽略目录中连接证据的链接供当前工作区查阅。

## 建议整改顺序

1. FA-001 优先验证版本冲突后数据保全。为不同字段和同字段并发分别补回归，再覆盖规划四类表单与任务安排。
2. FA-002、FA-003 恢复日常核心入口的局部失败处理。可在习惯打卡读状态整改中同时核对 FA-007。
3. 处理历史日期和月历标记、登录错误定位、计划候选可达性。把真实浏览器下的静态布局、浮层和失败恢复加入各自验收条件。
4. 将浏览器夹具兼容性写入执行分组，按实际并行开发需要复核开发 Cookie。维持已有发布门禁和人工验收边界。

## F-AUDIT-01-FIX-A

用户已批准整改 FA-001、FA-002、FA-003。本轮使用原有请求、校验、提交锁和发布门禁，后端契约与数据库结构沿用原定义。

| 问题 | 根因与整改结果 |
| --- | --- |
| FA-001 | 保存使用原始字段与用户草稿的差量。409 或响应未知时读回最新值，三方比较后合并不同字段。同字段冲突逐项列出服务器和草稿值，用户可以明确选择其中一组冲突值，再编辑和保存。采用后以该次读回为新基线，每次写入仍传版本。再次发生冲突时重新核对。读回已包含同样的变更时，继续保存不会重复写入。适用于目标、里程碑、长期计划、阶段、任务、任务安排、周期模板及单个周期执行。 |
| FA-002 | 成功读取该日规则与打卡记录后才判定「当日不打卡」「待打卡」或「已打卡」。当日清单在读取中或失败时显示独立状态，阻止未确认状态下的打卡，原地重试成功后恢复。历史补记继续使用已有的重试入口。 |
| FA-003 | 可写模式下，创建选项的网络、超时及可重试 HTTP 故障只限制依赖该选项的动作。名称等基础字段可以照常提交，并继续使用服务端验证和幂等收据。高级设置中可重试读取习惯选项，草稿和已选择的习惯保留。即时完成仍重新获取日期与联动资格并要求用户确认。接口缺失、响应协议不兼容和只读模式保留现有门禁。 |

公共三方比较与冲突核对使用 [useEditConflict.ts](../../frontend/src/composables/useEditConflict.ts) 和 [EditConflictReview.vue](../../frontend/src/components/common/EditConflictReview.vue)。已有版本保护的状态命令、关联写入和回收不提交多字段草稿，沿用原有命令或关系校验。旧版无版本字段的编辑 API 保持原契约。

### 修复前的证据

审计已在同一工作区代码上记录目标名称与任务安排日期被覆盖，以及两条读取 503 的失败表现。本轮复用触发顺序和真实请求核对。[并发与首次故障记录](../../frontend/.e2e/f-audit-01/.e2e/run-v14-f-audit-01-T32vY0/report.json) · [读取失败复验](../../frontend/.e2e/f-audit-01/.e2e/run-v14-f-audit-01-6N4jWB/report.json)

### 整改验证

专项见 [audit-fix-a.spec.ts](../../frontend/tests/e2e-v14/audit-fix-a.spec.ts)。其中不同字段并发逐笔检查首次写入 409、重试的精确 PATCH 字段、版本递增和最终 GET。任务同字段冲突连续两次由独立 API 客户端写入，验证两次都需明确确认。周期同时覆盖模板规则和一次执行的独立版本。选项失败验证可恢复普通创建，响应畸形验证发布门禁，原收据与即时完成由相应专项共同验证。

浏览器使用隔离 `core`／`read` 与快照 v3。每组自动创建 SQLite v17 库并验证隔离标记、外键和完整性。测试写入只涉及独立夹具，不接入固定验收或真实数据库。P2、P3 继续保留原审计状态。

| 命令与环境 | 实际结果 |
| --- | --- |
| `npm run type-check` 及 `core`／v3 下运行 `npm.cmd run build -- --outDir=.e2e/f-audit-fix-a-final-dist` | 通过。首个类型检查发现目标草稿读取了资源中不存在的排序字段，使用原有默认值后复验。最终构建产物写入独立忽略目录。 |
| `node --test --test-name-pattern='edit conflict\|scoped forms\|keyed create\|command recovery\|transport distinguishes\|late old-account' tests/workspace.test.mjs` | 7 收集，7 通过，0 失败，0 跳过。新用例覆盖同值合并、清空和零值，以及再次核对。 |
| `core`，`LIFEOS_F3_EXECUTION_FIXTURES=1`，`npm run test:e2e:current -- audit-fix-a.spec.ts` | 首轮 12 收集，12 通过，0 失败，0 跳过。[JSON](../../frontend/test-results/run-v14-7Q7Rfd/report.json) |
| 同模式，`npm.cmd run test:e2e:current -- audit-fix-a.spec.ts task-create.spec.ts planning-review.spec.ts` | 21 收集，20 通过，1 失败，0 跳过。新增专项 13 项全部通过，规划表单 4 项全部通过。旧后端测试用部分名称匹配到了夹具任务行的编辑按钮。已将此断言收紧到创建按钮的精确名称，并要求先观察服务不兼容提示。[JSON](../../frontend/test-results/run-v14-Fs0HP2/report.json) |
| 同模式，`npm.cmd run test:e2e:current -- core-pages.spec.ts daily-execution.spec.ts task-create.spec.ts` | 12 收集，10 通过，2 失败，0 跳过。旧后端门禁和任务创建回归 4 项全部通过。其余首次失败分别为同字段冲突提示重复显示服务器标题，以及安排进入核对状态后，禁用的日期控件无法接受 Escape。随后去掉重复内容，安排核对时保留日期控件的键盘访问，保存持续锁定。[JSON](../../frontend/test-results/run-v14-co2Hyl/report.json) |
| `read`，`npm.cmd run test:e2e:current -- task-create.spec.ts` | 1 收集，1 通过，0 失败，0 跳过。只读模式继续关闭创建入口。[JSON](../../frontend/test-results/run-v14-6RXmEX/report.json) |
| `core`，`LIFEOS_F3_EXECUTION_FIXTURES=1`，`npm.cmd run test:e2e:current -- core-pages.spec.ts daily-execution.spec.ts` | 最终复验 8 收集，8 通过，0 失败，0 跳过。两个 UI 回归按原断言复验，覆盖任务同字段核对、安排 Escape 关闭与焦点返回，并验证相关习惯联动和周期功能。[JSON](../../frontend/test-results/run-v14-XqDX8G/report.json) |

整改专项及相关回归分组共验证 30 个不同的 Chromium 场景。FA-001、FA-002、FA-003 已修复并通过隔离验证，等待人工复验。后端无契约改动，其他审计项沿用原优先级和状态。

## F-AUDIT-01-FIX-B

### 整改范围

| 问题 | 修复与核对 | 实施文件 |
| --- | --- | --- |
| FA-004 | 月历选日同步到当前地址，保留趋势参数。浏览月份不改所选日期，「回到今天」删除日期参数。 | [HistoryView](../../frontend/src/views/HistoryView.vue) |
| FA-005 | 在原有月历记录来源上合并实际完成事件日期，使用现有 `/api/v2/history/events` 的月范围、事件类型和游标；失败可重试。单日统计的未知值与冻结快照口径保持原样。 | [liveHistory](../../frontend/src/stores/liveHistory.ts) · [MonthCalendar](../../frontend/src/components/history/MonthCalendar.vue) |
| FA-006 | 登录和注册共用固定尺寸反馈区域，允许长提示在区域内滚动。维持居中尺寸、校验样式和无障碍错误提示。 | [AuthDialog](../../frontend/src/components/layout/AuthDialog.vue) |
| FA-007 | 收据监听只展示反馈。写入通过已有缓存层使本标签的习惯读取失效一次，再通知其他标签按自己的会话重读。习惯页未使用时不主动创建 Store。 | [HabitsView](../../frontend/src/views/HabitsView.vue) · [habits](../../frontend/src/stores/habits.ts) · [versionedCache](../../frontend/src/stores/versionedCache.ts) · [businessCacheSync](../../frontend/src/stores/businessCacheSync.ts) |
| FA-008 | 已扩证。隔离账号有 55 条计划，接口第二批仍有 5 条，旧选择器首批显示 50 条。任务详情用已有 `offset`／`limit` 读取，每批显示最多 50 条并预读一条判断后续是否存在，跨批保留所选计划及关联核对结果。 | [TaskDetailView](../../frontend/src/views/TaskDetailView.vue) · [修复前浏览器记录](../../frontend/test-results/run-v14-IGhrtq/report.json) |
| FA-009 | 已扩证。用同一 Chromium 上下文登录两个同主机隔离实例，原同名 Cookie 被覆盖，第一实例刷新从有效会话变为 401。隔离启动器按对外端口派生开发 Cookie 名称。浏览器仍按主机和路径发送 Cookie，后端只处理自己的名称。生产 Cookie 格式及受信来源检查保留。 | [开发配置](../../backend/app/core/config.py) · [隔离启动器](../../backend/scripts/dev_isolated.py) · [修复前浏览器记录](../../frontend/test-results/dev-sessions-8c061266e05a/report.json) |
| FA-010 | 基础页面与使用历史流的用例分组，各组运行在新的 v17 库。安排与习惯源回归也与会改动同一夹具对象的 FIX-A 分库。保留业务断言及各分组退出码。 | [运行器](../../frontend/tests/e2e/fixtures/v14_run.mjs) · [E2E 手册](../../frontend/docs/E2E_TESTING.md) |

运行中的 `15173`、`15732` 均为 `core`／v3，健康检查均为 HTTP 200。固定端口已占用，双登录流程用 `15273`、`15832` 的一次性配置验证。既有进程下一次经原启动命令启动时加载新 Cookie 名称，届时需重新登录。隔离流程未观察到跨账号业务数据读取或退出一端影响另一端。未打开真实数据库，人工验收数据未参与写入验证。[启动方式](../features/desktop-ui/F_INT_01.md#启动)

首次合并 Chromium 运行收集 24 项，通过 18 项，失败 6 项。历史完成标记已出现，详情断言补查任务标题所在记录行。历史刷新已通过，随后的整页快速跳转与后退出现一次续期请求中止，紧接两次 409。改用实际侧栏 SPA 导航后日期随浏览器后退恢复，快速整页跳转下的续期行为单独保留待核。习惯次数用例首轮沿用已被 FIX-A 打卡的行，随后创建专用习惯。选择器分页按钮首轮未正确注册，浏览器实见为非交互元素，随后改为显式导入 `Button`。安排与习惯来源的断言在共享库暴露了夹具顺序依赖，改由运行器分库处理。[首轮 JSON](../../frontend/test-results/run-v14-b6L1vu/report.json)

第二轮审计组 19 项中 18 项通过。次数用例误用统计接口的查询参数名，漏计七日统计。按 Chromium Trace 的页面和查询参数重新核对，打卡后的当前页与另一个标签各发出一次当天打卡清单、一次周进度和一次七日统计。用例改按契约的 `start_date`／`end_date` 计数。日常执行组在新库中 5 项全部通过，包括任务联动、独立来源和取消打卡。[审计组 JSON](../../frontend/test-results/run-v14-7FOLJl/report.json) · [日常执行 JSON](../../frontend/test-results/run-v14-sAAzKX/report.json)

### 专项与相关回归

| 命令与环境 | 实际结果 |
| --- | --- |
| `npm.cmd run type-check`，`core`／v3 下 `npm.cmd run build -- --outDir=.e2e/f-audit-fix-b-final-dist` | 均通过。 |
| `node --test --test-name-pattern='F2 query keys\|F2 successful mutations\|F2 command recovery\|F2 Shanghai date\|history completion marks' tests/workspace.test.mjs` | 5 通过，0 失败，0 跳过。覆盖事件续页和去重、按写入失效及保留冻结数据、并发命令收据恢复。中间一次验证发现桥接会提前创建习惯 Store 并发起读取，改为由已有 Store 注册刷新后原断言通过。 |
| `core`、`LIFEOS_F3_EXECUTION_FIXTURES=1`，`npm.cmd run test:e2e:current -- audit-fix-b.spec.ts daily-execution.spec.ts audit-fix-a.spec.ts` | FIX-A 的 13 项全部通过。日常执行独立库 5/5。新增专项计数复验另见下文。 |
| 同模式，`npm.cmd run test:e2e:current -- audit-fix-b.spec.ts` | 最终 6 通过，0 失败，0 跳过。选日、刷新和浏览器后退，实际完成月历，1440px／390px 登录错误位置与溢出，打卡单次读及另一标签同步，55 条计划跨批保留关联。[最终专项 JSON](../../frontend/test-results/run-v14-0S3D7H/report.json) |
| `core`、`LIFEOS_F3_WORKFLOW_FIXTURES=1`，`npm.cmd run test:e2e:current -- core-pages.spec.ts beijing-workspace.spec.ts core-workflow.spec.ts` | 基础夹具 5/5，工作流夹具 5/5，均 0 失败、0 跳过。覆盖共享对象、路由、跨页关系、快照和操作恢复。[基础 JSON](../../frontend/test-results/run-v14-U631kf/report.json) · [工作流 JSON](../../frontend/test-results/run-v14-ycKXoo/report.json) |
| `LIFEOS_DEV_SESSIONS_ALTERNATE=1`，`node node_modules/@playwright/test/cli.js test --config=playwright.dev-sessions.config.ts` | 1 通过，0 失败、0 跳过。复验同浏览器两个隔离实例的登录、续期、退出、不同账号重登，以及各自的任务和空列表。固定端口已占用时安全退出的尝试未收集测试。[双实例 JSON](../../frontend/test-results/dev-sessions-b80f82b623d1/report.json) |
| 在 `backend/` 运行 `./.venv/Scripts/python.exe -B -m unittest discover -s tests -p test_dev_isolated.py` | 7 通过，0 失败、0 跳过。 |
| 在 `backend/` 用 `./.venv/Scripts/python.exe -B tests/run_isolated.py` 执行 `test_auth_sessions.CookieSessionTests` 的 `test_cookie_modes_and_rotation_store_only_digests`、`test_production_cookie_and_deletion_attributes`、`test_origin_is_required_before_cookie_side_effects` 和 `test_logout_switch_and_legacy_bearer` | 4 通过，0 失败、0 跳过。最初在普通沙箱运行全认证模块，首例未返回，结束该次测试；随后只运行相关的四项。 |

### 交付状态

- **已修复并通过隔离验证**：FA-004 至 FA-010。最终证据覆盖 35 个不同的 Chromium 场景、5 项 Node 及 11 项 Python，复验范围内无未解决的失败或跳过。未运行无关全量测试。
- **已排除的风险**：双实例专项覆盖了跨实例业务缓存、退出和换号串扰，测试中两实例均始终显示各自数据。认证接口的生产 Cookie、可信来源与旧客户端退出兼容已回归。
- **仍待验证**：运行中的 `15173`、`15732` 在正常重启后加载各自新 Cookie 配置的现场复验。另有一次隔离 Trace 记录快速整页导航中止认证续期，随后返回 409。该问题的触发稳定性和影响范围待核。
- **暂缓**：FA-011（P3）。偶发闪烁仍缺稳定触发步骤，本轮修复已复现的重复读取。
