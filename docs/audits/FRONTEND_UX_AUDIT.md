# LifeOS 前端产品体验与桌面响应式审查

2026-11-15，阶段一。范围为 Windows Chromium 的登录后六页，桌面 CSS 视口 1280×800、1440×900、1920×1080。

## 结论

**当前版本已具备个人桌面日常使用能力。Dashboard 值得保留并继续作为首页。三档桌面布局基本合格。** 实际登录、打卡、计划、任务、历史和偏好流程都能完成。首页的独有价值是跨模块扫读进度、查看计划时间和到期任务，以及直接完成到期任务。欢迎语和固定示例简报对选择下一步的帮助有限，过去日期仍写「今日」会损害数据可信度。

优先处理 Dashboard 的日期语义和全局任务保存文案，再改善 History 的浏览与阅读。Plans 的草稿日期归属和长列表次之。Habits、Tasks、Settings 可以保留主要交互。下一阶段先做能用截图与操作步骤验收的窄范围 UI 修正，再独立审查跨页日期、草稿状态、焦点恢复与列表边界的代码健壮性。

## 范围和验证方法

- 初始分支 feature/auth，HEAD e9c37648704b1e085af1486eb36bf8e4793c26fe，暂存区为空。核对了已有未暂存和未跟踪文件。根目录无 project_rules.md。已读模块索引、项目状态、路线图、交接、API 契约和 E2E 手册，检查当前 Vue 页面、组件、布局、Store、聚合逻辑、路由和 assets/styles。
- 使用现有 Playwright 运行器在 4179 和 8079 启动专用 Vite 与 FastAPI，固定工作日期为 2024-11-15。每次运行使用独立 SQLite v5，测试数据按用例重置。打开页面和点击操作都走真实浏览器及测试后端。仅 Settings 断网场景注入一次网络故障，后续 GET 核对和保存仍走测试后端。
- 最终三档场景 3 通过、0 失败、0 跳过，退出 0，运行编号 run-OH1JDH。对最终隔离文件只读核对得到 SQLite v5 与应用标记 0x4C4F4532。运行器生成的独立 HTML 报告另存于 frontend/playwright-report/run-OH1JDH，本文证据不依赖该目录。临时采集脚本在审查后移除。
- 首轮 2 通过、1 失败、0 跳过，退出 1。1440 的采集脚本误期待错误警报，实际断网后 GET 成功，界面走「服务器尚未确认这次保存」状态。第二轮脚本点击了任务筛选的隐藏原生 radio，记录 2 次超时后中止。最终通过可见筛选标签操作并验证筛选结果。这两处是采集错误。
- 审查截图使用隔离数据，独立保存。范围不含系统显示缩放、其他浏览器、手机、平板和高对比度系统模式。未执行产品构建或全量回归。

## 六页体验

| 页面 | 日常价值与实测 | 保留与调整 |
| --- | --- | --- |
| Dashboard | 默认首页显示工作日、三类完成数、习惯状态、按时间排列的计划及到期任务。43% 配合分子分母可以看出计划进度落后，任务快捷入口可少一次跳转。习惯和计划明细与业务页部分重复，跨模块概览仍有独立价值。 | 保留首页与到期任务操作。突出未完成、接下来和分区入口，降低固定示例简报的优先级。修正过去日期的「今日」。 |
| Habits | 「新增习惯」在进度卡上，打开后名称自动获得焦点。点击名称或复选区域一次打卡，再点撤销，空格同样可用。连续天数与状态相邻，七日图提供趋势。三个示例条目下列表清楚。 | 保留一次操作打卡、明确的文字状态和连续天数。编辑与删除图标所占空间少，可用统一提示提高可发现性。 |
| Plans | 右栏一直可录入，「新建计划」把焦点送到标题。时间为可选字段，同一时间可有多条，未定时间独立分组。完成状态用勾选与文字同时表示。1280 下增加 16 条后仍可操作，但需要更多垂直滚动。 | 保留时间轴和无时间分组。显示草稿归属日期，压缩总数、完成数与完成率的展示。 |
| Tasks | 实测创建、日期选择、完成、筛选、编辑、刷新仍在，以及取消和确认删除。全部／待完成／已完成易理解，到期日、优先级和状态同时可见。完成只需一次点击，删除有确认。 | 保留筛选、日期分组、状态文字和删除确认。截止日可比次要徽章更醒目，先修侧栏关于持久化的错误说明。 |
| History | 月历可按颜色和百分比定位，日期下方显示三项分类。实时详情和快照均可打开，快照有冻结标记、工作日期和保存时间。切换月历月份时，选中日和下方摘要仍留在原日。 | 保留实时与冻结入口及语义。明确浏览月份与选中日期，将日期、状态和操作在有限高度内放得更近。 |
| Settings | 账号和日历偏好分卡，退出按钮位置独立。周日起始先产生未保存状态，显式保存后有反馈。模拟断网后，页面核对服务器再允许重试，返回 History 可见周日首列。 | 保留显式保存、已确认值和退出确认。降低与账号设置无直接关系的顶部工作日期控件权重。 |

