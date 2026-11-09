# LifeOS / Codex 开发交接

更新：2026-10-30（Asia/Shanghai）。范围：根目录开发规范建立、Iconfont 接入、导航和顶部日期 UI 优化及其后续微调。项目概览见 [PROJECT_STATUS.md](../../PROJECT_STATUS.md)，长期规则见 [AGENTS.md](../../AGENTS.md)。

**本次交接整理只新增/更新两份状态文档，未修改业务代码、未重跑 type-check/build/浏览器测试。下列验证均标注其所属阶段。**

## 1. 当前完成情况与边界

- Dashboard、Habits、Plans、History 已有实际页面；习惯和计划支持既有新增/编辑/删除与完成操作。Tasks、Settings 仍仅为 PlaceholderView。
- 前端仍用模拟数据和内存 Pinia stores，没有持久化或后端业务对接。历史详情是当前数据聚合，不是不可变快照。
- 本阶段完成 Iconfont 本地 Symbol 加载、BaseIcon 完善、六项导航图标、菜单/侧栏/日期方向图标、顶部 DatePicker、中文月份/星期及布局修复。
- 此前 Ant Design Vue 主题及公共组件迁移保留；未全量迁移原生 UI，未替换业务页面内部其他图标，未开发 TimePicker、Drawer、Tasks 或 Settings 功能。
- 当前停止开发，等待用户验收。建议不等于后续实施授权。

## 2. 技术配置与保留的决策

- Vue 3 + TypeScript + Vite + Vue Router + Pinia；入口 main.js。Ant Design Vue 4.2.6 精确锁定，具体声明及锁定版本见 package.json、package-lock.json 和根状态文档。
- Ant Design Vue 按组件导入，不全量全局注册。其必需的 @ant-design/icons-vue 是既有传递依赖；不作为产品图标方案。
- main.js 先导入 Ant reset，再导入 LifeOS 全局样式；挂载前注入本地 Symbol。
- App.vue：ConfigProvider（zhCN、theme）→ Ant App → AppLayout。theme/antd-theme.ts 在 setup 时通过 getComputedStyle 读取 CSS Variables，映射颜色、字体、圆角、边框、控件高度、层级、阴影；不是动态主题监听或 SSR 实现。
- BaseModal 包装 Ant Modal，以公开 wrapClassName 限定响应式样式。默认/footer 插槽和 v-model:open 保留；内容独立滚动，640px 以下为底部弹层。焦点、Tab 哨兵、滚动锁定由 Modal 生命周期处理。
- BaseProgress 仅呈现统计结果，数值钳制 0–100，提供 ARIA；BaseBadge 仅负责状态/优先级视觉。DailySummaryCard 复用摘要展示，未把业务统计迁入 UI 组件。
- 未创建无实际价值的 BaseButton/BaseInput/BaseCard；既有 SectionCard、EmptyState、MonthCalendar 等保留。

## 3. 本阶段文件与职责

以下路径相对 frontend/；“本阶段”包含本对话的图标接入和日期 UI 后续修正。

| 文件 | 本阶段变更与职责 |
|---|---|
| src/main.js | 增加挂载前 installIconSymbols 调用；保留此前 CSS 顺序和应用初始化 |
| src/assets/icons/index.ts | 新增并在下载包更新后恢复；元数据映射、SVG 提取/校验、同步注入和防重复 |
| src/assets/icons/README.md | 更新来源、真实 ID、加载方式、语义选择、授权待确认及资源更新流程 |
| src/components/common/BaseIcon.vue | 校验真实 ID，尺寸、命名/装饰 ARIA、currentColor、垂直对齐与指针穿透 |
| src/components/layout/AppSidebar.vue | 六项导航映射，直接渲染 20px SVG，移除旧汉字方框；路由行为保留 |
| src/components/layout/AppHeader.vue | 去除重复年月日；星期与非今天标记；visibility 显隐；通过 date-label 插槽居中于日期框上方 |
| src/components/common/DateSwitcher.vue | DatePicker、16px 方向图标、回到今天过渡、中文 locale、标签与窄屏弹层样式 |
| src/layouts/AppLayout.vue | 侧栏把手使用 BaseIcon；原展开/收起和窄屏遮罩逻辑保留 |
| 根目录 AGENTS.md | 本对话前一阶段新增的长期开发规则，不记录临时进度 |

