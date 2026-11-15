# LifeOS 历史交接与验证归档

这里保存 2026-11-11 上下文整理前的交接与状态记录，用于追溯当时的实施、验收、工作区保护清单和测试证据。历史段落中的「当前」「下一步」和旧启动指令只对原阶段有效。新对话按 [CODEX_HANDOFF.md](CODEX_HANDOFF.md) 启动；唯一当前摘要见 [PROJECT_STATUS.md](PROJECT_STATUS.md)。

Playwright 报告、截图和数据库校验记录属于当时的本地证据。忽略的报告和截图不会随 Git 同步，缺失时按文档记录的时间和适用范围判断，不能当成当前已重跑。

## LifeOS / Codex 开发交接

### 2026-11-11 阶段 C1.2 · 登录、注册和 JWT 会话

- **导航。** `/login`、`/register` 为游客页；已认证用户主动访问会回总览。未登录访问工作台时跳到登录，成功后返回白名单内的原路径（包括查询参数和片段），否则回总览。直接访问 `/register` 会打开同一认证弹窗的注册表单，成功后提示登录。
- **恢复与账号隔离。** 只有勾选「刷新后保持登录」才写原 JWT 到本地，且只在原有效期内恢复。启动时用 `/me` 验证，守卫共享恢复请求。无凭据直接按访客处理，无效凭据清除。Pinia 和页面的清理监听使用会话 ID；迟到的恢复、登录、业务响应或 401 不应改变新会话。退出只清本地，旧 JWT 在后端到期前仍可能有效。
- **表单。** 保留原欢迎页和 Ant Design Vue 主题，调整标题换行。表单支持原生自动填充、键盘提交、密码显隐、防重复提交，区分凭证和连接错误。移除应用主动请求保存密码的入口。
- **修改范围。** 前端为 `src/App.vue`、`router/{index,workspaceGuard}.ts`、`stores/auth.ts`、`views/{LoginView,SettingsView}.vue`、`components/layout/AuthDialog.vue`；会话监听切换涉及 `stores/{app,habits,plans,tasks,historySnapshots}.ts` 与 `views/{Habits,Plans,Tasks,History}View.vue`，不改业务 CRUD 或统计。测试为 `tests/workspace.test.mjs`、`tests/e2e/smoke/login.spec.ts`、`tests/e2e/functional/workspace.spec.ts`；更新本交接、项目状态、架构、API 契约和会话提案。
- **验证。** [完整 Chromium 回归](../../frontend/playwright-report/run-vDxwqp/index.html) 57/57。补强旧 `/me` 先返回的竞争场景后，[最终登录专项](../../frontend/playwright-report/run-gZ5INr/index.html) 9/9，`npm test` 11/11，类型检查与构建通过。浏览器测试通过同源 Vite 代理连接隔离 FastAPI／SQLite；真实开发库文件哈希一致。未重跑后端单测，未更新正式视觉基准。
- **下一阶段。** [Cookie、续期与 SQLite v3 提案](../C1_1_AUTH_SESSION_PROPOSAL.md)仅供批准。本轮没有后端源码、开发数据库、依赖或视觉基准变更。

### 2026-11-11 阶段 C1.1 · Tasks 日期和网络排查

- **日期。** 新增和编辑共用 Ant Design Vue DatePicker，沿用中文 ConfigProvider 和主题。表单及 API 日期保持 `YYYY-MM-DD`；清空后原有 Tasks Store 发送 `due: null`。日期弹层内的键盘操作与表单保存分离。
- **排查方法。** DevTools 打开 Network → Fetch/XHR，按 `/api/tasks` 过滤，填有效标题后点击「添加任务」。浏览器显示同源前端地址，Vite 才把请求转发给 FastAPI。仅打开「新增任务」表单或被表单校验拦截时，不应出现 POST。相关 Playwright 用例记录方法、URL 和状态码，并直接从隔离 FastAPI 读取写入的任务。
- **验证。** `npm test` 7/7，类型检查及构建通过；[完整 Chromium 回归](../../frontend/playwright-report/run-9coO8c/index.html) 49/49。桌面键盘和 375px 触屏均验证选日及清空；请求捕获为 GET 200、POST 201、PATCH 200、DELETE 204，各项写入没有重复。真实开发库仍为 v2，SHA-256 前后一致。
- **认证待批准。** [Cookie 认证、自动续期和 v3 迁移提案](../C1_1_AUTH_SESSION_PROPOSAL.md) 已提交评审。现有 Bearer、退出及会话恢复逻辑保持原样；未改后端或执行真实库迁移。

### 2026-11-11 阶段 C1 · Tasks 前后端联调

- **数据流。** `main.js` 在配置现有 Bearer 请求层后初始化唯一的 Tasks Store。登录或 `/api/auth/me` 恢复会话后加载任务；退出、令牌过期或换账号时同步清空，旧会话晚到的读写不会更新新会话。请求层校验任务响应和 HTTP 状态，映射 `null` 为 UI 可选字段。PATCH 省略表示保留，表单清空截止日和备注时发送 `null`。
- **页面行为。** Tasks 复用现有表单、确认弹窗、加载和错误提示，写操作只有服务器确认后才改列表。Dashboard 的快捷完成发送明确状态，Dashboard 和 History 都通过 `useDailyRecord` 读取同一 Store；无截止日任务仍在「未安排」，不计入任一天的统计。
- **验证。** `npm test` 7/7，`npm run type-check`、`npm run build` 通过；`npm run test:e2e` 通过 [49 条 Chromium 用例](../../frontend/playwright-report/run-sAZuui/index.html)，覆盖持久化、跨页统计、错误恢复、双账号和 375px。七张桌面截图是待审核候选，未更新基准。开发库 SHA-256 前后相同，未重跑后端单元测试。
- **边界。** 开发库已在独立获批的迁移阶段升级为 SQLite v2；本轮只写 Playwright 专用库，不改后端、开发库或视觉基准。旧浏览器内存任务未导入；History 手动快照和周起始偏好仍属会话数据。完整实测结果见[项目状态](PROJECT_STATUS.md)。

### 2026-11-11 · 后端 API 契约审计