## 桌面分辨率实测

| 页面 | 1280×800 | 1440×900 | 1920×1080 |
| --- | --- | --- | --- |
| Dashboard | 双列，计划、任务和示例简报可扫读 | 双列，四块业务信息各有边界 | 内容维持宽度上限，额外宽度形成外边距 |
| Habits | 三张指标卡、双列内容，打开表单后可纵向滚动 | 指标、列表和洞察分区清楚 | 列表约 736px，洞察约 368px |
| Plans | 时间轴约 656px，右侧表单约 328px。长列表无横向溢出 | 时间轴与表单分工清楚 | 主辅栏约 736／368px |
| Tasks | 已安排与未安排双列，日期选择器和确认弹窗可用，长表单需滚动 | 新增和筛选在同一区，双列清楚 | 双列与标准桌面同宽，短清单下方留白较多 |
| History | 月历与摘要宽 960px，摘要约 y=704，分类统计要下滚 | 摘要约 y=704，首屏下缘仍切到摘要 | 摘要可完整显示，月历宽度仍为 960px |
| Settings | 账号和偏好双列，退出独占下一行 | 双列等宽，操作在首屏 | 内容维持紧凑，左右留白明显 |

展开侧栏保持 232px，约占三档宽度的 18.1%、16.1%、12.1%。主内容宽约 1000／1120／1120px，左起点约为 256／276／516px。1920px 时侧栏右缘到主体约 284px，主体右侧也约 284px，属于在导航外可用区域内居中。主体没有被拉满，代价是导航与主体距离拉大。共记录 66 个页面和交互状态，均未测得整页横向溢出或未捕获的页面脚本错误。已打开的任务删除、历史详情与快照、退出确认弹窗都在视口内。1280 的部分表单和 History 需要纵向滚动。[1280 日期选择器](assets/frontend-ux/1280-tasks-datepicker.png) · [1280 冻结详情](assets/frontend-ux/1280-history-snapshot.png)

[1280 六页截图](assets/frontend-ux/1280-overview.jpg) · [1440 六页截图](assets/frontend-ux/1440-overview.jpg) · [1920 六页截图](assets/frontend-ux/1920-overview.jpg)  
[1280 实测数据](assets/frontend-ux/1280-measurements.json) · [1440 实测数据](assets/frontend-ux/1440-measurements.json) · [1920 实测数据](assets/frontend-ux/1920-measurements.json)

AppLayout 统一 24px 页边距与 1120px 内容上限。Dashboard 在视口 ≤900px 切换单列，Habits 在 ≤1000px 调整指标并在 ≤900px 改内容网格，History 在 ≤768px 调整局部布局。Plans、Tasks、Settings 使用容器查询，阈值分别是 680／460px、760px、680px。三档都落在同一多列区间，浏览器验证了弹性列和宽度上限。侧栏的 ≥769px 收起规则三档均实测生效，计算宽度从 232px 变为 0px，1280 的主体随之由 1000px 增至 1120px。更窄的分支仅核对源码。[1280 收起侧栏](assets/frontend-ux/1280-dashboard-sidebar-collapsed.png)

Habits、Plans、Tasks 各自定义了同样的 2:1 主辅栏，折叠依据分别使用视口或容器，三档桌面未出现冲突。History 单设 960px 上限，桌面月历日格最小高 68px。232px 侧栏和日期输入的 148px 固定宽度在三档内没有造成溢出。保留共用外框，待相同布局有共同改动需求时再考虑复用。[布局](../../frontend/src/layouts/AppLayout.vue) · [设计变量](../../frontend/src/assets/styles/variables.css)

