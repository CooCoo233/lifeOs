# DEV-RECOVERY-02 隔离开发与前端回归

2026-11-25（Asia/Shanghai）实施和回归验证完成，用户已验收，接受 B1D-001 延期。失败断言及视觉候选作为阶段证据保留。

- 方案与实施依据：用户明确批准执行上轮 DEV-RECOVERY-02 方案，并要求保留断言标准、分离开发库与自动化库、记录业务缺陷和实际收集结果。
- 实施范围：前端测试运行器与夹具、Windows 隔离开发入口、验证和文档。沿用现有迁移 CLI、Uvicorn 和 Vite。
- 停止条件：提交本批报告后等待审核。需要修改产品行为时记录复现，继续独立验证。F-UI-01 须独立授权。

开工基线为 `feature/auth` / `e9c3764`，暂存区为空。已有 99 个已跟踪文件修改和 293 个未跟踪文件。本批保护既有改动与真实开发库。工作区迁移目标为 v17，旧常规夹具固定 v9，旧新版回归夹具固定 v15。

## 交付范围

- 常规 Playwright 启动真实 FastAPI，并通过 v17 的打卡服务 Seed。每例从本轮核验的基线备份恢复，清除审计、收据、会话及业务状态，保留全部正式数据库约束。习惯联合用例继续使用原有跨午夜时间和 SQL 断言。
- 新版回归沿用旧任务迁入、历史、安排及回收站夹具。新增 `npm run test:e2e:current`，原命令继续指向同一运行器。单 worker，按模式分组启动并生成 HTML、JSON 证据。
- 隔离启动器复用迁移 CLI、Uvicorn 和项目 Vite 配置。默认数据保存在 `.lifeos-dev/default/`，标记 `0x4C4F4445`。E2E 数据保存在 `frontend/.e2e/`，标记 `0x4C4F4532`。开发配置按名称复用并锁定，同名配置同时只能启动一次。
- Vite 依赖扫描限于应用的 `index.html`。此前工作区积累的 Playwright HTML 被默认扫描范围包含，并在并行运行时触发过开发页重载。测试使用独立 Vite 和 Playwright 缓存，停用 HMR 和文件监听，测试前验证实际登录页渲染。各用例原超时预算保持不变。

## 首轮与复核