- **新后端对话入口。** 先读[根规则](../../AGENTS.md)、[工程手册](../ENGINEERING.md)、[后端 API 契约](../BACKEND_API_CONTRACT.md)，再结合本交接、[项目状态](PROJECT_STATUS.md)和[路线图](DEVELOPMENT_ROADMAP.md)。以下各节保留为阶段记录。
- **源码核对。** Auth、Habits、Plans 合计 13 条已实现且有前端调用的业务接口。认证使用 Bearer JWT，只有自动登录把 token 写到本地；Habits 和 Plans 已落库。Tasks、History 手动快照和周起始日仍在会话内。History 实时月历继续复用三类数据，不应当作已存快照。
- **后端实施建议。** 先确认现有认证、错误响应和 Habits／Plans 回归门槛，再开发 Tasks CRUD。History 快照依赖真实 Tasks 和快照语义确认；用户偏好只依赖认证和迁移方案。建议路由与模型均未实现，需用户确认后动工。视觉 A1 仍单独验收。
- **工作区与验证。** 保留 `feature/auth` 上未提交和未跟踪的内容；勿以 HEAD 重置。此轮只读核对前后端、测试源码和 SQLite 表结构，新增／更新 Markdown；未运行应用、测试或构建。后端对话开始编码前先提交实施方案给用户并等待确认；只用隔离 SQLite，未经授权不修改前端业务或执行开发库迁移。

### 2026-11-11 阶段 C0 · Tasks 与 Settings

- **Tasks。** 已安排、未安排共用任务列表。筛选仅影响展示，待完成包含待开始和进行中。组内未完成优先，再按截止日和优先级排列。逾期按浏览器当地今天计算，与 History 当日详情共用判断。新增和编辑复用表单外壳，含必填校验、取消和焦点返回。删除通过统一 Modal 确认。
- **Settings。** 分为当前账户、日历偏好与会话管理。用户名和可用昵称来自现有认证会话。周起始日沿用 app Store 并即时作用于历史月历，刷新恢复周一。确认退出走既有登出流程并清理当前会话。
- **数据边界。** 任务仍使用原有 Pinia Store，Dashboard 和 History 通过 `useDailyRecord` 按截止日期聚合。无截止日不计入每日统计，改期后从原日移出并计入新日。任务、手动快照、周起始偏好仍随会话重置。账户持久化与后端工作留在后续阶段。
- **设计参考。** 未找到本地 Tasks、Settings 原稿或可定位的 Figma 页面节点。两页采用现有卡片、浅色主题、绿色强调色和 Iconfont，保留设计原稿对照待办。
- **验证。** `npm run type-check`、`npm run build` 通过，`npm test` 6 项通过。Windows Chromium 使用独立 SQLite，[C0 定向报告](../../frontend/playwright-report/run-IUZupT/index.html) 22 项通过，覆盖四视口及 375px 表单和弹窗交互。[Settings 最终样式复验](../../frontend/playwright-report/run-BzQQ9A/index.html) 7 项通过。开发库 SHA-256 前后一致。
- **待验收。** 两张 1440×900 桌面候选为 [Tasks](../../frontend/test-results/run-IUZupT/visual-pages-tasks-desktop-chromium/candidate/tasks-desktop.png) 与 [Settings](../../frontend/test-results/run-BzQQ9A/visual-pages-settings-desktop-chromium/candidate/settings-desktop.png)。人工批准后再建立基准。

### 2026-11-10 审计与接手入口

此节保留 2026-11-10 的交接。当前状态以本文最新一节和 [项目状态](PROJECT_STATUS.md) 为准。

- **共享布局与 Dashboard。** 统一顶部导航、侧栏和内容宽度。Dashboard 的习惯、计划和任务摘要仍由 `useDailyRecord` 聚合，新增「每日简报」明确标注为静态示例。此前在 1440/1024/375px 用隔离库检查布局、日期和侧栏交互；最新 Playwright 再验证四种视口和统计联动。
- **Habits。** 接入并保持真实 CRUD/打卡。三张统计卡、分状态列表及七日柱图已在源码。柱图和近七日平均共用每日数据，分母为当前习惯清单。历史浏览器检查验证了部分/全完成、0% 与无数据，最新 E2E 验证 CRUD、打卡和 Tooltip。
- **Plans。** 完成三张统计卡、纵向时间轴、无时间计划分组和单一新增/编辑表单。同一时刻多条计划按记录逐项显示。此前隔离库检查了边界和刷新持久化，Plans API 专项 5 项通过；最新 E2E 覆盖同时间、时间清除、日期归属及跨页联动。
- **尚有边界。** Tasks 已有会话 CRUD 和三态。History 有实时聚合与会话快照，Settings 有会话周起始偏好及退出。这三者的持久化尚未开发。不要按 2026-10-30 归档里的占位页或 Mock 说明理解当前版本。
- **Playwright 工程阶段。** 安装 Playwright Test 1.65.0 与 Chromium，使用单 worker、独立 SQLite、固定日期/数据和真实登录。2026-11-10 20:21:25 开始的 [最终报告](../../frontend/playwright-report/run-4CRU4K/index.html) 实际为 43 通过、0 失败、0 跳过，含 28 响应式和 7 视觉候选。保留 [首轮报告](../../frontend/playwright-report/run-SiNOYI/index.html) 的两个测试定位失败及相关产物。运行方法见 [E2E 手册](../../frontend/docs/E2E_TESTING.md)。报告和候选是忽略的本地产物，不随 Git 传递。
- **本次审计。** 只读复核了 HTML 报告、测试源码、Git、实际依赖、API 调用及 SQLite 表结构。开发库 SHA-256 与 Playwright 测试前后记录一致，`quick_check` 为 `ok`。本轮没有重跑测试、构建或 Figma 查询。
- **工作区保护。** `feature/auth` 的 HEAD 为 `e52f057`，暂存区为空，已有大量修改与未跟踪文件。最新功能和测试不能仅从 HEAD 或远端分支重建。保留开发日志、既有报告及所有用户修改。
- **优先下一步。** 路线图 A1，逐页审核七张 Windows Chromium 桌面候选。批准后才写入基准。此前 Figma Starter 额度限制导致原稿细节未能比对；有可读节点或同视口设计导出时再验收设计差异。Iconfont 的作者和许可也仍待确认。

#### 可复制的新对话启动指令

```text
请接管当前工作区的 LifeOS 项目。先做只读接手检查，完成后向我报告并等待我确认具体开发任务。

1. 用当前工作目录和 git rev-parse --show-toplevel 确认根目录。先读根目录 AGENTS.md 和任务路径下更近的规则。
2. 当时依次阅读项目状态、工程手册、架构、最近交接、路线图与 E2E 手册。状态、交接和路线图现集中在 `docs/context/`，现行加载规则见 [README.md](README.md)。以源码和实际测试证据核对文档。
3. 检查 git status --short --branch、暂存与未暂存差异及未跟踪文件。上一轮在 feature/auth，有大量未提交内容。沿用当前工作区，保留既有改动。
4. 核对 Vue 3、TypeScript、Pinia、Ant Design Vue 与 FastAPI、SQLAlchemy、SQLite 的实际连接。沿页面、组件、Store、请求层和后端路由确认能力。Auth、Habits、Plans 已接真实 API。Tasks、History 手动快照与周起始偏好目前只在会话内存中，History 实时视图聚合真实习惯和计划以及会话任务。
5. 复核 Playwright 配置和最新本地报告 frontend/playwright-report/run-4CRU4K/index.html（若存在）。上一轮 Windows Chromium 43 通过、0 失败、0 跳过，含 7 张待审核候选。报告缺失时明确说明。复核报告与重新执行是两件事，Firefox、WebKit 和真机均未验收。测试只使用独立 SQLite。
6. 优先接续路线图 A1，人工审核七张视觉候选。候选与 Figma 原稿对照分别处理。Figma 此前受读取额度限制，原稿差异需实际设计证据。只有我明确批准的图片才能加入正式回归基准。Dashboard、Habits、Plans 的已完成功能按需复核即可。
7. 用简体中文报告当前 Git 状态、已确认实现、验证来源、未验证项、阻塞和拟实施范围。在我确认具体任务前保持只读，不安装依赖，不写数据库，不改业务代码，不更新视觉基准，不做 Git 状态变更。
```