最新中文化/居中微调仅修改 AppHeader.vue、DateSwitcher.vue。原始图标包从 16 个更新为 18 个是后续收到的资源状态，不应把全部资源差异归因于代理代码修改；本阶段未手工改写原始路径。

## 4. 日期组件关系与真实数据流

1. app store 的 currentDate（YYYY-MM-DD）是共享工作日期；isToday 基于它计算。前后日、回到今天仍调用既有 actions。
2. AppHeader 从路由读取标题/描述，通过 utils/date.ts 计算星期，向 DateSwitcher 的 date-label 插槽传入 time 和 BaseBadge。
3. DateSwitcher 的 Grid 将标签放在日期框所在列上方；标记绝对定位在星期右侧，不参与星期中心计算。
4. DatePicker 以 currentDate 为受控 value，format/valueFormat 均为 YYYY-MM-DD；库在边界转换 Dayjs 与字符串，change 回调只接受有效字符串后调用 setCurrentDate。pickerOpen 只是弹层 UI 状态，没有第二套业务日期。
5. allowClear=false、showToday=false、inputReadOnly=true；官方 open/click API 处理整框打开，suffixIcon 使用 BaseIcon。label/for 与官方 id 提供输入框名称，没有模拟点击内部图标。
6. Ant 中文语言配置之外，显式加载已有 dayjs/locale/zh-cn，解决英文回退；局部 locale 使用 monthFormat=M 和数字 shortMonths。中文星期为一至日，Dayjs 中文 locale 周一开始；没有修改全局统计/日期工具或 appStore.weekStartsOn。
7. “回到今天”保留 v-if + Vue Transition，180ms opacity/轻微水平位移；预留操作空间，360px 以下放到预留的下行；prefers-reduced-motion 取消过渡。
8. 顶部描述和非今天标记按用户要求改用 visibility:hidden；描述有一行最小高度。窄屏原有隐藏描述的 display:none 规则仍保留。标记后来绝对定位，避免隐藏占位导致星期偏心。
9. 弹层通过官方 popupClassName 限定局部样式；360px 以下收敛面板、表格与七列宽度，修复最后一列被裁切。
10. habits/plans/tasks stores 从 data/mock.ts 初始化；Habits/Plans 按 currentDate 读取 store；Dashboard/History 通过 useDailyRecord → utils/stats.ts 聚合。业务模型、store actions、路由与统计规则未因本阶段更改。

## 5. Iconfont 实际接入

资源目录保留 JS/JSON/CSS、TTF/WOFF/WOFF2、演示页及样式。项目线索为 Iconfont 项目 4194786 / first，**作者、许可、商用与再分发范围仍待确认**。演示样式作者不代表图标作者。

