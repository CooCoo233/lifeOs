# LifeOS 浏览器 E2E 与视觉回归

Playwright Test 使用 Chromium，在同一个运行中启动专用 Vite 和 FastAPI。Node 测试与 E2E 独立运行。

## 安装和运行

使用项目现有的 Node、npm 和后端 Python 虚拟环境。Playwright 已在锁文件中；已有环境直接运行。新环境确需安装且获准后，在 `frontend/` 执行：

```powershell
npm ci
npx playwright install chromium
```

Linux 缺少 Chromium 系统库时，先参考 [Playwright 的浏览器安装文档](https://playwright.dev/docs/browsers)，按运行环境单独安装系统依赖。

```powershell
npm test
npm run test:e2e
node tests/e2e/fixtures/run.mjs --grep '计划增删改'
npm run test:e2e:visual
node tests/e2e/fixtures/run.mjs visual --candidates
```

正常测试无需手动启动服务。运行器为本轮创建目录和测试凭据，Playwright 启动 Vite `127.0.0.1:4179` 和 FastAPI `127.0.0.1:8079`，用 `/api/health` 检查启动与代理。服务使用独立端口，不复用已启动的服务。端口占用时先查清占用程序，测试运行器不会终止它。默认 Python 是 `backend/.venv`；可用 `LIFEOS_E2E_PYTHON` 指定另一套已安装后端依赖的 Python 可执行文件。

## 数据库和固定场景

- 每轮独占创建 `frontend/.e2e/run-*/lifeos-e2e.sqlite`。夹具核对目标路径、拒绝链接、写入独立标记，并在导入后端前覆盖数据库地址、签名密钥和可信 Origin。确认应用引擎路径指向本轮文件后才迁移或重置。迁移只在新建隔离库执行到 v5。迁移后、重置前和只读核对时都检查版本与标记。
- 每例开始前事务性重置隔离库。测试凭据由运行器生成。业务夹具用真实登录接口签发 HttpOnly Cookie，通过 `/api/auth/refresh` 建立浏览器会话；后端预检和数据准备使用同一运行的短时 Bearer。
- 固定工作日期是 `2024-11-15`，浏览器设为上海时间 10:00。Habits 包含三条固定 ID 习惯、连续打卡和不同的七日完成率。Plans 含同一时间、无时间、已完成与待完成计划。History 使用截至工作日期的 30 天记录。后端 JWT 校验使用真实时间。
- 每例清空隔离库的账号偏好、History 快照、Tasks，再重置源数据和用户。用户外键级联清理认证会话与轮换历史。需要任务数据的用例可通过 `seededTasks` 用真实 POST 创建，两套临时账号用于换号及迟到请求测试。
- Settings 专项通过真实 API 读写偏好，并用 `inspect-preferences` 只读核对本轮隔离文件的行。正常持久化请求通过 Vite 代理到 FastAPI。故障用例只注入超时或错误，仍使用真实 GET 核对结果；无偏好行的正常响应为 `200`，包含周一与 `updated_at:null`。

## 目录与断言

| 路径 | 用途 |
| --- | --- |
| `playwright.config.ts` | 服务、Chromium、报告、超时和失败产物配置 |
| `tests/e2e/fixtures/` | 启动与数据、会话、页面就绪条件、键盘、溢出和截图方法 |
| `tests/e2e/smoke/` | 访客路由、注册、登录错误与断网、JWT 验证和刷新恢复 |
| `tests/e2e/functional/` | 习惯和计划 CRUD、Dashboard 与 History 联动、任务与设置的现有能力 |
| `tests/e2e/responsive/` | 七个页面在四种视口下的渲染和溢出检查 |
| `tests/e2e/visual/` | 桌面截图用例与经批准的基准 |

四种视口为 Desktop 1440×900、Small Desktop 1024×768、Tablet 768×1024、Mobile 375×812。默认语言 `zh-CN`、时区 `Asia/Shanghai`、浅色和减少动画。溢出断言比较文档及主容器的 `scrollWidth` 与 `clientWidth`，正常纵向滚动条不会触发误判。局部横向滚动容器需确实有 `overflow-x: auto/scroll`，外层页面仍须保持无溢出。

新增测试优先使用可访问名称、`getByRole`、`getByLabel` 和 `getByText`。用 `locator.press()` 或 `keyboard.press()` 验证 Tab、Enter、Space 和 Escape。键盘和弹层场景复用 `fixtures/interaction.ts`。新增页面在 `fixtures/screens.ts` 添加业务内容就绪条件，再接入响应式和视觉用例。

## 候选截图、基准与 Figma

Figma 原稿对照由人工在相同视口下检查。Playwright 基准来自已经人工验收的应用截图，只用于识别后续代码改动造成的视觉变化。

视觉用例等页面与业务数据就绪，再等字体和图片解码，移开鼠标，等布局绘制并在截图时禁用动画和隐藏光标。现有基准由 `toHaveScreenshot()` 比较。没有基准时只在 `test-results/<运行名>/…/candidate/` 写 PNG，并附到报告。`--candidates` 可在已有基准时重新生成候选。候选用例执行成功只代表截图生成成功。

验收候选后，将批准的 PNG 手工复制到报告注释提示的位置 `tests/e2e/visual/baselines/<platform>/chromium/`，保留截图文件名。用同一操作系统、浏览器版本和字体环境复跑视觉用例。运行器禁用自动更新基准，也拒绝 `--update-snapshots`。

## 报告和失败排查

运行开始会输出 `run-*` 名称。浏览器报告和产物各自按运行名存放。

```powershell
npx playwright show-report playwright-report/run-你的运行名
npx playwright show-trace test-results/run-你的运行名/用例目录/trace.zip
```

- 失败时查看 HTML 报告中的步骤、截图、视频和 Trace。视觉失败先核对视口、字体和固定数据，再比较 expected、actual 与 diff。
- Trace 和视频只在失败时保留，常规截图也只在失败时保存；视觉候选另存。报告可能包含本轮临时凭据和令牌，应作为本地测试产物处理。
- 服务启动失败先确认 Python 环境、端口与浏览器是否安装。检查报告时区分实际通过、失败、未运行和仅生成视觉候选。

## 覆盖审计与维护

最新本地报告和开发库校验记录在 [项目状态](../../docs/context/PROJECT_STATUS.md)，旧证据在[历史归档](../../docs/context/HANDOFF_HISTORY.md)。测试前后 SHA-256 来自运行轮的独立校验，Playwright HTML 报告本身不包含开发库哈希。需要核对时只读打开 SQLite 主文件，使用共享只读方式处理运行中 Windows 服务的文件锁。测试产物、独立库和预留的 `playwright/.auth/` 由根 `.gitignore` 排除，不会随 Git 同步；报告在另一工作区缺失时，不把历史结果记作本轮已验证。当前会话通过隔离浏览器上下文恢复，未生成单独认证状态文件。

- Node、后端接口与 E2E 可以覆盖同一业务的不同层次。保留契约断言和用户可见结果，避免每个视口重复整套 CRUD。访客用例的测试账号 API 登录属于隔离服务预检，浏览器仍从访客状态开始。
- 现有响应式检查验证核心内容、关键按钮、统计卡换行和主容器溢出，无法单独证明没有局部裁切。截图默认使用桌面正常数据。C1.2 已覆盖真实注册、错误密码、服务端拒绝无效 JWT 与三种宽度的认证表单；Tasks 已覆盖双账号和表单。后续优先补运行中令牌过期、习惯和计划的换号边界、更多空/加载态及 History 快照，而不是增加相同页面的宽度用例。
- Tooltip 断言以提示内容区分进入和退场元素，同时验证旧提示最终隐藏。两字按钮的可访问名称可能包含组件库插入的空格，语义定位时允许这种空白变化。
- 缺少基准时当前脚本允许候选成功。正式基准批准后，持续回归门禁需要显式区分候选、已比对和缺失基准，不能只看绿色用例数。Firefox、WebKit 与真机覆盖另行验收。

Playwright 参考：[Web server](https://playwright.dev/docs/test-webserver) · [Clock](https://playwright.dev/docs/clock) · [视觉比较](https://playwright.dev/docs/test-snapshots)