### 2026-11-09 历史交接

开始新对话时先读 [AGENTS.md](../../AGENTS.md) 和 [PROJECT_STATUS.md](PROJECT_STATUS.md)，再检查当前分支、工作区和任务涉及的源码。下面是本轮开发结果。文末 2026-10-30 内容为历史归档。

#### 登录、注册和路由

- `/login` 由 `src/views/LoginView.vue` 独立渲染。欢迎页用 CSS 日历和打卡图案介绍项目，点击登录打开 `AuthDialog`，注册在同一弹窗中切换。欢迎页不挂载侧栏和顶部导航。
- `src/router/index.ts` 用 `workspaceGuard.ts` 保护业务路由。启动时等待已有令牌通过 `/api/auth/me` 验证再放行。访客访问业务地址跳转 `/login`，登录成功进入 `/dashboard`，已验证会话刷新时保留原业务地址。`App.vue` 监听登录状态并协调登录或退出跳转。
- 注册要求账号、昵称、密码和确认密码。账号唯一，昵称可重复，去除首尾空白后为 1–30 字符。登录仍使用账号和密码。登录响应中的 `user` 和 `/api/auth/me` 都提供昵称，侧栏与总览用它作为显示名。后端 `User.nickname_identifier` 复用主键生成 `昵称#序号`，组合标识只用于内部，页面不展示序号。
- 后端 `init_db` 在启动时为旧 SQLite `users` 表添加可空 `nickname` 字段，旧账号回退显示账号名。开发和测试使用了隔离数据库，项目现有数据库未在联调中改写。
- 勾选自动登录才把 JWT 写入 `lifeos.auth.session`，后端默认有效期 30 分钟，无续期接口。退出入口只在设置页，清除当前应用会话和自动登录令牌。浏览器密码管理器保存的密码由用户在浏览器中管理。

#### 请求与数据流

- `src/config/api.ts` 是路径、超时和 Vite 代理配置的唯一来源。`src/utils/apiClient.ts` 统一实现请求和凭证处理，`authApi.ts`、`habitsApi.ts` 只做重导出。只有登录和注册公开，其他业务请求无有效令牌时在 `fetch` 前拦截。登录错误 401 留在弹窗，已登录请求的 401 清理对应会话。迟到的 401 不应清理后来建立的会话。
- 习惯通过 `/api/habits` 管理定义，按日期区间读取打卡，打卡和取消使用 `PUT` 的 `completed: true/false`。工作日期由 app store 统一提供，按月加载，并向前补读连续打卡统计需要的日期。
- 计划通过 `/api/plans` 读取单日或起止范围，前端按月缓存并按工作日期展示。新增绑定所选工作日期，编辑和完成切换使用 `PATCH`，清除时间明确发送 `time: null`，删除使用 204 空响应。
- `habits.ts`、`plans.ts` 共用 `sessionWriteLock.ts`。每个 store 一次只发起一个写入。切换页面不解除锁，切换会话时清空缓存并丢弃旧响应。读取同月去重，保存成功才更新展示，失败保留表单以便重试。前端没有额外的定时防抖或节流。
- 总览和历史共用 `useDailyRecord.ts` 的记录、就绪状态和重试入口，再调用 `utils/stats.ts` 统计。请求失败与真实空数据分开呈现。历史月历仅在所需数据就绪后显示完成率，历史详情是当前数据聚合。
- 任务使用 `tasks.ts` 的会话内存 store，无后端接口和持久化。任务页支持新增、编辑、标记或取消完成、删除，含可选截止日期与备注。刷新、退出或切换账号会重置。设置页目前只实现退出。

#### UI 和模块约定

- `EditorFormCard` 统一习惯、计划和任务的表单外壳，字段和校验由各自业务组件持有。`DataLoadNotice` 复用加载和重试状态，`useWriteFeedback` 管理页面反馈。`data/taskLabels.ts` 共用任务优先级与状态文案。侧栏导航的路径、标题和图标来自业务路由定义。
- 侧栏顶部显示昵称。浅绿背景、2px 分界线、右上与右下 16px 圆角和轻阴影。桌面收起时去掉边线和阴影，窄屏仍使用遮罩抽屉。保留现有 Ant Design Vue 主题和 Iconfont `BaseIcon`。
- 总览欢迎语取浏览器本地小时，每分钟检查一次。08:00–14:00 早上好，14:00–19:00 下午好，19:00–24:00 晚上好，00:00–08:00 夜深了。欢迎语与工作日期分开，界面不增加时钟。

#### 验证记录

- 最近开发轮在 `frontend/` 执行 `npm test`（5 项）、`npm run type-check`、`npm run build`，均通过。自动化测试由 Node 测试运行器执行，覆盖计划请求和清空时间、账号隔离与旧响应、习惯写入锁、每日聚合重试、路由守卫。未新增测试依赖。
- 在 `backend/` 用项目虚拟环境执行 `./.venv/Scripts/python.exe -m unittest discover -s tests`，33 项通过。包含重复昵称、重复账号和旧 SQLite 用户表升级。
- Chromium + FastAPI 隔离数据库已验证注册登录和昵称恢复、访客路由守卫、计划保存后刷新、编辑清空时间、失败重试、计划完成和删除、历史聚合、跨路由打卡锁、任务增删改和账号隔离。欢迎页检查过 1440/768/320px，侧栏检查过桌面键盘收展和 320px 窄屏。
- 本次保存交接只核对了相关源码与文档差异，未重跑上述命令。真实多设备并发、跨浏览器、真实移动设备和生产部署尚未验证。

#### 已知边界和工作区