## 跨页一致性

- **字体与空间。** 顶部统一标题、说明和工作日期。正文 14px，卡片标题 16px，页面标题约 30px；Habits、Plans 的统计数字为 32px，总览百分比为 40px。层级基本明确。History 的日完成率降到 10px，灰、绿、琥珀色上的小数字需要提高可读性。欢迎卡重复显示日期，Settings 的日期选择对当前页价值有限。
- **表面与控件。** SectionCard、EditorFormCard、弹窗采用一致的浅色表面和相近圆角及阴影。Habits、Plans 用原生主按钮，Tasks、Settings 更多使用 Ant Design Vue，颜色接近但尺寸与反馈位置略有不同。优先统一同等重要操作的文字、尺寸和状态。保留绿色主色、琥珀色预警和红色危险操作的约定。
- **状态与信息。** EmptyState、DataLoadNotice、BaseBadge、BaseProgress 形成共用语言。表单错误靠近字段，Settings 将已确认状态、草稿与保存反馈相邻放置。Dashboard 的示例简报与 Habits／Plans 的鼓励卡采用和业务卡相近的视觉权重，空间有限时宜先显示列表和下一步操作。

## 实际使用流程

通过登录框进入 Dashboard，默认整体进度为 43%。到 Habits 打卡、撤销并再次打卡；到 Plans 创建 08:30 的计划并完成；到 Tasks 创建当天到期的任务并完成，验证筛选、编辑和刷新。History 的实时完成率升至 67%，可打开实时详情并保存、查看冻结快照。Settings 改为周日起始并保存，返回 History 后表头以周日开头，实时比例仍为 67%。删除测试任务后实时值降为 63%，冻结快照保留 67%。

固定侧栏让页面切换连续，工作日期也持续共享。操作上的断层主要是 Dashboard 的习惯和计划摘要缺少通往管理页的就近入口，History 跨月浏览时也没有主动提示下方仍是原选中日。浏览器记录了登录、打卡、计划、任务、快照和偏好的实际请求状态。初次加载时刷新会话的 401 对应全新浏览器尚未登录，随后登录返回 200。测量文件含请求方法、路径和状态码。

## 问题清单

**P0**　未观察到核心功能无法使用或严重数据风险。