- 常规首轮收集并执行 142 项，130 通过、12 失败、0 跳过，退出 1。失败涉及首次 Vite 加载超时、习惯联合用例缺少时钟和 SQL 探针、Settings 探针残留 v9 断言。Settings 只将探针预期版本由 9 改成 17，业务断言保持。 [常规首轮 HTML](../../../frontend/playwright-report/run-xEitjI/index.html)
- 新版联合用例复跑发现两处测试操作竞态。显式重放用例在完成选项响应前按 Enter，追踪中没有提交请求。双标签用例的「任务」定位同时匹配侧栏和旧工作区。现等待确认按钮启用，再以键盘提交，并将导航操作限定在主导航。请求次数、原载荷、收据和审计事件的断言保留。 [联合用例首轮 HTML](../../../frontend/playwright-report/run-v14-sJfBlQ/index.html)
- 独立 Daily Brief 用例首轮收集 5 项、通过 0、失败 5、跳过 0。总览当前依赖 `GET /api/habits/stats` 的逐日范围响应，旧模拟只提供习惯和打卡列表。补齐现行规则和统计投影，保留 40% → 60%、布局和键盘等断言。 [首轮独立 UI 报告](../../../frontend/playwright-report/run-brief-125306/index.html) · [Habit 统计契约](../../BACKEND_API_CONTRACT.md#b1-b-规则统计与关联接口)
- Windows 隔离配置 `recovery-02-smoke-6152` 的新建及重启两次烟测均通过。前端 `15273`、后端 `18271` 的直连健康、代理健康、OpenAPI、Chromium 登录和任务读取均成功。重复启动同一配置被拒绝，结束后两个端口均停止。重启保留原合成任务，v17、开发标记、完整性和外键均核验通过。
- 用日常开发配置路径调用 E2E 重置时，目录校验拒绝并退出 1。两类启动流程使用不同的目录和数据库标记。

## 已复现业务问题

- **B1D-001，旧版浏览器跨上海业务日。** 用 `legacy`、`America/Los_Angeles` 浏览器在上海周日 23:59 登录，再把服务端业务时钟及浏览器时钟推进到 2024-11-18 00:01 并刷新总览。当日打卡和服务端周分段均通过，浏览器工作日期仍为 2024-11-17，测试期望 2024-11-18。旧版 `app` Store 默认日期从设备本地日期取值，影响该环境下总览的默认业务日期及依赖该选中日期的读取。此 P1 已在既有台账批准延期，回归仍执行并保留失败。 [定向复核 HTML](../../../frontend/playwright-report/run-XNtY0q/index.html) · [旧版选日源码](../../../frontend/src/stores/app.ts) · [延期记录](../habit-history/TASKS.md)

## 验证结果

| 检查 | 收集 | 通过 | 失败 | 跳过 | 退出与证据 |
| --- | ---: | ---: | ---: | ---: | --- |
| `npm test` | 62 | 62 | 0 | 0 | 0 |
| `npm run type-check`、`npm run build` | — | — | — | — | 均为 0 |
| `npm run test:e2e` | 142 | 141 | 1 | 0 | 1，B1D-001。[HTML](../../../frontend/playwright-report/run-9kQFLb/index.html) · [JSON](../../../frontend/test-results/run-9kQFLb/report.json) |
| 常规定向 Habit 联合与 Settings | 15 | 14 | 1 | 0 | 1，B1D-001。[HTML](../../../frontend/playwright-report/run-XNtY0q/index.html) · [JSON](../../../frontend/test-results/run-XNtY0q/report.json) |
| 独立 Daily Brief 模拟 UI | 5 | 5 | 0 | 0 | 0。[HTML](../../../frontend/playwright-report/run-brief-131616/index.html) · [JSON](../../../frontend/test-results/run-brief-131616/report.json) |

新版矩阵的十组均退出 0，30 项全部执行通过，失败、跳过和重试后通过均为 0。均使用 Chromium 单 worker、隔离 v17 和真实同源 API。正式启动前，两个运行器都核验了引擎路径、schema、外键、完整性与测试标记 `0x4C4F4532`。组合命令及环境开关见 [E2E 测试手册](../../../frontend/docs/E2E_TESTING.md#当前-schema-的兼容与-f3-验收)。

| 分组 | 模式 | 收集 | 通过 | 失败 | 跳过 | 报告 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| 版本兼容 | legacy，快照 v3 | 7 | 7 | 0 | 0 | [HTML](../../../frontend/playwright-report/run-v14-359I0S/index.html) |
| 核心页面 | core | 3 | 3 | 0 | 0 | [HTML](../../../frontend/playwright-report/run-v14-yiwoIg/index.html) |
| 核心页面 | read | 1 | 1 | 0 | 0 | [HTML](../../../frontend/playwright-report/run-v14-4kYSPo/index.html) |
| 每日执行 | core | 4 | 4 | 0 | 0 | [HTML](../../../frontend/playwright-report/run-v14-Q6T22X/index.html) |
| 每日执行 | read | 1 | 1 | 0 | 0 | [HTML](../../../frontend/playwright-report/run-v14-qKMVKl/index.html) |
| 历史与回收站 | core | 6 | 6 | 0 | 0 | [HTML](../../../frontend/playwright-report/run-v14-m7uZxj/index.html) |
| 历史与回收站 | read | 1 | 1 | 0 | 0 | [HTML](../../../frontend/playwright-report/run-v14-UXlMQF/index.html) |
| 核心联合流程 | core | 5 | 5 | 0 | 0 | [HTML](../../../frontend/playwright-report/run-v14-a2TXcv/index.html) |
| 核心联合流程 | read | 1 | 1 | 0 | 0 | [HTML](../../../frontend/playwright-report/run-v14-DnHeAA/index.html) |
| D1 默认入口真实 406 | core，默认快照 v1 | 1 | 1 | 0 | 0 | [HTML](../../../frontend/playwright-report/run-v14-yhVnV1/index.html) |

常规全量中 7 个视觉用例分别生成 7 张候选图。候选等待人工审批，视觉基准比较次数为 0。

部分第一次并行启动在进入用例前发生 Vite 冷启动超时。预热等待使用独立于用例的启动预算，受影响分组在常规全量退出后串行复跑。独立 Daily Brief 使用同一用例文件和临时配置写入独占报告目录，保留原报告。运行日志、HTML 与 JSON 均为本地工件。

Windows 新建、复用的烟测和 v17 数据库记录见[首次启动](../../../frontend/.e2e/dev-recovery-02-evidence/recovery-02-smoke-6152-new.log)与[重启](../../../frontend/.e2e/dev-recovery-02-evidence/recovery-02-smoke-6152-reuse.log)。两个 E2E 夹具均拒绝把此开发库目录作为测试运行目录。两套回归执行期间该开发配置的数据库 SHA-256 保持一致。

## 接续点

- B1D-001 继续延期，常规命令当前因该用例退出 1。真实 API、历史冻结和新版跨午夜覆盖的结果见上表。历史 v9／B1-D 精确复跑仍缺匹配源码和依赖工件，v15 原环境本轮未执行。
- 变更限于启动器、测试设施、用例与文档。真实库 `backend/lifeos.db` 全程未打开、连接、迁移或写入。业务源码、迁移规则、Figma 与发布门禁处于开工时的状态。
- 分支 `feature/auth`、HEAD `e9c3764`、暂存区为空。本批结束时保留已有工作区改动。用户随后批准 [F-UI-01](F_UI_01.md) 实施。

## 修改文件

| 范围 | 文件 |
| --- | --- |
| Windows 开发启动和运行目录 | `backend/scripts/dev_isolated.py`、`frontend/isolated-vite.mjs`、`.gitignore`、`README.md` |
| 回归入口 | `frontend/package.json`、`frontend/playwright.config.ts`、`frontend/playwright.v14.config.ts` |
| 测试设施 | `frontend/tests/e2e/fixtures/` 内的 `run.mjs`、`database.py`、`b1d_database.py`、`v14_run.mjs`、`v14_database.py`、`warmup.ts` |
| 用例适配 | `frontend/tests/e2e/functional/settings.spec.ts`、`frontend/tests/e2e-v14/core-workflow.spec.ts`、`frontend/tests/ui/daily-brief.spec.ts` |
| 证据与接续 | `frontend/docs/E2E_TESTING.md`、`docs/context/PROJECT_STATUS.md`、桌面 UI 任务台账及本报告 |