- 已复现的跨路由习惯写入竞态已修复。先前审查发现的新增响应丢失后重试可能重复入库、其他客户端的更新可能被已加载缓存遮住，尚未做幂等或跨客户端刷新。
- 请求层仍有边界待处理。习惯和计划响应没有完整的运行时结构校验，读取正文时超时可能被提示为响应无效。旧标签页退出可能清除另一个标签页后来写入的自动登录令牌，尚未实现多标签页会话协调。
- 今天标记的跨午夜响应，以及极端日期或历史时区跳日的边界，尚未做专项修复。Iconfont 来源与授权也仍待确认。
- 当前在 `feature/auth`，交接前工作区已有前后端改动和未跟踪前端文件。保留现有工作，不要根据归档中的旧清单清理文件。本次不提交。下一阶段以用户指令为准。


### 2026-10-30 阶段记录

更新：2026-10-30（Asia/Shanghai）。范围：根目录开发规范建立、Iconfont 接入、导航和顶部日期 UI 优化及其后续微调。项目概览见 [PROJECT_STATUS.md](PROJECT_STATUS.md)，长期规则见 [AGENTS.md](../../AGENTS.md)。

**本次交接整理只新增/更新两份状态文档，未修改业务代码、未重跑 type-check/build/浏览器测试。下列验证均标注其所属阶段。**

#### 1. 当前完成情况与边界

- Dashboard、Habits、Plans、History 已有实际页面；习惯和计划支持既有新增/编辑/删除与完成操作。Tasks、Settings 仍仅为 PlaceholderView。
- 前端仍用模拟数据和内存 Pinia stores，没有持久化或后端业务对接。历史详情是当前数据聚合，不是不可变快照。
- 本阶段完成 Iconfont 本地 Symbol 加载、BaseIcon 完善、六项导航图标、菜单/侧栏/日期方向图标、顶部 DatePicker、中文月份/星期及布局修复。
- 此前 Ant Design Vue 主题及公共组件迁移保留；未全量迁移原生 UI，未替换业务页面内部其他图标，未开发 TimePicker、Drawer、Tasks 或 Settings 功能。
- 当前停止开发，等待用户验收。建议不等于后续实施授权。

#### 2. 技术配置与保留的决策

- Vue 3 + TypeScript + Vite + Vue Router + Pinia；入口 main.js。Ant Design Vue 4.2.6 精确锁定，具体声明及锁定版本见 package.json、package-lock.json 和根状态文档。
- Ant Design Vue 按组件导入，不全量全局注册。其必需的 @ant-design/icons-vue 是既有传递依赖；不作为产品图标方案。
- main.js 先导入 Ant reset，再导入 LifeOS 全局样式；挂载前注入本地 Symbol。
- App.vue：ConfigProvider（zhCN、theme）→ Ant App → AppLayout。theme/antd-theme.ts 在 setup 时通过 getComputedStyle 读取 CSS Variables，映射颜色、字体、圆角、边框、控件高度、层级、阴影；不是动态主题监听或 SSR 实现。
- BaseModal 包装 Ant Modal，以公开 wrapClassName 限定响应式样式。默认/footer 插槽和 v-model:open 保留；内容独立滚动，640px 以下为底部弹层。焦点、Tab 哨兵、滚动锁定由 Modal 生命周期处理。
- BaseProgress 仅呈现统计结果，数值钳制 0–100，提供 ARIA；BaseBadge 仅负责状态/优先级视觉。DailySummaryCard 复用摘要展示，未把业务统计迁入 UI 组件。
- 未创建无实际价值的 BaseButton/BaseInput/BaseCard；既有 SectionCard、EmptyState、MonthCalendar 等保留。

#### 3. 本阶段文件与职责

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

#### 4. 日期组件关系与真实数据流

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

#### 5. Iconfont 实际接入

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

#### 6. 验证证据与时间归属

##### 最近开发阶段已实际执行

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

##### 更早设计系统阶段的历史记录（未在最近阶段全量重测）

- type-check/build 曾通过；当时入口 312.58kB / gzip 109.34kB、3259 modules，不是当前构建体积。
- 曾验证主题主色、History 标签/进度 ARIA、Modal Tab/Esc/焦点恢复/滚动恢复和路由卸载清理。
- 曾验证习惯/计划空白标题错误、aria-invalid、取消操作，以及部分 320/375px 页面。
- 这些是旧交接保留的验证记录，不应写为本次文档整理或中文日期修改后的完整回归。

##### 未执行或未覆盖

- 本次整理没有重跑命令、打开浏览器、安装依赖或运行后端测试。
- 未发现前端测试脚本或相关测试文件；没有新增单元/E2E 测试，也没有执行完整 CRUD、删除取消、遮罩专项、所有路由/断点/缩放回归。
- 未实际专项验证屏幕阅读器、减少动画偏好、真实移动设备、跨浏览器、生产部署或图标授权。
- 最近成功构建对应当时文件；本次又发现 WelcomeBanner 文案的其他未提交变化，因此不能声称所有当前工作区内容均经最终构建再次验证。

#### 7. 工作区归属与保护清单

当前分支 feature/auth。Git diff 只能表达相对 HEAD 的累计差异，不能单凭它推断作者或本阶段改动。

##### 最近阶段开始前已有的 16 个已跟踪修改（相对 frontend/）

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

##### 本阶段累积与其他变化

- AppSidebar.vue、AppLayout.vue 原本相对 HEAD 无改动，本阶段加入导航/把手图标，因此已跟踪修改由 16 个增加到 18 个。
- BaseIcon.vue、icons/README.md 原本已未跟踪，本阶段继续完善；icons/index.ts 本阶段新增、资源包更新后恢复。AGENTS.md 是本对话此前新增。
- 本次整理开始又发现 dashboard/WelcomeBanner.vue 文案相对 HEAD 改变；此前本对话检查中无此修改，本代理未修改该文件。归属不推定，按其他工作区内容保护。
- 整理开始时共 19 个已跟踪修改，git diff --stat 为 550 insertions / 549 deletions（不含未跟踪文件）。本次仅新增 PROJECT_STATUS.md 并更新原已未跟踪的 CODEX_HANDOFF.md。

##### 整理开始时的 16 个未跟踪条目

- 根目录 AGENTS.md、codex_write_test.txt、test.html、test_write/、指定路径测试.md、downloads/。
- frontend/dev-verify.log、frontend/dev-verify-err.log、frontend/docs/、frontend/src/assets/icons/、frontend/src/theme/。
- frontend/src/components/common/ 下 BaseBadge.vue、BaseIcon.vue、BaseModal.vue、BaseProgress.vue、DailySummaryCard.vue。
- downloads/awesome-codex-pet/ 内既有两个宠物包及图片/JSON 不是 LifeOS 本阶段新增功能，不清理、不顺带提交。
- PROJECT_STATUS.md 新增后已核对为 17 个未跟踪条目；目录是聚合条目，不是文件数。Git 所有权检查仍用命令级 safe.directory 参数，只读查询，不改全局配置。

#### 8. 已知问题与下一阶段依赖