| 分级与问题 | 页面与类型 | 复现及具体表现 | 组件或源码 | 影响与建议 | 证据 |
| --- | --- | --- | --- | --- | --- |
| UX-01 · P1 日期与「今日」冲突 | Dashboard · 浏览器复现 | 在总览点「前一天」。顶部显示 2024-11-14 及「非今天」，统计取所选日，标题仍写「今日」。 | [DashboardView](../../frontend/src/views/DashboardView.vue#L39)、[HabitSummary](../../frontend/src/components/dashboard/HabitSummary.vue#L12)、[PlanSummary](../../frontend/src/components/dashboard/PlanSummary.vue#L12) | 容易把旧日进度当成今日状态。同步调整统计、卡片、空态和无障碍名称为「当日」或明确日期。 | [过去日期总览](assets/frontend-ux/1440-dashboard-past-date.png) |
| UX-02 · P2 任务持久化文案过时 | 全局侧栏／Tasks · 浏览器复现 | 创建和编辑任务后刷新，记录仍在。侧栏写「任务暂存于当前会话」，同屏任务页写「任务保存在当前账号，重新登录后仍可查看」。 | [AppSidebar](../../frontend/src/components/layout/AppSidebar.vue#L49)、[Tasks Store](../../frontend/src/stores/tasks.ts) | 用户可能误认为退出后任务会丢失，因而不愿录入。按实际保存行为更新或删除侧栏文案。 | [刷新后仍保留](assets/frontend-ux/1440-tasks-persisted.png) |
| UX-03 · P2 浏览月份与选中日未联动提示 | History · 浏览器复现 | 在 11 月 15 日点「上个月」。月历变为 10 月，下方详情与快照操作仍对应 11 月 15 日。窄桌面两区难以同时完整看见。 | [月份游标](../../frontend/src/views/HistoryView.vue#L42)、[选中摘要](../../frontend/src/views/HistoryView.vue#L202) | 容易误判查看或保存的日期。增加「选中日在其他月份」和定位入口，保留选日与冻结规则。 | [切月首屏](assets/frontend-ux/1440-history-other-month.png) · [下方摘要](assets/frontend-ux/1440-history-other-month-summary.png) |
| UX-04 · P2 草稿归属日期只在全局顶部可见 | Plans · 浏览器与源码 | 在右栏输入标题，点击「前一天」。标题仍在，表单内没有日期。源码提交时读取当前全局工作日期。 | [PlansView](../../frontend/src/views/PlansView.vue#L89)、[PlanFormCard](../../frontend/src/components/plans/PlanFormCard.vue) | 切日后继续保存时可能录到另一日。在提交区明确显示目标日期，并提示切日对草稿的影响。 | [切日后草稿](assets/frontend-ux/1440-plans-draft-past-date.png) |
| UX-05 · P2 月历小字淡、摘要较低 | History · 浏览器和源码 | 在 1280 查看月历。日率字号 10px，摘要约 y=704。源码色值计算中，低、零、满进度数字对比分别约 3.07、2.43、3.30:1。 | [MonthCalendar](../../frontend/src/components/history/MonthCalendar.vue#L120)、[HistoryView](../../frontend/src/views/HistoryView.vue#L288)、[色值](../../frontend/src/assets/styles/variables.css) | 显示亮度低时扫读困难，下方分类需要下滚。提高数字尺寸和对比，适度压缩日格，保留今天与选中的独立标记。色值计算并非全面无障碍审计。 | [1280 月历](assets/frontend-ux/1280-history.png) |
| UX-06 · P3 固定示例内容占用首页空间 | Dashboard · 设计建议 | 登录后看首页，固定「每日简报」与到期任务一样占完整一块。进入习惯、计划管理需要用侧栏。 | [DailyBriefCard](../../frontend/src/components/dashboard/DailyBriefCard.vue)、[DashboardView](../../frontend/src/views/DashboardView.vue#L55) | 示例对重复使用的行动价值低。可让下一件事与业务入口占先，简报降低权重。 | [标准桌面首页](assets/frontend-ux/1440-dashboard.png) |
| UX-07 · P3 长计划列表的首屏利用率 | Plans · 浏览器观察与设计建议 | 1280 下，4 条基线、流程创建的 1 条和额外 16 条合计 21 条。重复时间和状态徽章，3 张指标卡占据顶部。页面约 2106px 高，仍能浏览。 | [指标和时间轴](../../frontend/src/views/PlansView.vue#L158) | 同时段计划多时需要反复滚动。可合并重复指标，改善待办定位。 | [高密度计划](assets/frontend-ux/1280-plans-dense.png) |
| UX-08 · P3 全局工作日期在部分页面过显眼 | Settings、Tasks · 设计建议 | 打开设置或任务页，顶部可切工作日。偏好与账号信息不依赖它，任务仍按自身截止日和筛选状态分组。 | [AppHeader](../../frontend/src/components/layout/AppHeader.vue#L52)、[TasksView](../../frontend/src/views/TasksView.vue#L23)、[SettingsView](../../frontend/src/views/SettingsView.vue#L103) | 容易被当成任务日期筛选。可澄清适用范围或降低这两页的视觉权重。 | [设置首屏](assets/frontend-ux/1440-settings.png) · [任务首屏](assets/frontend-ux/1440-tasks.png) |

## 后续顺序

1. 修正总览日期和任务保存说明。用同日、过去日与刷新验证文案和数据一致。
2. 优化 History 的跨月提示、数字可读性与窄桌面摘要位置，维持已冻结记录的语义。
3. 改善 Plans 草稿归属提示和长列表密度，再精简 Dashboard 的固定装饰内容。
4. 窄范围 UI 修正后审查跨页草稿、长标题、键盘焦点和容器查询。Habits 的打卡交互、Tasks 的确认、Settings 的显式保存可暂时保留。

收尾核对显示分支、HEAD、暂存区和原有工作区改动保持开工状态。Git 空白检查通过。真实开发库前后同为 118784 字节，最后修改时间一致，本轮浏览器和服务均使用测试库。功能与验收状态继续以 [项目状态](../context/PROJECT_STATUS.md) 为准。
