# F-INT-02C 前端规划创建验收

## 实施结果

| 创建入口 | 表单及提交 | 成功后的定位 |
| --- | --- | --- |
| 目标列表 → 新建目标 | 默认只填名称。更多设置可选类型、分类、描述、开始日和目标日。未填开始日时由服务端按北京时间确定。 | 根据收据中的目标 ID 进入详情。 |
| 目标详情 → 里程碑 → 新建里程碑 | 名称必填，描述与预计完成日选填。预计完成日不受父目标日期区间限制。 | 留在原目标详情，按收据 ID 翻到对应列表页，滚动并聚焦新行。 |
| 长期计划列表 → 新建计划 | 预填可编辑的持续型和北京时间当天。更多设置可填结束日、分类和描述。由用户主动启用阶段管理。 | 根据收据中的计划 ID 进入详情。启用阶段管理时使用同一收据的 `default_phase_id` 定位默认阶段。 |
| 计划详情 → 阶段 → 新建阶段 | 名称和开始日必填，开始日预填北京时间当天。结束日选填。位置由服务端分配并追加。 | 留在原计划详情，按收据 ID 定位，支持第二页及刷新恢复。 |

常规创建为打开、填写名称、提交三步。表单共用现有弹窗、输入、日期、下拉、动效和提交锁。字段错误保留草稿和焦点。成功由已校验的响应或原收据确认，然后显示轻提示。两个子项遇到已归档父项时显示「恢复后可新建」。父项在表单打开后归档时，保留服务端 409 文案和输入。