1. 图标许可/作者证据未确认；需用户提供来源授权范围。当前部分图形仍有实心/线性差异，需用户验收，不自行换库。
2. 构建入口超过 500kB；建议在用户授权后分析 DatePicker 等依赖的实际包贡献，再决定是否按路由/组件拆分，不为消警告直接抬阈值。
3. 延续旧交接待办：MonthCalendar 满完成态浅色文字与 hover 白背景的对比风险；隐藏侧栏链接可能仍进入 Tab 顺序；长名称删除确认可能窄屏溢出。最近未修复，需专项复现。
4. 小字号灰字对比、原生按钮 disabled/hover、残余 CSS 与格式整理仍待专项检查；本阶段没有全站重构。
5. 本地化 DatePicker 当前固定使用 Dayjs 中文周一开头；History 仍读 appStore.weekStartsOn。当前默认同为周一，但未来若做周起始设置，须明确两者是否同步；Settings 页面尚未实现。
6. app store 的今天判断与既有本地日期工具保留，未新增跨午夜自动刷新机制或持久化。
7. 下一步先验收顶部/导航 UI，再按用户指令做上述回归与问题修复。后端业务、持久化、Tasks/Settings 开发需独立需求，不能以本交接待办自动启动。

## LifeOS 项目状态

更新日期为 **2026-11-11（Asia/Shanghai）**。工程规则见 [AGENTS.md](../../AGENTS.md)，设计与数据流见 [架构文档](../ARCHITECTURE.md)，历史阶段和开场指令见 [交接记录](CODEX_HANDOFF.md)，后续优先级见 [开发路线图](DEVELOPMENT_ROADMAP.md)。

### 后端联调交接

[后端 API 契约](../BACKEND_API_CONTRACT.md)已记录 17 条实现的业务接口及 4 条建议接口。Auth、Habits、Plans、Tasks 均已接前端。开发 SQLite 已在此前单独获批的阶段升级至版本 2；C1 至 C1.2 的联调回归只用隔离库。History 手动快照与周起始日偏好仍是会话数据。

第一轮完成只读审计，随后第一批完成 Auth、错误响应及 Habits／Plans 的兼容回归。Tasks 后端交付版本 1 的旧库基线和版本 2 的任务表；新版应用启动只检查数据库。C1 任务联调已获人工验收。C1.1 将任务截止日统一到 Ant Design Vue DatePicker，并验证浏览器经 Vite 转发的真实 Tasks 请求。C1.2 完善登录和注册、路由保护及 JWT 恢复；[Cookie 认证与会话期限提案](../C1_1_AUTH_SESSION_PROPOSAL.md)等待批准。快照依赖冻结语义确认，偏好可独立推进。视觉候选继续按 A1 单独审批。

### 当前能力与验证边界

| 状态 | 模块 | 源码事实与验证范围 |
| --- | --- | --- |
| 已实现并验证核心流程 | 登录、注册、会话恢复与退出 | `/login`、`/register` 共用表单，已认证用户访问游客页回总览；访客登录后返回白名单内的原目标。并行守卫共用 `/api/auth/me`，无凭证不请求，过期或无效 JWT 清理。Settings 可退出，清除客户端凭据和旧账号缓存；服务器不会撤销旧 JWT。 |
| 已实现并验证核心流程 | Dashboard 与分类统计 | 总览、习惯/计划/任务摘要走 `useDailyRecord` 和共享统计。任务快捷完成调用真实 PATCH；E2E 验证三类数据更新后 Dashboard 与 History 的实时统计一致。「每日简报」为明示示例的静态内容。 |
| 已实现并验证核心流程 | Habits | 真实 API CRUD、打卡/取消、连续天数、三张统计卡与七日柱图。E2E 验证 CRUD、打卡、提示的鼠标与键盘交互；七日范围包含所选日，使用当前习惯清单作每日分母，日率取整后再求平均。 |
| 已实现并验证核心流程 | Plans | 真实 API CRUD 与完成切换、三张统计卡、纵向时间轴、同时间条目、无时间分组和共享录入表单。E2E 验证清除时间、刷新保留、日期归属和跨页联动。 |
| 已实现并验证核心流程 | Tasks | 真实 API 列表、创建、部分更新和删除。登录或会话恢复后加载，写入以服务端响应为准；失败保留现有数据，换号清空旧缓存并丢弃迟到的旧响应。E2E 验证刷新持久化、三态、无截止日期、双账号与 375px 交互。 |
| 已实现并验证实时流程 | History | 月历、选日、实时分类与当日详情聚合真实习惯、计划和任务。任务改期按新截止日归属，未安排不计入每日统计。手动快照每日期保存一份会话副本，单元测试覆盖副本不随之后的记录修改而变化，E2E 尚未验收快照 UI 与刷新/换号边界。 |
| 已实现会话内设置 | Settings | 展示当前认证会话的用户名、可用昵称和登录状态。支持确认退出及切换 History 月历的周起始日，偏好刷新或换号后恢复周一。账户资料编辑、密码管理及数据导出待后续规划。 |
| 已实现并验证代表性场景 | 日期、Modal 和响应式 | 全局工作日期由 `app.ts` 持有，顶部 `DateSwitcher` 与 History 选日共享，月历浏览月份是局部游标。七页 × 四视口通过渲染与横向溢出检查；验证部分 Tab、焦点样式、Enter、Space、Esc、关闭后焦点返回及 Tooltip。跨午夜、时区边界、完整焦点循环和真机仍待专项验证。 |
| 已实现，需继续验收 | 设计系统 | Ant Design Vue 按需使用，`ConfigProvider` 从 CSS Variables 建立浅色主题。复用 `BaseModal`、`BaseBadge`、`BaseProgress`、`EditorFormCard` 等。Iconfont 通过 `BaseIcon` 与入口单次注入 SVG Symbol。组件一致性、图标许可及原稿对照未全面验收。 |
| 尚未开始 | 历史快照、偏好 API | 快照和偏好没有后端数据表或 API。前端 `src/data/mock.ts` 仍在仓库，未找到运行页面或 Store 导入；会话数据与测试 fixture 不能当作生产 Mock API。 |

后端通过 SQLAlchemy 对 `users`、`habits`、`habit_checkins`、`plans`、`tasks` 建模。习惯、计划和任务按当前用户隔离；开发库为 SQLite v2，C1 未执行迁移。打卡按习惯与日期联合主键去重，删除习惯会级联删除打卡。JWT 使用 HS256，默认 30 分钟，后端校验签名和主体；注册使用哈希密码和唯一账号。请求由 Pydantic 校验，验证失败统一返回 `422` 和可公开的字符串 `detail`。当前后端有 8 个测试文件、57 个测试方法；执行证据见下节。

### 验证证据