- 18 个真实 Symbol，均为 viewBox 0 0 1024 1024。完整列表及用途见 assets/icons/README.md。
- 语义映射：dashboard→icon-dashboard；habits→icon-check；plans→icon-calendar；tasks→icon-task；history/calendar→icon-calendarrili；settings→icon-setting；menu→icon-menu；previous→icon-left1；next→icon-right1。
- 新增 left1/right1 是同组实心箭头，不是线性 chevron；不手改路径或线宽。旧 icon-left/icon-right 是不对称的圆框图形，已不用于日期或把手；其中带蓝/绿硬编码颜色。新增箭头原 fill 为深色。
- icon-history 实际为工厂，icon-habitat 实际为演示板；没有按误导名称映射。习惯采用勾选、历史采用日历。
- Vite ?raw 读取原始脚本字符串，只提取静态 SVG，经 DOMParser 解析后注入；补 xmlns，避免 XML 解析生成无命名空间节点导致图标空白。
- 校验 JSON ID 集合、重复 ID、viewBox 和当前 DOM 冲突；固定容器 ID 保证重复调用不重复注入。原脚本不执行，规避其 script 标签查找及异步注入时序依赖。
- 给运行时路径加限定类，由 BaseIcon 样式统一继承颜色；不改原始下载文件。无 CDN、eval、字体 CSS 或字体运行依赖；演示页外部资源不属于应用依赖。
- BaseIcon 对未知 ID 不输出 SVG；非装饰图标需非空 title，否则按装饰处理。SymbolId 类型为 icon- 前缀模板类型，实际集合检查在运行时完成，不应误称为全部 ID 的编译期枚举。
- 导航 20px，普通操作 16px；无旧 nav-mark 外壳。下载资源时保留自建 index.ts/README，避免整目录覆盖丢失入口。

## 6. 验证证据与时间归属

### 最近开发阶段已实际执行

- 最终 npm run type-check：退出码 0。
- 最终 npm run build：退出码 0；Vite 5.4.21，13.20s，3270 modules，入口 JS 520.89kB，gzip 172.65kB。提示入口超过 500kB，未做拆包优化。
- 曾有一次构建因 Vite 临时配置写入 EPERM 失败；在授权环境重试成功。不能把该环境错误描述为类型/业务错误；没有为此修改系统配置。
- 浏览器：确认单个容器、18 个 Symbol 和导航引用；先前 16 个资源阶段也检查过单次注入与无缺失引用。
- 桌面侧栏收起、Enter 展开；窄屏菜单打开、导航后关闭；日期前后切换、回到今天及日历选日生效。
- 选中 2026-10-29 后，Dashboard 数据更新，导航 Habits/Plans/History 均保留同一工作日期；该检查不等于每个页面完整 CRUD/统计回归。
- visibility 微调时测得标记隐藏/显示宽度均为 51px；后续居中版将其绝对定位，中心位置再次实际验证一致。
- 中文化后月份显示 10，切下月显示 11；星期表头为一、二、三、四、五、六、日。320/375/768px 检查中星期中心差为 0。
- 最终 320px 弹层复查：表格宽 280px、最后一列右缘 292px，在视口内完整显示。曾发现并修复面板宽度收窄但表格仍固定列宽导致的裁切；不把中间失败结果写成最终通过。
- UI 专项阶段浏览器控制台未见 warn/error；不扩展为所有浏览器、所有阶段的零错误保证。
- git diff --check 曾通过（伴随既存 LF/CRLF 提示），不是自动化功能测试。

### 更早设计系统阶段的历史记录（未在最近阶段全量重测）

- type-check/build 曾通过；当时入口 312.58kB / gzip 109.34kB、3259 modules，不是当前构建体积。
- 曾验证主题主色、History 标签/进度 ARIA、Modal Tab/Esc/焦点恢复/滚动恢复和路由卸载清理。
- 曾验证习惯/计划空白标题错误、aria-invalid、取消操作，以及部分 320/375px 页面。
- 这些是旧交接保留的验证记录，不应写为本次文档整理或中文日期修改后的完整回归。

### 未执行或未覆盖

- 本次整理没有重跑命令、打开浏览器、安装依赖或运行后端测试。
- 未发现前端测试脚本或相关测试文件；没有新增单元/E2E 测试，也没有执行完整 CRUD、删除取消、遮罩专项、所有路由/断点/缩放回归。
- 未实际专项验证屏幕阅读器、减少动画偏好、真实移动设备、跨浏览器、生产部署或图标授权。
- 最近成功构建对应当时文件；本次又发现 WelcomeBanner 文案的其他未提交变化，因此不能声称所有当前工作区内容均经最终构建再次验证。

## 7. 工作区归属与保护清单