四类创建通过 `planningApi` 与领域 Store 使用共用 `keyedCreate`。发送前以账号和完整创建路径保存 UUIDv4、请求指纹和适用日期。响应未知时先查原收据，明确查不到后才允许用原内容与原键重试。子项收据校验父 ID。跨刷新只保留恢复所需的元数据，当收据仍不存在且需要重试时，须重新输入原内容。同一页内保留原表单输入。后端采用已完成的最终契约。[规划创建契约](../../BACKEND_API_CONTRACT.md#规划实体创建接入f-int-02c)

## Figma 对照及浏览器截图

官方 Figma 接口达到 Starter 调用额度限制。由本地 Figma MCP 回读七处已冻结节点，并核对 Desktop 审阅导出和目标更多设置原尺寸。使用简洁态 480 px、更多设置 584 px 的表单宽度，复用 LifeOS 的弹窗、颜色、检查框和公共日历。背景采用各页面的真实业务布局，错误和恢复作为表单内的状态展示。截图为隔离测试账号、1440×900 Chromium 的实际渲染。[官方实施索引](UI_IMPLEMENTATION_INDEX.md)

- [目标必填](../../../frontend/.e2e/f-int-02c/goal-required.png) · [目标更多设置](../../../frontend/.e2e/f-int-02c/goal-advanced.png) · [里程碑](../../../frontend/.e2e/f-int-02c/milestone.png)
- [计划默认](../../../frontend/.e2e/f-int-02c/plan-default.png) · [计划更多设置](../../../frontend/.e2e/f-int-02c/plan-advanced.png) · [计划阶段](../../../frontend/.e2e/f-int-02c/phase.png)
- [创建结果待核对](../../../frontend/.e2e/f-int-02c/result-unknown.png)

## 修改文件

- 规划表单及入口。`frontend/src/components/planning/PlanningCreateDialog.vue`、`PlanningCatalog.vue`、`PlanningDetail.vue`。
- 字段控件。`frontend/src/components/common/BaseDatePicker.vue`、`EditorFormCard.vue`。
- 详情与定位。`frontend/src/views/GoalDetailView.vue`、`PlanDetailView.vue`、`frontend/src/composables/usePlanningChildFocus.ts`。
- API 和 Store。`frontend/src/utils/planningApi.ts`、`frontend/src/stores/goals.ts`、`longTermPlans.ts`、`versionedWorkspace.ts`。
- 专项测试。`frontend/tests/e2e-v14/planning-create.spec.ts`、`core-pages.spec.ts`。
- 台账、状态与设计索引。`docs/context/PROJECT_STATUS.md`、`docs/features/desktop-ui/TASKS.md`、`UI_IMPLEMENTATION_INDEX.md` 及本报告。

## 验证

所有创建写入验证均使用独立 SQLite v17。命令在 `frontend` 中运行。

| 批次 | 命令及实际结果 |
| --- | --- |
| 静态检查与构建 | `npm run type-check`、`npm run build` 退出 0。 |
| Node | `npm test` 65/65，0 失败，0 跳过。 |
| 目标首轮 | `core` + `LIFEOS_PLANNING_CASE=goal`，`npm run test:e2e:current -- planning-create.spec.ts`，2/2。[报告](../../../frontend/test-results/run-v14-WFVOLT/report.json) |
| 里程碑首轮及复验 | `core` + `LIFEOS_PLANNING_CASE=milestone`，同上。首轮 2/3，归档用例已通过 409、保留草稿和恢复提示的断言，随后等待关闭按钮超时。Ant Design Vue 显示的可访问名称含空格，按实际名称匹配后，3/3。[首轮](../../../frontend/test-results/run-v14-ISdQk8/report.json) · [复验](../../../frontend/test-results/run-v14-4LICFo/report.json) |
| 长期计划首轮 | `core` + `LIFEOS_PLANNING_CASE=plan`，同上，3/3。包括未启用、启用及刷新恢复默认阶段。[报告](../../../frontend/test-results/run-v14-jAt9ck/report.json) |
| 计划阶段首轮 | `core` + `LIFEOS_PLANNING_CASE=phase`，同上，3/3。包括归档排序位置、翻页定位、375px 及父项 409。[报告](../../../frontend/test-results/run-v14-uJRRPt/report.json) |
| 合并 `core` 回归 | `npm run test:e2e:current -- planning-create.spec.ts core-pages.spec.ts task-create.spec.ts beijing-workspace.spec.ts`，22/22，0 失败，0 跳过。包括四类新建、收据 404 后按原键重试、关系操作、任务创建、导航及公共日历。[报告](../../../frontend/test-results/run-v14-nXTIHW/report.json) |
| `read` 门禁 | `npm run test:e2e:current -- planning-create.spec.ts core-pages.spec.ts task-create.spec.ts`，3/3，0 失败，0 跳过。[报告](../../../frontend/test-results/run-v14-Ulym3E/report.json) |
| `legacy` 门禁首轮 | `npm run test:e2e:current -- planning-create.spec.ts`，0/1。兼容夹具未预置新版账号，测试在登录时收到 401。复验改用临时库真实注册，沿用路由与门禁检查。[首轮](../../../frontend/test-results/run-v14-kMpAHA/report.json) |
| `legacy` 门禁复验 | 同上，1/1，0 失败，0 跳过。已登录，直接访问两个规划路径保持兼容行为，四类入口不可用。[报告](../../../frontend/test-results/run-v14-Yt8czF/report.json) |
| 320 px 键盘专项与最终创建复验 | `core` + `LIFEOS_PLANNING_CASE=viewport` 首轮 0/1。弹窗能用 Esc 关闭，焦点未回到触发按钮。补齐显式焦点恢复后，清除专项筛选并复跑 `planning-create.spec.ts`，14/14，0 失败，0 跳过。保留窄屏、Esc 和焦点断言，并验证可修改预填开始日期。[首轮](../../../frontend/test-results/run-v14-08PWLB/report.json) · [复验](../../../frontend/test-results/run-v14-M2x5Tb/report.json) |

按互不重复的场景计，Chromium 最终覆盖 27 项，全部通过，0 跳过。其中 `core` 23 项、`read` 3 项、`legacy` 1 项。早期失败及后续复验分别保留。焦点修复后重新执行类型检查和生产构建，均通过。

旧回归中关于 `core` 只有任务可新建的断言，按本轮已授权的四类入口正向验证。没有点击提交时仍断言没有创建请求。`read` 中零新版写入和兼容日程可写的断言保留。未重跑无关后端全量或截图基准。

## 人工验收

[目标列表](http://127.0.0.1:15732/goals) · [长期计划列表](http://127.0.0.1:15732/long-term-plans)。固定验收实例已启动，后端健康响应 200，同源配置为 `core` + 历史 v3，已读到新版表单模块。用原验收账号登录。下次从项目根目录执行：

```powershell
.\backend\.venv\Scripts\python.exe -B backend/scripts/dev_isolated.py --review
```

人工验收待确认。四类入口以外的功能按现有发布门禁运行。后端 API、迁移与真实数据库未改动，人工验收库未写入测试业务数据。

## 人工验收问题整改

- 校验采用 Figma `57:254` 的字段错误与恢复状态。规划创建和编辑在一次提交中显示所有错误字段，并在同一帧发起轻微水平震动。开启系统减少动态效果时仅保留错误样式、提示及焦点。日期输入同时检查格式与前后顺序，修正后更新字段反馈。
- 目标和长期计划详情增加带图标的列表返回按钮。筛选和页码沿用路由参数，当前会话内从列表进入详情后恢复选中项和滚动位置。打开直接链接时可返回对应列表。
- 编辑里程碑、长期计划和阶段使用公共弹窗、表单、日历和下拉框。参考冻结的创建弹窗及父项说明（`72:40`、`72:84`），编辑弹窗桌面宽度为 480 px，高度随表单内容变化。保留当前详情页布局，并沿用现有冲突核对和草稿行为。
- 关联面板统一选择区和操作区的对齐，条目分层展示名称、类型、现有状态及阶段。解除关联使用浅色描边按钮，保留原关联语义。
- 偶发闪烁待有稳定触发步骤后处理，本轮未改页面刷新机制。

整改涉及 `BaseDatePicker.vue`、`EditorFormCard.vue`、`PlanningCreateDialog.vue`、`PlanningEditDialog.vue`、`PlanningCatalog.vue`、`PlanningDetail.vue`、`PlanningRelationPanel.vue`、`usePlanningFieldFeedback.ts`、`GoalDetailView.vue`、`PlanDetailView.vue`、`TaskDetailView.vue` 及 `planning-review.spec.ts`。

固定验收实例保持 `15732`、`core` 和历史 v3。健康响应 200，前端已加载整改后的编辑组件。只读复核验收库的 v17 隔离标记、已有 9 条 F-INT-02C 业务记录及子项归属均一致。所有写入、版本冲突和解除关联的验证均通过单独的 SQLite v17 测试库执行。

首轮 `core` 专项 17/21。修复 Ant 按钮自动空格影响「保存」的可访问名称，以及无效日期改正时控件可能回退到旧值的问题。另有两项测试读取时机问题，分别等待详情路由真正进入后再刷新，以及将弹窗尺寸测量限定在内容层。加入北京时间工作区用例的合并复验为 22/23，唯一失败是在开场动画中跨帧读取按钮坐标。复验改为同一浏览器帧读取两个按钮，保留同一行的精确断言。[首轮报告](../../../frontend/test-results/run-v14-AjLr3z/report.json) · [合并复验报告](../../../frontend/test-results/run-v14-QGWfqa/report.json)

| 范围 | 命令（在 `frontend` 执行） | 实际结果 |
| --- | --- | --- |
| 类型与构建 | `npm run type-check`、`npm run build` | 均退出 0 |
| `core` 关联、收据及共享工作区 | `npm run test:e2e:current -- core-pages.spec.ts planning-create.spec.ts beijing-workspace.spec.ts planning-review.spec.ts` | 合并复验中既有 19 项全通过。4 项新增专项最终结果见下一行 |
| `core` 整改最终专项 | `npm run test:e2e:current -- planning-review.spec.ts` | 4/4，0 失败，0 跳过。包括多字段和减少动态效果、返回及滚动、三类弹窗的进出场和保存、1440/375 px 关联对齐及解除后保留任务。[最终专项](../../../frontend/test-results/run-v14-54acAe/report.json) |
| `read` 门禁与路由 | `npm run test:e2e:current -- core-pages.spec.ts planning-create.spec.ts` | 2/2，0 失败，0 跳过。旧日程写入和已有详情访问保留，规划写入口隐藏。[只读回归](../../../frontend/test-results/run-v14-ySAed2/report.json) |

按不同场景计，最终共 25 项通过，0 项跳过。写入均来自临时测试库。

浏览器截图：[多字段校验](../../../frontend/test-results/run-v14-54acAe/planning-review-planning-v-3635c-and-clears-corrected-errors/planning-errors.png) · [编辑里程碑](../../../frontend/test-results/run-v14-54acAe/planning-review-planning-e-6019c-rent-context-and-real-saves/编辑里程碑.png) · [编辑长期计划](../../../frontend/test-results/run-v14-54acAe/planning-review-planning-e-6019c-rent-context-and-real-saves/编辑长期计划.png) · [编辑阶段](../../../frontend/test-results/run-v14-54acAe/planning-review-planning-e-6019c-rent-context-and-real-saves/编辑阶段.png) · [窄屏关联](../../../frontend/test-results/run-v14-54acAe/planning-review-associatio-3bf39-and-unlink-retains-the-task/relations-375.png)

## 校验动效与阶段追加复验

人工已通过返回按钮、编辑弹窗布局、关联面板与解除关联按钮。本轮集中处理错误动效和阶段追加，偶发闪烁仍待稳定复现。

- 旧版 Chromium 逐帧复现。名称框与日期框均启动了 170 ms 动画。旧的缓出曲线与单个顶点使左右峰值在实际渲染帧中只达到约 1.89 px 和 1.78 px，红框比移动明显。旧测试记录了动画调用，未测量实际屏幕位移。[修复前 1/2](../../../frontend/test-results/run-v14-NTwjbd/report.json)
- 抽取 `useFormFieldFeedback` 给表单复用。使用 200 ms 的递减震动，首个左右峰值短暂停留在 4 px，使通常的浏览器渲染帧能显示峰值。重复提交会取消旧动画并重新播放，系统减少动态效果时保留错误与焦点。
- 独立 v17 库中连续从新建阶段弹窗创建「专项阶段丙」「专项阶段甲」「专项阶段乙」。三个 POST 都省略 `position` 并返回 201，位置为 1、2、3。默认阶段位置为 0，API 列表与刷新后的页面均按 0、1、2、3 排列。无需修改排序规则。

最终 Chromium 渲染帧中，单独空名称键盘提交、多字段同时出错和再次点击提交均达到 −4 px 至 +4 px，动画持续 200 ms。减少动态效果模式下各帧位移为 0，仍显示校验错误。新建阶段和规划编辑弹窗的进出场均通过验证。

在 `frontend` 以 `VITE_LIFEOS_F3_MODE=core`、`LIFEOS_PLANNING_CASE=phase` 运行 `npm run test:e2e:current -- planning-feedback.spec.ts planning-create.spec.ts planning-review.spec.ts`，9 项通过、0 失败、0 跳过。另通过 `npm run type-check`、`npm run build` 和 `git diff --check`。[最终报告与逐帧附件](../../../frontend/test-results/run-v14-Yx0KGm/report.json)

固定验收实例 `15732` 健康响应 200，确认为新版和历史 v3，已提供 200 ms 动效模块。所有本轮写入使用临时测试库。固定库通过 v17 隔离标记和原有 9 条专项记录的只读核对。

## 公共表单校验反馈覆盖

根因是实际使用的「新建任务」沿用 `TaskFormCard` 自己的错误状态和焦点代码，未调用规划表单所用的公共震动。统一入口仍为 `useFormFieldFeedback`，保留 Web Animations API、200 ms、左右 4 px 和系统减少动态效果偏好。

| 状态 | 表单与字段 |
| --- | --- |
| 原已接入 | 目标、长期计划、里程碑和计划阶段的创建与编辑。继续使用原有校验、红框及动效 |
| 本轮接入 | 新版和兼容任务创建、兼容任务编辑、恢复原任务输入、新版任务编辑。覆盖标题和各表单原有日期字段 |
| 本轮接入 | 习惯创建、编辑、预约修改、归档及恢复。覆盖名称、每周目标次数和生效日期 |
| 本轮接入 | 每日独立日程创建、编辑和恢复输入，任务安排编辑。覆盖标题、日期和浏览器判定为无效的原生时间输入 |
| 本轮接入 | 登录与注册。覆盖必填项及密码确认。认证失败等无法归因到特定字段的错误保留原提示 |
| 本轮接入 | 周期规则编辑、周期执行生成、审计日期查询以及目标、长期计划和计划阶段的提醒操作 |
| 不适用 | 仅确认的操作、从有效选项中选择且空选已禁用提交的关联操作、无需显式校验提交的筛选和只读日期切换，以及无法定位到输入的网络、权限或并发错误 |

`15173` 与 `15732` 均在线并使用 `core` 和历史 v3。通用实例通过 `18171` 使用 `.lifeos-dev/default/lifeos-dev.sqlite`，固定验收通过 `18732` 使用 `.lifeos-dev/f-ui-02-review/lifeos-dev.sqlite`。两个文件经只读确认各为独立 SQLite v17，开发库标记一致。人工验收库与通用库均保持原数据。

在 `15173` 原登录标签通过 Computer Use 点击空名称「创建任务」，确认实际控件进入红色错误态并获取焦点，短时离散采样未用于推断完整播放。长期计划的连续帧由本机有界面 Chrome（`channel: 'chrome'`、`headless: false`）在独立测试会话采集。首个多字段提交 17 帧，重复提交 38 帧，单独空名称键盘提交 35 帧。正常模式的目标输入节点全程保持挂载，位移达到 −4 px 至 +4 px，触发 `finish` 并回到 0。减少动态效果模式采集 41 帧，位移全程为 0。[有界面 Chrome 连续帧附件](../../../frontend/test-results/run-v14-8IFnhQ/report.json)

本轮验证命令均从 `frontend` 执行。

| 运行 | 验证结果 |
| --- | --- |
| `npm run type-check`、`npm run build` | 均通过 |
| `core`、`LIFEOS_F3_EXECUTION_FIXTURES=1`，`npm run test:e2e:current -- form-feedback.spec.ts` | 8/8 通过，0 跳过。覆盖真实按钮提交、多错同步、反复触发、减少动态效果和独立表单各自的错误控件。[报告](../../../frontend/test-results/run-v14-kcVEi9/report.json) |
| `legacy`，`npm run test:e2e:current -- form-feedback.spec.ts` | 1/1 通过，0 跳过。兼容任务创建与编辑均覆盖。[报告](../../../frontend/test-results/run-v14-CekAcB/report.json) |
| `task-create.spec.ts` | 实际任务创建、完成确认、原收据恢复和兼容门禁 4/4 通过。[合并复验](../../../frontend/test-results/run-v14-8IFnhQ/report.json) |
| `core`、`LIFEOS_VISIBLE_CHROME=1`，`npm run test:e2e:current -- planning-feedback.spec.ts` | 2/2 通过，0 跳过。默认长期计划弹窗不展开更多设置，直接点击空名称提交，采集 34 帧。位移 −4 px 至 +4 px，实际输入框全程挂载，200 ms 后触发 `finish` 并回到 0。[最终连续帧](../../../frontend/test-results/run-v14-TpglEq/report.json) |

合并首轮先后遇到习惯管理菜单标签、日历浮层、下拉真实输入节点和关闭按钮定位问题。将下拉的无障碍状态放在实际 combobox 输入，修正测试路径后，新版专项 8/8。保留位移、红框、焦点和动画结束断言。[合并首轮](../../../frontend/test-results/run-v14-atTCF2/report.json) · [合并复验](../../../frontend/test-results/run-v14-8IFnhQ/report.json)

按不同场景计，最终 15 项通过，0 失败，0 跳过。两套验收服务最终健康响应均为 200，且均提供接入后的任务表单。

## 校验动效滚动与弹窗定位整改

在实际有界面 Chrome 的隔离测试实例复现。新建任务、新建目标和新建长期计划的名称 ID 均落在可见的原生输入框，调用 `animate()` 的节点均为该 `INPUT`。多字段日期错误的目标是包住实际日期输入的 `.ant-picker`。弹窗、标题栏和整个表单未收到字段震动调用。[修复前逐帧报告](../../../frontend/test-results/run-v14-tC05cK/report.json)

旧 `.ant-modal-body` 设置纵向自动滚动，Chrome 将横向溢出也计算为 `auto`。全宽输入右移 4 px 时，正文 `scrollWidth` 超过 `clientWidth` 4 px，原生横向滚动条占高 15 px。居中弹窗因高度改变同步上移 7.5 px，滚动条消失后回到原位。高级表单首次显示日期错误的提示段还会另增约 28.8 px 高度。

在包含输入表单的弹窗正文两侧使用等量内边距和负外边距，给移动的字段预留 8 px，保留原控件宽度、位置与纵向滚动。嵌入式表单用原有操作区间距预留错误提示的位置。规划编辑保留其原有间距。字段动效仍为 200 ms、左右各 4 px，保留原弹窗变换和过渡。

修复后在 1440×900 和 375×620 实际有界面 Chrome 逐帧复验。以下宽度按正文 `scrollWidth / clientWidth` 记录。测试也记录了外层、标题、表单和其他输入的绝对坐标。

| 场景 | 字段水平位移及最终位置 | 弹窗 x/y 最大变化 | 正文宽度 |
| --- | --- | --- | --- |
| 新建任务、新建目标、新建长期计划 | −4 至 +4 px，最终 0 | 0 px | 各帧 448 / 448 px |
| 名称与日期同时错误，首次和重复提交 | 两个字段均为 −4 至 +4 px，最终 0 | 0 px | 各帧 552 / 552 px |
| 减少动态效果 | 全程 0 | 0 px | 各帧 552 / 552 px |
| 窄屏，正文需要纵向滚动 | −4 至 +4 px，最终 0 | 0 px | 各帧 328 / 328 px |

正文各帧的横向滚动条占高均为 0。日期浮层出现在滚动正文之外，日期和类型下拉均能打开。阶段创建用例确认弹窗进出场动画正常。

从 `frontend` 以 `VITE_LIFEOS_F3_MODE=core`、`LIFEOS_VISIBLE_CHROME=1` 运行 `npm run test:e2e:current -- modal-field-motion.spec.ts planning-feedback.spec.ts planning-review.spec.ts`，11 项通过、0 失败、0 跳过。其中新增几何专项 5 项。另通过 `npm run type-check`、`npm run build` 和 `git diff --check`。[修复后报告与逐帧附件](../../../frontend/test-results/run-v14-qiD73U/report.json)

固定验收 `15732` 保持运行，健康响应 200，已提供新正文样式。浏览器测试使用独立 SQLite v17 数据库，固定验收库没有测试写入。等待人工复验。