| 来源 | 已复核或已记录的结果 |
| --- | --- |
| [C1.2 Chromium 完整报告](../../frontend/playwright-report/run-vDxwqp/index.html) | `npm run test:e2e` 57/57；覆盖访客和已认证导航、安全返回、注册、有效与无效 JWT、退出、换号隔离、键盘操作及 1440/768/375px 表单。 |
| [C1.2 最终登录专项](../../frontend/playwright-report/run-gZ5INr/index.html) | 补强旧 `/me` 先返回的竞争场景后，登录专项 9/9；`npm test` 11/11，`npm run type-check`、`npm run build` 均通过。开发库仍为 v2，SHA-256 一致。 |
| [C1.1 Chromium 完整报告](../../frontend/playwright-report/run-9coO8c/index.html) | `npm run test:e2e` 49/49 通过。验证同源浏览器请求经 Vite 到 FastAPI、日期弹层桌面键盘与 375px 触屏、`due: null` 和跨页统计；`npm test` 7/7，类型检查和构建通过。开发库仍为 v2，SHA-256 一致。 |
| [C1 Chromium 完整报告](../../frontend/playwright-report/run-sAZuui/index.html) | `npm run test:e2e`：49 通过、0 失败、0 跳过，含 7 张待审核视觉候选。验证真实任务 CRUD 和刷新恢复、任务改期与清除截止日、Dashboard 与 History 联动、请求异常、双账号隔离、旧账号迟到响应、375px 交互。独立 SQLite 仅供测试，真实开发库文件的 SHA-256 前后一致。 |
| C1 前端命令 | `npm test` 7/7 通过（含 PATCH 省略与清空、旧会话写响应），`npm run type-check` 和 `npm run build` 均退出 0。未重跑后端单元测试。 |
| Tasks 后端与迁移（2026-11-11） | 隔离测试：迁移 9 项、Tasks API 8 项，专项 17/17；完整套件 57/57，含原有 40 项。已验证旧四表数据完整、事务回滚、双账号、重新登录和重启读取。未升级开发库或运行前端检查。 |
| 后端第一批 API 回归（2026-11-11） | 隔离 SQLite 原套件 37/37 通过；新增 3 个用例后，连续两次默认顺序、一次逆序各 40/40 通过，无跳过。审计钩子仅允许临时文件与内存库，开发库 SHA-256 前后相同；未执行开发库迁移或前端测试。覆盖范围及下一阶段迁移风险见[后端 API 契约](../BACKEND_API_CONTRACT.md)。 |
| [C0 Chromium 定向报告](../../frontend/playwright-report/run-IUZupT/index.html) | 22 通过、0 失败、0 跳过。覆盖任务筛选、CRUD、改期后的 Dashboard 与 History 联动，Settings 账户、月历和登出，以及四视口检查、375px 表单和弹窗焦点、登录冒烟与两张视觉候选。 |
| [C0 Settings 最终样式报告](../../frontend/playwright-report/run-BzQQ9A/index.html) | 调整周起始日标签字号后，Settings 相关 7 项通过、0 失败、0 跳过，含最终 Settings 候选。 |
| C0 前端命令 | `npm test` 6 项通过，`npm run type-check` 和 `npm run build` 通过。 |
| [上一阶段完整 HTML 报告](../../frontend/playwright-report/run-4CRU4K/index.html) | 2026-11-10 20:21:25 开始，耗时 127.16 秒，43 通过、0 失败、0 flaky、0 跳过。组成是 28 响应式、7 功能、1 登录、7 视觉候选。四视口为 1440×900、1024×768、768×1024、375×812。 |
| [首轮 HTML 报告](../../frontend/playwright-report/run-SiNOYI/index.html) | 2026-11-10 20:17:37 开始，耗时 176.57 秒，41 通过、2 失败、0 跳过。失败为 Tooltip 过渡时通用定位匹配两个提示，以及登录按钮名称含空格。两项定位已修正，保留各两份失败截图、视频和 Trace。 |
| 历史命令记录 | Playwright 安装轮的 `npm test` 6 项、`npm run type-check`、`npm run build` 通过。Plans 阶段的 5 项 Plans API 测试通过；更早的演示数据轮记录后端 37 项通过，再早的交接记录 33 项。以上为各阶段当时的执行结果。 |
| 上一阶段只读核对 | 实际安装 Playwright Test 1.65.0 和 Chromium 158.0.8127.18。核对候选 PNG、忽略规则、跟踪状态、数据库哈希与 SQLite `PRAGMA quick_check`（`ok`）。 |

报告时间为 Asia/Shanghai。报告与测试产物是本地忽略文件。上一阶段完整报告的七张桌面全页 PNG 宽均为 1440px，History 全页高 1007px，其余为 900px。候选图需人工验收后才能写入正式基准。浏览器执行范围为 Windows Chromium 的模拟视口，Firefox、WebKit 和真实移动设备未测试。

C0 的 1440×900 新候选为 [Tasks](../../frontend/test-results/run-IUZupT/visual-pages-tasks-desktop-chromium/candidate/tasks-desktop.png) 与 [Settings](../../frontend/test-results/run-BzQQ9A/visual-pages-settings-desktop-chromium/candidate/settings-desktop.png)，均待人工审核。

上一阶段只读核实本地 `backend/lifeos.db` 为 1 个账号，`admin` 有 9 个习惯、49 个计划、65 条打卡，打卡分布在 13 天。原开发记录中 8 个习惯指演示批次。C0 的 E2E 使用独立 SQLite，开发库 SHA-256 在执行前后保持一致：

```text
F826CB07E521D213C38C5B1486BAC5401BACC3708A7414F436FE6E0521FA8475
```

### 技术债务与阻塞

- **会话与请求。** 生产密钥仍有开发回退值。没有续期、服务端撤销或跨标签页协调。习惯和计划响应缺少完整运行时校验，超时和正文解码的反馈需区分。月缓存缺少跨客户端刷新，创建请求超时后的重复提交风险待处理。
- **历史与日期。** 实时历史用当前习惯清单，删除习惯会改写可见的过去统计；已有会话快照保留当时的副本。是否改为历史分母、归档或持久化快照，须先确认语义。跨午夜、跨时区和设置对顶部日期组件的作用范围待明确。
- **视觉与资源。** 此前尝试读取 Figma 的节点、元数据和截图均受 Starter 额度限制。Dashboard、Habits、Plans 的实现可审阅，原稿高保真对照须等待可读设计或同视口导出图。Iconfont 作者、许可与再分发范围待核实。人工批准视觉候选是正式基准的前置条件。
- **测试。** 待补 E2E 注册、登录失败/过期、习惯与计划的多账号和更多空/错误/加载态、快照、跨午夜和真实并发。横向溢出通过只证明被测容器未溢出，不能代替裁切、视觉或完整无障碍验收。候选模式与基准比较模式须在报告中区分。

### 接续位置