当前分支 feature/auth。Git diff 只能表达相对 HEAD 的累计差异，不能单凭它推断作者或本阶段改动。

### 最近阶段开始前已有的 16 个已跟踪修改（相对 frontend/）

```text
package.json
package-lock.json
src/App.vue
src/main.js
src/assets/styles/variables.css
src/assets/styles/base.css
src/components/common/DateSwitcher.vue
src/components/dashboard/TaskSummary.vue
src/components/habits/HabitFormCard.vue
src/components/history/DayDetailPanel.vue
src/components/layout/AppHeader.vue
src/components/plans/PlanFormCard.vue
src/views/DashboardView.vue
src/views/HabitsView.vue
src/views/HistoryView.vue
src/views/PlansView.vue
```

其中 main.js、DateSwitcher.vue、AppHeader.vue 在本阶段继续修改，必须保留此前修改。其余既有设计系统改动不是本阶段重新实现。

### 本阶段累积与其他变化

- AppSidebar.vue、AppLayout.vue 原本相对 HEAD 无改动，本阶段加入导航/把手图标，因此已跟踪修改由 16 个增加到 18 个。
- BaseIcon.vue、icons/README.md 原本已未跟踪，本阶段继续完善；icons/index.ts 本阶段新增、资源包更新后恢复。AGENTS.md 是本对话此前新增。
- 本次整理开始又发现 dashboard/WelcomeBanner.vue 文案相对 HEAD 改变；此前本对话检查中无此修改，本代理未修改该文件。归属不推定，按其他工作区内容保护。
- 整理开始时共 19 个已跟踪修改，git diff --stat 为 550 insertions / 549 deletions（不含未跟踪文件）。本次仅新增 PROJECT_STATUS.md 并更新原已未跟踪的 CODEX_HANDOFF.md。

### 整理开始时的 16 个未跟踪条目

- 根目录 AGENTS.md、codex_write_test.txt、test.html、test_write/、指定路径测试.md、downloads/。
- frontend/dev-verify.log、frontend/dev-verify-err.log、frontend/docs/、frontend/src/assets/icons/、frontend/src/theme/。
- frontend/src/components/common/ 下 BaseBadge.vue、BaseIcon.vue、BaseModal.vue、BaseProgress.vue、DailySummaryCard.vue。
- downloads/awesome-codex-pet/ 内既有两个宠物包及图片/JSON 不是 LifeOS 本阶段新增功能，不清理、不顺带提交。
- PROJECT_STATUS.md 新增后已核对为 17 个未跟踪条目；目录是聚合条目，不是文件数。Git 所有权检查仍用命令级 safe.directory 参数，只读查询，不改全局配置。

## 8. 已知问题与下一阶段依赖

1. 图标许可/作者证据未确认；需用户提供来源授权范围。当前部分图形仍有实心/线性差异，需用户验收，不自行换库。
2. 构建入口超过 500kB；建议在用户授权后分析 DatePicker 等依赖的实际包贡献，再决定是否按路由/组件拆分，不为消警告直接抬阈值。
3. 延续旧交接待办：MonthCalendar 满完成态浅色文字与 hover 白背景的对比风险；隐藏侧栏链接可能仍进入 Tab 顺序；长名称删除确认可能窄屏溢出。最近未修复，需专项复现。
4. 小字号灰字对比、原生按钮 disabled/hover、残余 CSS 与格式整理仍待专项检查；本阶段没有全站重构。
5. 本地化 DatePicker 当前固定使用 Dayjs 中文周一开头；History 仍读 appStore.weekStartsOn。当前默认同为周一，但未来若做周起始设置，须明确两者是否同步；Settings 页面尚未实现。
6. app store 的今天判断与既有本地日期工具保留，未新增跨午夜自动刷新机制或持久化。
7. 下一步先验收顶部/导航 UI，再按用户指令做上述回归与问题修复。后端业务、持久化、Tasks/Settings 开发需独立需求，不能以本交接待办自动启动。
