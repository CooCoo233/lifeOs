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
npm run test:e2e -- tests/e2e/functional/settings.spec.ts tests/e2e/functional/history.spec.ts
npm run test:e2e -- tests/e2e/functional/write-recovery.spec.ts
npm run test:e2e -- tests/e2e/functional/habits.spec.ts tests/e2e/functional/history.spec.ts tests/e2e/functional/workspace.spec.ts
node tests/e2e/fixtures/run.mjs --grep '计划增删改'
npm run test:e2e:visual
node tests/e2e/fixtures/run.mjs visual --candidates
```

正常测试无需手动启动服务。运行器为本轮创建目录和测试凭据，Playwright 启动 Vite `127.0.0.1:4179` 和 FastAPI `127.0.0.1:8079`，用 `/api/health` 检查启动与代理。服务使用独立端口，不复用已启动的服务。端口占用时先查清占用程序，测试运行器不会终止它。默认 Python 是 `backend/.venv`；可用 `LIFEOS_E2E_PYTHON` 指定另一套已安装后端依赖的 Python 可执行文件。两套运行器均隔离后端 dotenv 与外部模型凭据，启动前拒绝会被 Vite 加载的前端 dotenv 文件。常规套件显式使用 `legacy` 和快照 v1 能力。

每轮独立使用 Vite 和 Playwright 转译缓存。Vite 依赖扫描从应用的 `index.html` 开始，测试期间关闭文件监听和 HMR。Chromium 先验证登录页能渲染，再进入用例各自的原有超时预算。

## 数据库和固定场景

- 每轮独占创建 `frontend/.e2e/run-*/lifeos-e2e.sqlite`。确认应用引擎路径指向本轮文件后，运行正式迁移链到 v22。启用监听前校验 schema、外键、完整性及 `0x4C4F4532` 标记。夹具拒绝链接路径，重置及只读探针前核验数据库文件头、版本和标记。日常开发数据保存在独立的 `.lifeos-dev/`。
- Daily Brief 专项通过 `npm run test:e2e -- functional/daily-brief.spec.ts` 运行。浏览器故障和旧混合简报用例拦截简报响应。真实 HTTP 用例在隔离运行目录按需启用固定服务时钟、测试知识素材和进程内假排序器，验证单条及四条发布与读取，测试结束后恢复默认场景。不调用真实内容源。
- 首次 Seed 使用现有打卡服务生成合法的手动来源、审计和统计投影，再在本轮目录内生成只读基线。各例开始前使用 SQLite Backup API 恢复数据库基线，连同审计、收据和会话一起重置。数据库触发器始终按正式 schema 工作。
- 固定工作日期是 `2024-11-15`，浏览器和隔离 Habit 服务设为上海时间 10:00，后端 JWT 校验使用真实时间。Habits 含三条固定 ID、基线规则和 30 天记录。归档／恢复用例通过 `habit-date` 调整 Habit 服务日期并在结束时复位。Plans 含同一时间、无时间、已完成与待完成计划。需要任务数据的用例可通过 `seededTasks` 用真实 POST 创建。
- 两套临时账号用于换号及迟到请求测试。业务夹具用真实登录接口签发 HttpOnly Cookie，通过 `/api/auth/refresh` 建立浏览器会话。后端预检和数据准备使用同一运行的短时 Bearer。
- Settings 专项通过真实 API 读写偏好，并用 `inspect-preferences` 只读核对本轮隔离文件的行。正常持久化请求通过 Vite 代理到 FastAPI。故障用例只注入超时或错误，仍使用真实 GET 核对结果；无偏好行的正常响应为 `200`，包含周一与 `updated_at:null`。
- 运行失败时，Playwright 关闭本轮服务，运行器清理本轮 `.e2e/run-*` 内的数据库和浏览器配置等临时资源。HTML 报告、Trace 等调试产物仍在各自的输出目录。成功运行的隔离库保留供核验。
- Settings 与 History 联动用例在 375px、768px 和 1440px 保存周起始日，校验星期表头、月首占位、实时统计与冻结快照。迟到 PATCH 与畸形响应场景先由 FastAPI 完成提交，再由 Playwright 延迟或替换交给页面的响应。
- 写入恢复专项在 1280px、1440px 和 1920px 覆盖超时、断网、无效正文、5xx 和删除响应中断。测试先通过 FastAPI 真实提交，再注入故障并用真实 GET 核对写入次数、实时统计与冻结快照。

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


## 与外部后端组合（schema v22）

默认 E2E 使用前端仓库自带的 `../backend`。该目录在本分支上仍可能是较旧 schema；与配对的 v22 后端组合时，**不要**临时改 fixture 文件，改用环境变量：

```bash
# 在 frontend/ 目录执行。LIFEOS_E2E_BACKEND 必须是 backend 包目录（含 app/ 的那一层）。
export LIFEOS_E2E_BACKEND=/absolute/path/to/paired-backend/backend
# 配对后端若无 .venv，指向已安装后端依赖的 Python（例如基线 backend/.venv）。
export LIFEOS_E2E_PYTHON=/absolute/path/to/.venv/bin/python
npm run test:e2e
```

`environment.ts` 的 `backend` / `python` 与 `database.py` / `v14_database.py` 的 `sys.path` 均读取同一 `LIFEOS_E2E_BACKEND`，避免只改 TS 路径仍从自带 backend 启动。启动日志应出现 `user_version=22`。`npm run test:e2e:current`（及兼容别名 `test:e2e:v14`）同样尊重这两个变量。夹具仍使用独占临时目录，初始化与清理无副作用。

新建打卡 seed 使用 `expected_revision=0`；更新已有记录必须先读取服务端实际 revision，不得写死 0，也不得绕过后端 revision 检查。

## 覆盖审计与维护

### 当前 schema 的兼容与 F3 验收

日常人工验收使用 [固定 `--review` 入口](../../README.md#固定人工验收入口)。以下兼容与新版自动化使用 runner 自建的测试库，仍在各自模式和夹具下单独运行。

在 `frontend/` 运行 `npm run test:e2e:current`。`npm run test:e2e:v14` 保留为同一运行器的兼容命令。现行夹具使用独占的 `.e2e/run-v14-*/lifeos-v22.sqlite`、单 worker、回环 API `8088` 和同源 Vite `4188`。监听前核对引擎路径、v22、标记、完整性及外键。新版创建的发布门禁和默认应用行为保持现有配置。

逐组运行以下矩阵，每组使用新的 PowerShell 进程或明确清除上一组的夹具开关。使用 `VITE_LIFEOS_F3_MODE` 选择模式。命令示例为 `npm run test:e2e:current -- core-pages.spec.ts`，可通过 `node tests/e2e/fixtures/v14_run.mjs --list core-pages.spec.ts` 在相同设置下只查看收集结果。

| 文件 | 模式 | 附加环境变量 |
| --- | --- | --- |
| `compatibility.spec.ts` | `legacy` | 无。使用 runner 默认的快照 v3 能力 |
| `core-pages.spec.ts` | `core`、`read` 各一组 | 无 |
| `daily-execution.spec.ts` | `core`、`read` 各一组 | `LIFEOS_F3_EXECUTION_FIXTURES=1` |
| `history-recycle.spec.ts` | `core`、`read` 各一组 | `LIFEOS_F3_HISTORY_FIXTURES=1` |
| `core-workflow.spec.ts` | `core`、`read` 各一组 | `LIFEOS_F3_WORKFLOW_FIXTURES=1` |
| `core-workflow.spec.ts` | `core`，默认快照 v1 路径 | `LIFEOS_F3_WORKFLOW_FIXTURES=1`，`LIFEOS_F3_D1_DEFAULT=1` |
| `task-create.spec.ts`、`planning-create.spec.ts` | 两份均有 `core`、`read` 组，规划创建另有 `legacy` 组 | 基础夹具。规划的 legacy 组注册临时账号。 |
| `audit-fix-a.spec.ts` | `core` | `LIFEOS_F3_EXECUTION_FIXTURES=1` |
| `audit-fix-b.spec.ts` | `core` | `LIFEOS_F3_EXECUTION_FIXTURES=1` |
| `form-feedback.spec.ts`、`planning-feedback.spec.ts`、`modal-field-motion.spec.ts` | 以 `core` 的专项为主；`form-feedback` 另有 legacy 分支 | `form-feedback` 的安排场景需执行夹具。逐帧可见 Chrome 专项可按记录为 `modal-field-motion` 指定 `LIFEOS_VISIBLE_CHROME=1`。 |

同一命令传入工作流或历史夹具开关时，运行器把依赖基础数据的 `core-pages`、`beijing-workspace`、`form-feedback` 和 `planning-review` 分到独立基础夹具。`core` 下同时指定执行夹具、`audit-fix-a` 和 `daily-execution` 时，`daily-execution` 使用一份新库，保留其对未修改安排和初次习惯联动的断言。各组依次使用同一组回环端口并分别产出报告，任一失败保留非零退出码。

双实例会话使用 `node node_modules/@playwright/test/cli.js test --config=playwright.dev-sessions.config.ts`。当固定开发端口已被使用，在 PowerShell 先设置 `$env:LIFEOS_DEV_SESSIONS_ALTERNATE='1'`，用 `15273`、`15832` 前端端口运行。该配置只启动两个新的专用隔离开发配置，端口已占用时拒绝复用服务。验证完成后保留独立测试库和报告。

每轮 HTML 报告及 `test-results/<运行名>/report.json` 单独留存。独立 Daily Brief 模拟 UI 用例可用 `node node_modules/@playwright/test/cli.js test --config=playwright.daily-brief.config.ts` 执行。

记录模式、夹具、视口、真实或替代请求、报告及退出码。按 `--list` 核对目标组确有收集，按套件区分失败、跳过和未运行。重试、迟到响应和真实提交后的响应丢失用例应保留业务断言，普通截图与隔离自动化仅覆盖其实际操作。人工复验和剩余盲区见 [F-AUDIT-01](../../docs/audits/F_AUDIT_01.md)。

历史 v9／B1-D 和早期 v14、v15 的原版本复跑依赖与原运行匹配的前后端源码及依赖。现行 v22 上的兼容用例验证旧协议和合成旧数据的迁移语义。报告和 Trace 仅作为本地测试产物。 [F2 设计](../../docs/architecture/LifeOS_V1_FRONTEND_F2_COMPATIBILITY_DESIGN.md)

最新本地报告和开发库校验记录在 [项目状态](../../docs/context/PROJECT_STATUS.md)，旧证据在[历史归档](../../docs/context/HANDOFF_HISTORY.md)。测试前后 SHA-256 来自运行轮的独立校验，Playwright HTML 报告本身不包含开发库哈希。需要核对时只读打开 SQLite 主文件，使用共享只读方式处理运行中 Windows 服务的文件锁。测试产物、独立库和预留的 `playwright/.auth/` 由根 `.gitignore` 排除，不会随 Git 同步；报告在另一工作区缺失时，不把历史结果记作本轮已验证。当前会话通过隔离浏览器上下文恢复，未生成单独认证状态文件。

- Node、后端接口与 E2E 可以覆盖同一业务的不同层次。保留契约断言和用户可见结果，避免每个视口重复整套 CRUD。访客用例的测试账号 API 登录属于隔离服务预检，浏览器仍从访客状态开始。
- 现有响应式检查验证核心内容、关键按钮、统计卡换行和主容器溢出，无法单独证明没有局部裁切。截图默认使用桌面正常数据。C1.2 已覆盖真实注册、错误密码、服务端拒绝无效 JWT 与三种宽度的认证表单；Tasks 已覆盖双账号和表单。后续优先补运行中令牌过期、习惯和计划的换号边界、更多空/加载态及 History 快照，而不是增加相同页面的宽度用例。
- Tooltip 断言以提示内容区分进入和退场元素，同时验证旧提示最终隐藏。两字按钮的可访问名称可能包含组件库插入的空格，语义定位时允许这种空白变化。
- 缺少基准时当前脚本允许候选成功。正式基准批准后，持续回归门禁需要显式区分候选、已比对和缺失基准，不能只看绿色用例数。Firefox、WebKit 与真机覆盖另行验收。

Playwright 参考：[Web server](https://playwright.dev/docs/test-webserver) · [Clock](https://playwright.dev/docs/clock) · [视觉比较](https://playwright.dev/docs/test-snapshots)