审计开始时为 `feature/auth`，HEAD `e52f057`，与本地记录的 `origin/feature/auth` 双向差异为 0，暂存区为空。前后端、测试及文档有大量未提交和未跟踪内容。当前工作区是审计依据，远端提交不是完整副本。

下一步验收 C1.2 的登录和路由交互，并决定是否批准 Cookie 认证提案。只有获批的 PNG 可写入正式视觉基准。冻结快照和设置持久化另行确认，后续验收门槛见 [开发路线图](DEVELOPMENT_ROADMAP.md)。


---

## V2.1 迁移前快照 · PROJECT_STATUS.md

以下保留迁移前的正文。状态、约束和命令按当时记录理解。

# LifeOS 项目状态

核对日期：**2026-11-11（Asia/Shanghai）**。这是唯一的当前进度摘要。新对话从 [交接入口](CODEX_HANDOFF.md) 开始；旧阶段和详细证据在 [历史归档](HANDOFF_HISTORY.md)。

- **工作区：** `feature/auth`，HEAD `e52f05792536e7c306d685dbb3b4545dfbbd0458`。与本地记录的上游 `origin/feature/auth` 相差 0/0，未执行 fetch。暂存区为空，保留了既有未暂存和未跟踪内容。HEAD 不能代表完整工作区。
- **技术栈：** Vue 3、TypeScript、Vite、Vue Router、Pinia、Ant Design Vue；Python 3.11+、FastAPI、Pydantic、SQLAlchemy、SQLite。认证用 PyJWT，浏览器测试用 Playwright。具体入口和版本见[架构](../ARCHITECTURE.md)。
- **开发库：** `backend/lifeos.db` 保持 SQLite v2，SHA-256 `2562d3f0af9c194673c1219b5bfb12d730debba519e926337d0e02eb22cc30d3`。C1.3 测试在独立库验证 v3。新版启动要求 v3，真实库升级另行授权。

## 已实现与验收状态

| 模块 | 当前实现 | 验收边界 |
| --- | --- | --- |
| Auth（5 条业务 API） | 登录签发内存 Access JWT 和 HttpOnly Refresh Cookie；新增 `/refresh`、`/logout`。带 `sid` 的 JWT 在会话撤销后无法授权新请求。 | C1.3-A/B/C 已实现，隔离环境验证通过，待用户验收。 |
| Habits（6 条）、Plans（4 条） | 已接真实 API、按账号隔离和 SQLite 持久化；含打卡及计划完成切换。 | 已有 API 兼容基线与浏览器回归。 |
| Tasks（4 条） | 已接真实 FastAPI 和 SQLite v2；刷新与重新登录可读回任务。C1.1 已接 Ant Design Vue 日期选择器，清空发送 `due: null`。 | C1 持久化和联调已通过人工验收；C1.1 日期和代理请求有自动化证据。 |
| Dashboard、History | 复用习惯、计划和任务数据实时聚合；未安排任务不计入每日统计。History 可保存会话内的手动快照。 | 无独立快照后端 API 或表；实时历史会随源数据变化。 |
| Settings | 显示真实账号，支持服务端退出及切换本次会话的月历周起始日。 | 偏好在刷新或换号时重置。 |

已注册 **19 条业务 API**，另有根地址和健康检查。路径、请求与响应见 [API 契约](../BACKEND_API_CONTRACT.md)。

## 验证与已知缺口

- **2026-11-11 · C1.3-A/B/C：** 后端隔离 unittest 66/66，前端 Node 15/15，类型检查与构建通过。[Chromium 全量 66/66](../../frontend/playwright-report/run-Y5W7n5/index.html)，含 18 项认证、13 项业务、28 项响应式和 7 张视觉候选。浏览器请求证明两条过期 Bearer 401 共享一次续期、两页串行轮换均返回 200、退出后旧 Cookie 和带 sid 的 Bearer 均返回 401。使用实际生产配置的 HTTPS TestClient 验证 Secure、HttpOnly、SameSite=Lax、Path=/ 和 30 天 Max-Age。

- **2026-11-11 · C1.2.1 诊断：** 将 Chromium 时钟调快 45 分钟，复现登录 API 200 后前端拒绝建立会话，以及刷新时删除有效凭证、未发 `/me`。先前固定工作日期的测试没有覆盖此条件；用户原验收设备的实际原因仍须复验确认。
- **2026-11-11 · C1.2.1 最终自动化验收：** [Chromium 全量 63/63](../../frontend/playwright-report/run-DryAx1/index.html)（认证 15、业务 13、响应式 28、视觉候选 7）；[登录专项 15/15](../../frontend/playwright-report/run-v9T0bA/index.html)。均无失败或跳过。两次 Node 测试各 14/14，类型检查和构建退出码均为 0。Windows 25H2、Playwright 1.65.0、Chromium 158.0.8127.18，使用真实 FastAPI 和带标记的独立 SQLite v2。真实库测试前后 SHA-256 一致。
- **C1.2.1 历史证据：** 浏览器快 45 分钟仍能登录并刷新，磁盘配置重启后发一次带 Bearer 的 `/me`。该恢复路径已由 C1.3 的 `/refresh` 取代。历史测试也覆盖提交锁、网络失败重试、账号隔离和 Tasks 请求。
- **C1.2.1 修复后的历史验证：** [Chromium 全量 60/60](../../frontend/playwright-report/run-5ICL1r/index.html)、[登录专项 12/12](../../frontend/playwright-report/run-Loamww/index.html)。
- **历史自动化：** C1.2 [全量 Chromium 57/57](../../frontend/playwright-report/run-vDxwqp/index.html)、[登录专项 9/9](../../frontend/playwright-report/run-gZ5INr/index.html)，Node 测试 11/11、类型检查和构建通过。后端最近记录为隔离库完整套件 57/57（Tasks 后端阶段），C1.2.1 未重跑后端单测。报告是本地忽略产物，历史结果不算本轮重测。
- **已知缺口：** 会话历史无定期清理。生产 HTTPS 代理、真机和 Chromium 以外浏览器待验证。原生密码保存提示和正式视觉基准仍依赖浏览器或人工流程。Habits／Plans 响应校验与缓存新鲜度、创建超时后的重复写入策略待完善。
- **待批准或确认：** 真实开发库 v3 迁移、History 冻结语义、周起始偏好持久化及视觉基准。

**下一项任务：** 等待用户验收 C1.3。真实库启动新版前需要另行授权并备份迁移。

---

## V2.1 迁移前快照 · frontend/docs/CODEX_HANDOFF.md

以下保留迁移前的正文。状态、约束和命令按当时记录理解。

# LifeOS 新对话交接入口

LifeOS 是 Vue 3 和 FastAPI 驱动的个人习惯、计划、任务和历史工作台。当前 C1.3 已完成 A/B/C，隔离库验证通过，等待用户验收。真实开发库仍为 v2，新版应用要求 v3。见 [PROJECT_STATUS.md](PROJECT_STATUS.md)。

业务经统一请求层，账号状态按会话隔离。SQLite 由 [ADR 0001](../adr/0001-sqlite-versioned-migrations.md) 规定显式迁移，启动只校验。真实库迁移单独授权，测试只使用独立库。

## C1.3 接续说明

- 后端新增会话模型、轮换服务和 v3 迁移。`/api/auth/login` 保留旧响应体，浏览器主动启用 Cookie。`/refresh` 轮换摘要，`/logout` 撤销该 Cookie 的会话。带 `sid` 的旧 Bearer 在撤销后拒绝新请求，无 `sid` 的短时 Bearer 保留原期限。见 [ADR 0002](../adr/0002-cookie-refresh-sessions.md) 和 [API 契约](../BACKEND_API_CONTRACT.md)。
- 前端仍使用原有路由守卫和登录界面。`auth.ts` 从 Cookie 恢复，内存保留短时 JWT。`apiClient.ts` 对同一会话按需刷新与重试，`authCoordinator.ts` 用 Web Locks 串行 Cookie 操作并广播会话变动。缺少任一 API 时降级为内存 Bearer。浏览器密码管理器仍独立。
- 独立验证为后端 66/66、前端 Node 15/15、[Chromium 66/66](../../frontend/playwright-report/run-Y5W7n5/index.html)，类型检查与构建通过。真实数据库未迁移。生产代理与非 Chromium 浏览器待验收。

## C1.2.1 历史记录

- 修改 `src/stores/auth.ts`、`src/router/workspaceGuard.ts`、`src/utils/{apiClient,authApi}.ts`、`src/components/layout/AuthDialog.vue`、`tests/workspace.test.mjs` 与 `tests/e2e/smoke/login.spec.ts`；未改后端接口、业务 Store 或数据库。
- 登录及恢复由服务端确认 JWT；浏览器用响应 `Date` 和单调时钟估算界面过期时间，缺少可用时间则由受保护接口的 Bearer 401 确认失效。存储的 JWT 格式可解析时，由 `/me` 判定有效性。并行恢复只发一次请求；无凭证不调用。无 Bearer 质询的 401 不清理当前会话，旧请求也不能清除新账号。
- 「自动登录」只保存当前 JWT（默认 30 分钟，不续期）；「记住密码」只请求受支持的浏览器密码管理器，仍保留原生自动填充属性。两项默认都不勾选，应用不保存明文密码。旧文档的「刷新后保持登录」是 C1.2 历史界面文案。
- 登录专项、真实请求状态与全量回归记录见 [PROJECT_STATUS.md](PROJECT_STATUS.md#验证与已知缺口)。认证专项报告只附方法、路径、状态和是否携带 Bearer，不含凭证。
- 2026-11-11 独立验收：[登录专项 15/15](../../frontend/playwright-report/run-v9T0bA/index.html)、[全量 63/63](../../frontend/playwright-report/run-DryAx1/index.html)，两次 Node 测试各 14/14，类型检查与构建通过。仅扩展了 `tests/e2e/smoke/login.spec.ts`、`tests/e2e/functional/workspace.spec.ts` 和 `tests/e2e/functional/tasks.spec.ts`，未修改业务代码。新增浏览器磁盘配置重启、签名正确的过期 JWT 和并发真实 Bearer 401 用例，并增强并发导航、任务请求头、旧账号迟到响应和退出后路由保护断言。
- 最终自动化验收使用 Playwright 自带 Chromium 和隔离 FastAPI/SQLite，不需要用户重复逐项手测。浏览器原生密码保存提示由浏览器控制，不计入 Playwright 验收。若实际环境仍异常，记录登录、`/me` 和首条业务请求的状态、是否携带 Bearer 以及失败文案，不记录 Token 或密码。

## 新对话启动

1. 读根 [AGENTS.md](../../AGENTS.md)，确认任务范围及适用的更近规则。
2. 读本交接入口，识别最近接续点、已确定的决策和待批准事项。
3. 读根 [PROJECT_STATUS.md](PROJECT_STATUS.md) 和[路线图](DEVELOPMENT_ROADMAP.md)，再按下表选读相关专项文档。历史归档仅在需要追溯证据时打开。
4. 核对工作目录、仓库根目录、分支、HEAD、暂存区、已跟踪修改和未跟踪文件，再看任务相关源码、配置、数据库结构或测试证据。可用 `git rev-parse --show-toplevel`、`git rev-parse HEAD`、`git --no-optional-locks status --porcelain=v1 --branch -uall` 和 `git diff --cached --name-status`。
5. 对照文档识别冲突。实现看当前源码、实际配置与只读数据库检查；测试看有日期和环境的执行结果；批准和人工验收以用户的明确指令或可追溯记录为准。工作区内容不能从 HEAD 推断，历史记录不能替代复核。
6. 输出简短状态：当前阶段、证据、工作区边界、冲突和下一项候选任务。
7. 如果本轮只要求接手，等待用户指定任务。已有明确任务时仅执行授权范围；文档中的建议不构成批准。

## 按问题读取

| 要找什么 | 文档 |
| --- | --- |
| 长期约束 | [AGENTS.md](../../AGENTS.md) |
| 如何开发、审查、验收；如何执行阶段检查点和压缩交接 | [ENGINEERING.md](../ENGINEERING.md#9-上下文管理与阶段检查点) |
| 现在怎样运行，数据和模块怎样连接 | [ARCHITECTURE.md](../ARCHITECTURE.md) |
| 当前做到哪、哪些事项仍未批准 | [PROJECT_STATUS.md](PROJECT_STATUS.md) |
| 阶段目标、依赖与完成条件 | [DEVELOPMENT_ROADMAP.md](DEVELOPMENT_ROADMAP.md) |
| 已实现 API、建议接口和迁移操作 | [BACKEND_API_CONTRACT.md](../BACKEND_API_CONTRACT.md) |
| 如何跑浏览器测试、排查和批准截图基准 | [E2E_TESTING.md](../../frontend/docs/E2E_TESTING.md) |
| 认证与迁移决策 | [ADR 索引](../adr/README.md)、[C1.3 Cookie 会话](../adr/0002-cookie-refresh-sessions.md) |
| 旧阶段、原工作区保护清单和历史验证证据 | [HANDOFF_HISTORY.md](HANDOFF_HISTORY.md) |

可复制到新对话：

> 接手当前 LifeOS 工作区。按根 AGENTS.md 和 docs/context/CODEX_HANDOFF.md 的启动流程做只读核对，保留已有暂存、修改和未跟踪文件。报告实际状态、证据与冲突后等待我指定任务；不要依据历史记录或提案自行开发、迁移或提交。
