# Daily Brief 任务台账

[需求](REQUIREMENTS.md) · [设计](DESIGN.md)

## BRIEF-T001 第一轮静态 UI

- **审批**：2026-11-16 用户消息《LifeOS Daily Brief — 前端 UI 第一轮实施任务》明确确认布局、四条内容、交互和验收方式，并授权仅实施本轮 UI。
- **状态**：静态 UI 已验证；2026-11-16 用户反馈视觉基本通过。未开始后端、真实数据接入或上线；正式接入的单卡展开规则见 BRIEF-R007。
- **实现**：更新 [DashboardView](../../../frontend/src/views/DashboardView.vue) 的插入位置、[DailyBriefCard](../../../frontend/src/components/dashboard/DailyBriefCard.vue) 的卡片与本地状态、[SectionCard](../../../frontend/src/components/common/SectionCard.vue) 的可选副标题；四条模拟内容独立存放于 [dailyBriefMock.ts](../../../frontend/src/data/dailyBriefMock.ts)。
- **验证**：实施前在 Chromium 用 1440×900 查看实际总览旧版（1/1）。本轮 `npm test` 48/48、`npm run type-check`、`npm run build` 和 `node node_modules/@playwright/test/cli.js test -c playwright.daily-brief.config.ts` 5/5 均退出 0，无失败或跳过。专项覆盖三档布局、键盘折叠、正文独立展开、刷新复位、演示链接新标签页和既有任务完成率 40% → 60%。[配置](../../../frontend/playwright.daily-brief.config.ts) · [测试](../../../frontend/tests/ui/daily-brief.spec.ts) · [Chromium 报告](../../../frontend/playwright-report/daily-brief-ui/index.html)。
- **测试隔离**：专用回环 Vite，Playwright 拦截原有 API 和演示链接；未启动 FastAPI，未连接任何 SQLite，未联调第三方服务。未运行依赖真实后端的完整浏览器套件，未更新视觉基准。

| Chromium 视口 | 实际效果 | 截图 |
| --- | --- | --- |
| 1280×800 | 简报与习惯、计划位于首屏内；任务概览按要求下移。两列等宽，标题和来源可见。 | [1280×800](../../audits/assets/daily-brief-ui/daily-brief-1280x800.png) |
| 1440×900 | 主内容为 1120px，简报上下各留 20px，原有欢迎／统计位置保持。任务概览可在页面下方查看。 | [1440×900](../../audits/assets/daily-brief-ui/daily-brief-1440x900.png) |
| 1920×1080 | 主内容仍为 1120px，保持原有居中布局；四张卡片展开后内容自然向下，无横向溢出。 | [1920×1080](../../audits/assets/daily-brief-ui/daily-brief-1920x1080.png) |

截图保存默认两条状态的整页；尺寸标签指浏览器视口，整页 PNG 高度可能大于视口。展开状态的测量保存在 Chromium 报告中。

**原型接续边界**：原型任务未约定 API 或采集机制；后续接入可复用卡片结构，按新规则调整展开状态和数据来源。

## BRIEF-BE-T001 后端设计与数据源调研

- **授权证据**：2026-11-16 用户消息《LifeOS Daily Brief — 后端技术设计与数据源调研 T001》，仅批准调研、方案和上下文文档。此编号区别于已完成的静态 UI `BRIEF-T001`。
- **修订授权**：2026-11-16 用户消息《Daily Brief T001 设计修订：接入智谱 GLM 免费模型》确认内容分工、新闻非必需、GNews 免费档延迟、Windows 当日补跑、定时与手动各一次、独立认证 POST。只批准一次最小 GLM 测试及文档修订，模型采纳以测试通过为条件，后续实施批次未批准。
- **历史状态**：T001 设计完成，GLM 唯一请求超时，GNews 授权待核查。之后的实施见 T002。
- **证据**：[需求](REQUIREMENTS.md)、[官方资料与技术方案](DESIGN.md#brief-d004数据源与授权r004r008)、[测试设计](DESIGN.md#brief-d009验证与回归r004r008)。未调用 GNews、运行应用测试、安装依赖或配置 Windows 任务。
- **接续点**：由用户决定是否另行授权复测或继续保留未定模型；核对新闻授权，确认 POST 草案与开发批次后再实施。本轮不追加调用。

### GLM 连通性证据

2026-11-16，用项目虚拟环境 Python 标准库 HTTPS 向 [智谱官方端点文档所列地址](https://docs.bigmodel.cn/cn/guide/develop/http/introduction) 发起唯一一次测试，连接超时设置 8 秒，连接后读取超时设置 12 秒，关闭深度思考、非流式输出、上限 32 tokens。

| 检查 | 实际结果 |
| --- | --- |
| `GLM_API_KEY` 可读性 | 当前进程和测试子进程可读；Windows User 存在，Machine 不存在。 |
| 模型 ID | `glm-4.7-flash`（请求模型，未收到服务端确认）。 |
| HTTP 状态、耗时 | 未收到 HTTP 状态；12,121 毫秒后超时。 |
| 响应结构、模型文本 | 均未收到，无法验证。 |

结论：仅确认凭证可读取；连通性和认证尚未确认，GLM 不正式采纳，不回退到其他模型。

## BRIEF-BE-T002 后端实施批次

- **授权（2026-11-16）**：用户附件《LifeOS Daily Brief — 后端 T002 正式开发授权》批准 v7、采集服务、CLI、GET 与 POST（覆盖原计划的 T002～T004）。真实模型和新闻启用不在本批。
- **状态**：后端已实现并通过隔离自动化；默认无真实供方或正式素材。未读取、连接或迁移真实库；最后正式记录为 v5。前端、真实定时调度及供方启用等待新授权。
- **文件**：[迁移](../../../backend/app/db/migrations.py)、[模型](../../../backend/app/models/daily_brief.py)和模型注册、[采集服务](../../../backend/app/services/daily_brief.py)、[Provider](../../../backend/app/services/daily_brief_sources.py)、[CLI](../../../backend/scripts/collect_daily_brief.py)、[路由](../../../backend/app/routers/daily_brief.py)和路由注册、[Schema](../../../backend/app/schemas/daily_brief.py)、[简报测试](../../../backend/tests/test_daily_brief.py)、[迁移测试](../../../backend/tests/test_migrations.py)、[隔离运行器](../../../backend/tests/run_isolated.py)、幂等测试的版本断言，以及[正式契约](../../BACKEND_API_CONTRACT.md#daily-brief当日全局简报)。
- **验证**：从 backend 执行 `python -B -m tests.run_isolated tests.test_migrations tests.test_daily_brief`，39/39（迁移 24、简报 15）；`python -B -m tests.run_isolated`，162/162。最终退出码均为 0，失败和跳过均为 0。运行器核对临时文件实际路径、v7 和 `application_id=0x4C4F4532`；迁移夹具先建立 v5/v6 源结构。沙箱内 TestClient 首次回环调用未完成；获准运行回环后，修正了旧幂等用例写死 v6、新简报用例误索引 Origin 集合两处测试问题，才得到上述结果。
- **覆盖**：v5→v6→v7、v6→v7 的九／十张旧表 DDL、索引和记录、回滚、重跑、外键和完整性；认证、互斥、失败名额、重启租约、午夜、原子发布和三种 API 状态。没有运行前端 E2E 或真实供方；前端 E2E 夹具的 v6 断言应在后续获批联调时同步。

## BRIEF-FE-T003 前端正式接入

- **状态**为已验证，待 T004 联合验收。2026-11-16 用户附件《LifeOS Daily Brief — T003 前端接入正式开发》批准前端实现、独立 v7 Chromium 和真实 HTTP 核对。本批采用已确认的布局及单卡展开。
- [API 路径](../../../frontend/src/config/api.ts)与[现有请求层](../../../frontend/src/utils/apiClient.ts)接入 GET 和手动 POST。[整包校验](../../../frontend/src/utils/dailyBriefResponse.ts)、[组件状态](../../../frontend/src/composables/useDailyBrief.ts)、[简报 UI](../../../frontend/src/components/dashboard/DailyBriefCard.vue)和[本地笑话](../../../frontend/src/data/dailyBriefFallback.ts)实现三种状态及失败降级。运行时规则与安全核对见[设计](DESIGN.md#brief-d008前端接入隔离与安全)。
- [隔离夹具](../../../frontend/tests/e2e/fixtures/database.py)升级至 v7，通过 SQLite 文件头及 PRAGMA 核对版本和 `0x4C4F4532`。T002 Fake Provider 仅在[专项测试](../../../frontend/tests/e2e/functional/daily-brief.spec.ts)指定场景注入。原型前端测试适配单卡开合和正式响应，当前验证通过 v7 路径执行。
- Node 48/48、类型检查、构建、[Chromium 定向 13/13](../../../frontend/playwright-report/run-CKusCX/index.html)、[Chromium 全量 131/131](../../../frontend/playwright-report/run-BIz7BQ/index.html)均退出 0，失败和跳过均为 0。两轮测试库的文件头均确认 v7 和标记 `0x4C4F4532`。定向报告含 1280×800、1440×900、1920×1080 的 ready 和本地降级截图。全量视觉用例生成候选，基准未更新。
- 全量首跑在 Settings 读库辅助函数发现版本仍写死 v6。中止前 49 通过、7 失败，其余用例未执行，命令退出 1。将该版本断言同步为 v7，保留 Settings 原有业务断言，再使用新隔离库全量复跑。
- 同一 [Chromium 定向报告](../../../frontend/playwright-report/run-CKusCX/index.html)含真实 HTTP 验证。鉴权前 GET／POST 401，首次 GET 不采集。GET 200 三态、06:00 前 POST 200 pending、并发 POST 202 pending、成功 POST 200 ready、发布后重发返回相同简报。无供方时 POST 200 unavailable，已用手动名额维持不可申领。双账号返回相同内容，浏览器可加载真实 ready。未发现契约偏差。
- AI、GNews、正式知识素材、Windows 调度仍待后续批次授权。真实开发库最后正式验证为 v5，本轮未连接或迁移。T004 留待独立的产品验收和部署条件核对。

## T004 真实前后端联合验收

- **授权（2026-11-16）**：用户附件《LifeOS Daily Brief — T004 前后端联合验收》批准仅执行本地隔离验收、定向与全量回归、记录正式结论；不包含真实库迁移、外部供方启用、调度、部署或改动正式契约。
- **状态：本地隔离联合验收通过，T005-A 启动时用户已确认。** 真实 Vite／FastAPI 同源代理、Cookie 续期和撤销、GET 三态、手动 POST 与响应丢失后的 GET 核对、双账号共享及 Dashboard 三种桌面尺寸均通过。后端专项 15/15、全量 162/162、Node 48/48、类型检查、构建、Chromium 专项 13/13、补充联合 6/6、全量 131/131 均退出 0，最终无失败或跳过。
- **隔离及问题**：SQLite v7、标记 `0x4C4F4532`，完整性通过且外键违规 0。真实开发库前后大小和修改时间一致，未打开或迁移。首轮环境及探针失败保留并已复验，未发现新的 P0–P3 产品问题。T005／T006 未开始。
- **证据**：[本轮联合验收记录](../../audits/DAILY_BRIEF_JOINT_ACCEPTANCE_2026-11-16.md)。T002／T003 记录保留为历史证据。

## T005-A 内容来源选型（历史记录）

- **授权（2026-11-16）**：仅允许查阅官方资料和更新文档，不含真实供方调用、密钥读取、开发、素材导入、数据库迁移或定时任务。
- **交付**：[Provider 调研报告](PROVIDER_RESEARCH.md)，覆盖模型、新闻和知识素材，区分免费资格、授权、计费与实测待办。用户在 T005-B1 确认方案 B，采用百炼 Qwen 作为测试候选、首期关闭新闻，初始知识池计划 42 条。
- **证据**：查阅官方公开文档、价目和条款。本轮无产品测试或真实 API 验证；T004 的隔离结果仅作历史基线。

## T005-B1 Qwen 单次真实连通性验证

- **授权（2026-11-16）**：用户批准方案 B。首期关闭科技新闻；AI 只生成笑话和思考，知识池规划为 7 类共 42 条本地核准素材；目标采集时间为北京时间 06:00。仅授权本次连通性测试和记录，素材导入与自动调度留待后续。
- **结果**：当前进程和项目 Python 子进程均可读取 `DASHSCOPE_API_KEY`，只记录存在性。向百炼北京 DashScope OpenAI 兼容端点发送一次请求，指定 `qwen-flash-2025-07-28`，HTTP 200，返回模型 ID 一致，完整响应 **1,771 毫秒**，符合 10 秒预算。JSON 可解析，按现有 `GeneratedBatch` 验证两类各一条，`category`、`title`、`summary`、`content` 均通过校验。详见[供方验证记录](PROVIDER_RESEARCH.md#t005-b1-单次真实连通性验证)。
- **判定**：连通性、认证、模型、结构和单次耗时通过；单样本内容质量未达标。笑话轻松但笑点偏弱；思考篇幅合适但偏套话，缺少具体洞见。建议保留该模型候选，正式接入前由用户决定是否批准下一批，届时应先调整提示并以获批样本复核质量。

## 2026-11-17 方案 A 内容策略设计

- **当时审批范围**：只批准审查和文档。后续 B2 后端另获批准；真实调用、素材导入、真实库迁移和调度分别待授权。2026-11-16 的方案 B 和 B1 单次生成测试保留为历史证据，仅说明该次请求 HTTP 200、1,771 毫秒及生成样本的表现。
- **审查结果**：v7 明细分类唯一、发布条数门槛、后端按类别组织结果和前端重复分类校验阻止知识池模式。API 字段沿用，目标语义及新旧数据兼容见 [BRIEF-D010](DESIGN.md#brief-d010-方案-a-知识素材筛选)。本轮完成源码核对和文档设计，未运行产品测试。

## 后续批次（未授权）

| 顺序 | 预计变更 | 隔离验收 |
| --- | --- | --- |
| T005-B2 第一步：v8 和兼容读取 | `backend/app/db/migrations.py`、`backend/app/models/daily_brief.py`、`backend/tests/test_migrations.py` | v7→v8、v5→v8，逐字段核对已发布历史、顺序和保护触发器，验证注入故障回滚和启动版本检查。 |
| T005-B2 第二步：本地选材与排序适配 | `backend/app/services/daily_brief_sources.py`、`backend/app/services/daily_brief.py`、`backend/scripts/collect_daily_brief.py`、`backend/tests/test_daily_brief.py`、`backend/tests/test_daily_brief_sources.py`。沿用 API Schema 和路由。素材文件与审核记录单独交付。 | 先纯本地和 Fake 跑通，再用 HTTP stub 测限时、鉴权失败、脱敏、响应校验和离线发布；复测 CLI 和 POST 共享锁、UTC／上海日界、已发表不可改。 |
| T005-B3：前端适配（已验证） | `frontend/src/utils/dailyBriefResponse.ts`、卡片、隔离数据库夹具及 v8 检查、旧 Fake 引用和测试 | 2026-11-17 用户确认新旧兼容与验收口径并批准本批前端实施。[验证结果](#t005-b3-前端适配2026-11-17)。部署时先升级前端或同步升级。 |
| T005-C：内容与实测（已验证，待人工审阅） | 正式知识池、隔离验收测试及[实测记录](CONTENT_ACCEPTANCE.md) | 42 条、25 条可外发；真实 Qwen 1 次、734 ms，隔离 v8 实际发布；没有观察到组合改善。 |
| T006：调度 | [T006 调度实施台账](#t006-调度实施台账) | Runner 与 Windows 配置、隔离系统验收、正式启用分别授权。 |

## T005-B2 后端实施（2026-11-17）

- **已完成隔离验证。** 方案 A 新简报只发布 1–4 条原始核准知识，排除过去 7 个上海自然日已用素材；主题多样性为排序偏好。Qwen 仅返回 `selected_ids`，非法结果整批拒绝，合法短列表保留顺序并本地补足。没有素材返回 `insufficient_content`。
- **迁移证据**：v5→v6→v7→v8、v7→v8、重复执行和故障回滚均通过。v7 的 12 张表均保留：十张 v6 旧表的结构、索引和记录不变；主表和历史条目逐字段比对，历史条目的新增 ID 为 NULL。明细附加非唯一索引保留；检查完整性、外键及历史冻结触发器。
- **验证命令**：在 `backend/` 内通过项目虚拟环境运行现有 `tests.run_isolated`。本机 FastAPI 在虚拟环境、httpx 在已有系统 Python，命令仅在测试进程把系统站点目录追加至 `sys.path`，未安装依赖、未改环境变量或测试运行器：

```powershell
$run = "import runpy,sys,sysconfig; sys.path.append(sysconfig.get_path('purelib',scheme='nt',vars={'base':sys.base_prefix})); runpy.run_module('tests.run_isolated',run_name='__main__')"
& './.venv/Scripts/python.exe' -B -c $run tests.test_migrations
& './.venv/Scripts/python.exe' -B -c $run tests.test_daily_brief tests.test_daily_brief_sources
& './.venv/Scripts/python.exe' -B -c $run tests.test_migrations tests.test_daily_brief tests.test_daily_brief_sources
& './.venv/Scripts/python.exe' -B -c $run
```

- **结果**：迁移 25/25、Daily Brief 25/25（含 Qwen Mock HTTP 7 项、素材配置 2 项）、合并定向 50/50、后端全量 173/173。最终退出码均为 0，无失败或跳过；临时库 v8、标记 `0x4C4F4532`。首次系统解释器缺 FastAPI；沙箱内 TestClient 挂起，随后经批准用虚拟环境和已有测试依赖运行隔离测试。旧生成模式的发布断言按批准的新语义更新，旧混合简报的结构、内容和读取另用 v7 历史夹具验证。
- **实际文件**：[迁移](../../../backend/app/db/migrations.py)、[明细模型](../../../backend/app/models/daily_brief.py)、[采集服务](../../../backend/app/services/daily_brief.py)、[Provider](../../../backend/app/services/daily_brief_sources.py)、[CLI](../../../backend/scripts/collect_daily_brief.py)、[迁移测试](../../../backend/tests/test_migrations.py)、[API/采集测试](../../../backend/tests/test_daily_brief.py)、[Provider 测试](../../../backend/tests/test_daily_brief_sources.py)；本台账、[需求](REQUIREMENTS.md)、[设计](DESIGN.md)、[调研](PROVIDER_RESEARCH.md)、[API 契约](../../BACKEND_API_CONTRACT.md)、[状态](../../context/PROJECT_STATUS.md)、[路线图](../../context/DEVELOPMENT_ROADMAP.md)、[索引](../../context/CONTEXT_INDEX.md)。
- **续跑复验**：用户确认继续执行 B2。核对工作区后保留已实现的生产代码和正式契约，新增 [从配置到发布的 API 测试](../../../backend/tests/test_daily_brief.py)，用临时 JSON、实际配置入口、实际两个 Provider 和 Mock HTTP 验证排序、已核准原文写库、GET 不访问供方、未获外发许可素材仅在本地使用。重新执行上述最后两条命令：合并定向 51/51（迁移 25、Daily Brief 26），后端全量 174/174，均退出 0，失败和跳过均为 0。仍使用带标记的隔离 SQLite；实际修改仅为该测试、本台账及项目状态。
- **待办**：T005-B3 前端适配、T005-C 正式素材核验与真实 Qwen 排序验收、T006 调度均待授权。旧前端拒绝单条和重复分类，部署需先完成适配。源码要求 v8；真实库最后正式记录为 v5，本轮未连接或迁移。未执行前端测试或联合验收，未录入素材、调用外部 API 或启用调度。

## T005-B3 前端适配（2026-11-17）

- **审批**：用户消息《LifeOS Daily Brief — T005-B3 前端适配》确认 BRIEF-R004、BRIEF-R007 和 BRIEF-D010 的新旧兼容、单卡展示及验收范围，批准本批前端、隔离夹具、测试和上下文更新。T005-C、正式素材、真实 Qwen、迁移与调度不在本批。
- **实施**：[响应校验](../../../frontend/src/utils/dailyBriefResponse.ts)支持 1–4 条全知识及 2–4 条类别唯一的旧混合响应；[卡片](../../../frontend/src/components/dashboard/DailyBriefCard.vue)让单条正式简报占满宽度，仅在正文有新增内容时显示展开按钮。原 `useDailyBrief` 和请求类型可复用，无需修改。契约与后端 Schema 字段、HTTP 状态码保持一致。
- **测试文件**：[Node](../../../frontend/tests/workspace.test.mjs)覆盖新版 1–4 条、旧混合、排序及非法条目；[Daily Brief Chromium](../../../frontend/tests/e2e/functional/daily-brief.spec.ts)覆盖真实 v8 单条与四条发布、旧混合响应、三档宽度、键盘开合、原文链接、本地降级、会话、超时和仅 GET 核对。更新 [SQLite 夹具](../../../frontend/tests/e2e/fixtures/database.py)、[Settings 版本断言](../../../frontend/tests/e2e/functional/settings.spec.ts)和 [E2E 手册](../../../frontend/docs/E2E_TESTING.md)。
- **首轮记录**：受限环境未完成回环探测，停止后改用本机回环复跑。首次进入 Chromium 的专项 13 通过、2 失败、0 跳过，退出 1；新测试按标题文字计数时把折叠卡片的隐藏分类标签也计入。断言改为仅在可见卡片中计数，保留原卡片数量和折叠验证。真实 v8 单条及四条发布用例在该轮均通过。
- **定向复验**：`npm test` 51/51，`npm run type-check` 与 `npm run build` 均通过；`npm run test:e2e -- functional/daily-brief.spec.ts` [15/15](../../../frontend/playwright-report/run-E5bo8t/index.html)。以上命令退出 0，测试失败和跳过均为 0。报告含单条展示的 [1280×800](../../../frontend/playwright-report/run-E5bo8t/data/147bd581a7526f1a7be9ad77c0c9167ec1fc23c1.png)、[1440×900](../../../frontend/playwright-report/run-E5bo8t/data/e5c54d5b6bf20c23d20c8d324acea33e05c780ef.png)、[1920×1080](../../../frontend/playwright-report/run-E5bo8t/data/51439712b91aedfe70d18d3d577a156ba0cd83d5.png) 三档截图。
- **完整回归**：`npm run test:e2e` [133/133](../../../frontend/playwright-report/run-ZzsEl1/index.html)，失败 0、跳过 0，退出 0。7 项视觉用例只生成候选，未更新基准。`git diff --check` 退出 0，未跟踪的本批文件另查行尾空白。两轮各使用单独的临时 SQLite，文件头均为 v8、标记 `0x4C4F4532`。真实开发库未打开内容、连接或迁移，文件大小与修改时间不变。
- **接续与未验收项**：无已发现的 B3 阻塞。正式素材核验与导入、真实排序效果及延迟留在 T005-C，等待授权；T006 调度、真实库迁移和正式部署亦待独立授权。

## T005-C 正式知识素材与真实模型验收

- **审批和状态**：用户批准建立正式素材及隔离验收；允许少量真实 Qwen 调用，禁止改前端、契约、真实库、环境和定时任务。T005-C 已完成技术验收，待用户人工审阅样本和模型启用决策。调度另见 [T006 台账](#t006-调度实施台账)。
- **交付**：[核准 JSON](../../../backend/data/daily_brief/knowledge.zh-CN.json)、[常规专项](../../../backend/tests/test_daily_brief_content.py)、[显式真实试验入口](../../../backend/tests/daily_brief_content_live.py)、[内容验收、实际样本与证据](CONTENT_ACCEPTANCE.md)。其余是指定需求、设计、供方调研和上下文文档。生产代码保持原状。
- **证据**：42 条七类各 6，25 条可外发、17 条仅本地。真实 Qwen 1 次，HTTP 200，734 ms，外发 7 条，发布四条、不补足；本地 4 类，模型结果 3 类，不建议依据一次结果认定模型提升质量。测试库 v8、隔离标记、完整性和外键均通过；同日双账号 GET、重复 POST 与 SQL 行一致。
- **本轮命令**：在 `backend/` 使用本台账上方同一 `$run` 引导器，分别运行：

```powershell
& './.venv/Scripts/python.exe' -B -c $run tests.test_migrations tests.test_daily_brief tests.test_daily_brief_sources tests.test_daily_brief_content
& './.venv/Scripts/python.exe' -B -c $run
& './.venv/Scripts/python.exe' -B -c $run tests.daily_brief_content_live.LiveKnowledgeAcceptance.test_single_live_qwen_request_and_isolated_publish
```

- **结果**：合并专项 54/54、全量 177/177、显式真实验收 1/1，均退出 0、无失败或跳过。真实入口只在明确选择时运行，不纳入自动全量；不应为重复统计再次调用。

## T006 调度实施台账

目标：每天上海 06:00 触发同一个跨平台 Runner。依据 [BRIEF-R004–R009](REQUIREMENTS.md#正式功能需求) 与 [BRIEF-D011](DESIGN.md#brief-d011-自动调度)。

| 阶段 | 状态、依赖与预计文件 | 验收及停止条件 |
| --- | --- | --- |
| T006-A 审查和设计 | **已完成（仅设计）**，2026-11-17 用户仅批准源码、测试及官方文档审查和五份设计／上下文文档。 | 现有能力和缺口、运行契约、并发恢复、上海日界、Windows／云接入、日志与上线门禁均已记录。未执行采集、测试、Windows 注册或真实数据库操作。 |
| T006-B 通用 Runner | **已验证**；2026-11-17 用户确认 Runner 模式和部署运行决策，批准 B 批次，[实际影响与验证](#t006-b-实施证据)。 | 本地和 Mock 验证 JSON、退出码、错误脱敏、配置失败零申领、强制本地无外发、旧 CLI 与 GET／POST 兼容。固定时钟验证 06:00、午夜、不同 UTC 偏移和只补当天；隔离进程竞争、两类名额和租约恢复。未注册任务。 |
| T006-C Windows 配置与运维说明 | **已验证（配置和离线检查）**；2026-11-17 用户批准准备脚本、默认禁用、优先 S4U 且无密码兜底，实际调度留待 D。[实施证据](#t006-c-实施证据) | 五个 PowerShell 脚本、独立任务定义和[运维手册](SCHEDULER_RUNBOOK.md)已交付；未注册、启用或执行采集。 |
| T006-D 隔离 Windows 验收 | **已验收（D3 手动启动专项）**；一次实测五项均通过，专项关闭。 | 专用任务已禁用并保留。真实 06:00 触发、注销运行、关机后补跑及生产启用不在本轮范围。[D3 证据](#t006-d3-实际运行验收) |
| T006-E 正式启用与观察 | **待确认**；依赖 D、内容审阅、发布目标和账户批准，真实库如需升级则独立批准并完成 v5→v8 备份与迁移。预计改运维手册、台账及项目状态，不预设代码或 schema 变更。 | 核对任务与 Web 同一目标库、素材权限和日志，在获批环境观察至少一次 06:00 自动触发、GET 与任务日志一致且无重复发布；另检验漏跑证据或沿用相同配置的 D 结果。故障先停用任务并保留现场；不自动恢复或降级数据库。 |

B/D 数据库门禁：沿用 [现有隔离运行器](../../../backend/tests/run_isolated.py)，断言临时目标路径、v8、标记后才执行，运行后核对完整性和外键；正常用例使用 `tests.test_daily_brief`、`tests.test_daily_brief_sources`、`tests.test_daily_brief_content` 及新增 Runner 专项，再跑全量后端。既有服务测试覆盖定时与手动并发、租约恢复、午夜和入库回滚；历史通过不替代 B/D 的新增验证。A 阶段只做文档检查，不能据此认定部署完成。

### T006-B 实施证据

- [CLI](../../../backend/scripts/collect_daily_brief.py) 增加只读状态和环境检查、结构化退出结果、显式本地排序；保留旧命令。[服务](../../../backend/app/services/daily_brief.py)从原申领/完成事务返回诊断，Web 仍使用原读模型。[供方](../../../backend/app/services/daily_brief_sources.py)跳过本地模式的 Key 读取与 Ranker 装配，认证路由及 [BRIEF-R004–R009](REQUIREMENTS.md#正式功能需求) 行为保持原状。
- 新增 [Runner 专项](../../../backend/tests/test_daily_brief_runner.py)；[API 专项](../../../backend/tests/test_daily_brief.py)、[素材专项](../../../backend/tests/test_daily_brief_content.py)和[历史真实验收入口](../../../backend/tests/daily_brief_content_live.py)适配服务内部结果类型，保留原断言。本轮未调用真实验收入口。
- **2026-11-17 实际回归**：Python 3.11.9。Runner 新增 12 项，随专项 **48/48**；后端全量 **189/189**。两轮均退出 0，无失败或跳过。测试实际使用临时 SQLite v8、标记 `0x4C4F4532`，Runner 父、子进程核对实际文件路径，专项清理前核对完整性和外键。非项目工作目录的独立 Python 子进程成功发布；并发定时和手动进程安全跳过，未用名额保留。
- **复现命令**（在 `backend/`，复用本机虚拟环境和既有系统站点依赖，不安装依赖）：

```powershell
$run = "import runpy,sys,sysconfig; sys.path.extend(('tests',sysconfig.get_path('purelib',scheme='nt',vars={'base':sys.base_prefix}))); runpy.run_module('tests.run_isolated',run_name='__main__')"
& './.venv/Scripts/python.exe' -B -c $run tests.test_daily_brief_runner tests.test_daily_brief tests.test_daily_brief_sources tests.test_daily_brief_content tests.test_database_log_security
& './.venv/Scripts/python.exe' -B -c $run
```

- **过程与边界**：首轮故障注入在结构校验前就被拦截，改为校验后注入；已同步依赖私有结果类型的旧测试。沙箱内 API 测试停滞后用标准 Windows 会话运行受 SQLite 守卫保护的测试；专项需把 `tests` 加入搜索路径才能加载既有日志用例。进程环境只探测 `DASHSCOPE_API_KEY` 的存在性（存在），未输出或使用其值；未验证未来任务身份的继承行为。
- **后续**：Windows 11 用当前账户，允许未登录执行；上海 06:00，不唤醒（包括电池供电），本地排序，运行完即退出。按 JSONL 规划 30 天保留，实际收集和清理留待调度配置。云服务器继续复用 Runner。未注册任务、启动正式采集、连接或迁移真实开发库；T006-C 待独立授权。

### T006-C 实施证据

- 新增 [安装](../../../backend/scripts/windows/install_daily_brief_task.ps1)、[运行](../../../backend/scripts/windows/run_daily_brief_task.ps1)、[状态](../../../backend/scripts/windows/status_daily_brief_task.ps1)、[卸载](../../../backend/scripts/windows/uninstall_daily_brief_task.ps1) 与[公共配置／校验](../../../backend/scripts/windows/daily_brief_task_common.ps1)；绝对路径、默认禁用、当前用户 S4U、上海 06:00、错过可补跑、不唤醒、本地排序、15 分钟上限、每次一份 JSONL 与 30 天清理。核心 Runner、Service、API 和 schema 不变。
- **Windows PowerShell 5.1，离线专项 6 组通过，退出 0**：`powershell.exe -NoProfile -NonInteractive -File ./backend/tests/windows/check_daily_brief_task.ps1`。覆盖脚本语法、当前非提升账户和上海时区门槛、带空格及特殊字符路径、只读 v8／标记校验、默认 XML 预览、Windows 原生离线 XML 解析、模拟重复注册和卸载归属保护、脱敏退出码及 30 天清理、包装器保护真实库文件名。临时 SQLite 仅用于 PRAGMA 探针，未作为任务目标部署。
- **未验证**：当前沙箱的 Task Scheduler 服务连接返回 `E_ACCESSDENIED`；仅离线验证定义，未发起注册，无账户权限或密码策略变更。T006-D 获批后以标准 Windows 会话和独立持久 v8 库验证实际 S4U 登录、任务权限、补跑和日志。未接触真实开发库或执行采集，未调用 Qwen。

### T006-D 验收证据

2026-11-17。标准 Windows 会话可访问运行中的 Task Scheduler；当前账户未提权，时区 `China Standard Time`，项目 venv Python 3.11.9。仅尝试创建 `LifeOS-DailyBrief-T006D-TEST`，未改业务代码或系统配置。完整操作顺序及恢复门槛见[运维手册](SCHEDULER_RUNBOOK.md#t006-d-实际验收记录)。

| 项目 | 状态 | 本轮实际结果 |
| --- | --- | --- |
| 服务、时区、解释器 | PASS | 标准会话读取成功；注册前在根目录未发现测试名、T006-C 当前用户隔离名和已知正式名。 |
| 隔离 SQLite | PASS | 空库走迁移链到 v8；标记 `0x4C4F4532`；实际路径一致，完整性 `ok`，外键违规 0，前后简报/明细均 0。 |
| Windows 配置 | PASS（仅配置） | `TASK_VALIDATE_ONLY` 成功。拟注册定义为当前用户 S4U、最低权限、初始禁用、06:00 +08:00、补跑、不唤醒、IgnoreNew、PT15M、绝对动作路径及工作目录；未获得已注册定义。 |
| 临时任务注册 | FAIL | `RegisterTask` 的创建步骤返回 `0x80070005 E_ACCESSDENIED`；未提权、未传密码或切换登录模式。 |
| A 立即运行、B 重复运行 | BLOCKED | 任务未创建，Runner 未启动，无发布或退出码。 |
| C 实际运行日志 | BLOCKED | 无调度日志；另跑 PowerShell 离线检查 6 组通过，其中模拟文件验证 30 天清理及保留无关文件。 |
| D 每日和一次性触发 | BLOCKED | XML 通过校验；没有实际的下一次运行时间或自动触发。 |
| E 实际漏跑补偿、F 注销执行 | NOT TESTED | 配置中有 `StartWhenAvailable` 和 S4U；未模拟停机、未注销，不作实际行为结论。 |
| G 资源与电源 | PASS（配置与操作边界）；NOT TESTED（运行） | WakeToRun 关闭；未改电源、时区、账户设置；未验证实际 Runner 退出。 |
| 收尾 | PASS | 再次只读核对三项确切根任务名均不存在；没有残留任务，不需执行删除操作。 |

证据目录：`%LOCALAPPDATA%/LifeOS/T006D/T006D-20261117075406-51ed660e/`。保留 `sqlite-preflight.json`、`daily-task-planned.xml`、`register-result.json`、`postflight.json` 及隔离库 `daily-brief-isolated-v8.sqlite`。没有调度执行日志。未读取或连接真实开发库，未读取 API Key，未调用第三方服务。**不建议进入 T006-E。**

### T006-D2 管理员注册对照

- 前置证据：用户回报原账户 SID 一致，`SeBatchLogonRight` 命中，`SeDenyBatchLogonRight` 未命中。普通令牌下的注册拒绝原因尚未确认。
- 授权仅覆盖 `\LifeOS-DailyBrief-T006D-ADMIN-TEST` 的一次性创建，由用户以原账户手动打开管理员 PowerShell 执行独立交付的 `Register-LifeOS-T006D-AdminTest.ps1 -Register`。同一原用户 SID、S4U、最低权限、禁用、无触发器、禁止按需启动、空操作；同名即停止，出错保留 HRESULT，不切换登录方式或重试。
- **已验证（离线）**：PowerShell 5.1 和 7 的解析、非管理员入口保护、XML 安全设置、COM 注册参数静态检查通过。最终脚本含 `WakeToRun` 回读及 `false` 校验；未收到注册脚本的原生校验和定义回读 JSON，仅由删除前查询确认目标任务曾存在且处于 `Disabled`。
- **清理：PASS（用户手动验证）**。Codex 先前精确查询到禁用任务，删除时收到 `0x80070005` 并停止。用户随后在原账户的管理员 PowerShell 中确认 SID 匹配、管理员权限为 `True`，核验任务为 `Disabled` 后精确删除 `\LifeOS-DailyBrief-T006D-ADMIN-TEST`。删除后精确查询确认不存在，最终输出 `DELETE_VERIFIED`。本轮文档更新未重查或操作计划任务。
- 清理收尾完成。用户在 T006-D3 授权中补充确认：D2 管理员注册成功，原 SID、S4U 与最低运行级别通过。非提权注册被拒的具体原因仍未确认。

### T006-D3 实际运行验收

- **预检 PASS（2026-11-17）**：使用项目 venv，以只读方式检查原 T006-D 隔离库：`user_version=8`、`application_id=0x4C4F4532`、`integrity_check=ok`、外键违规 0、简报与明细均为 0 条、本地核准素材 42 条。PowerShell 5.1 和 7 的预检与非管理员入口保护已核验。
- **一次实际验收 PASS（2026-11-17，上海时间约 19:58）**。用户以原账户的管理员 PowerShell 一次手动执行 `Test-LifeOS-T006D3-Scheduler.ps1 -Run`；管理员令牌用于注册和启动测试，Runner 以原账户 S4U、`LeastPrivilege` 运行。Codex 只读复核落盘报告及两份 JSONL。

| 最终验收项 | 结果 | 实测证据 |
| --- | --- | --- |
| Scheduler 启动并发布 | PASS | 首次 `published`，`local` 排序，发布 4 条；现有本地模式不装配外部 Provider。 |
| 数据与素材一致 | PASS | 4 条均匹配核准素材的标题、摘要、正文、来源和链接。 |
| 同日重复运行 | PASS | `already_published`，新增 0 条；始终为 1 份简报、4 条明细，两张表完整记录指纹均为 `f5e9cae2d59d5665af03f12b4a7749fec46319fded9977fa8cab05cb0b46cdeb`。 |
| 日志、退出码、进程 | PASS | 两份独立 JSONL 与验收报告一致，两次退出码均为 0；Runner 耗时分别为 125 ms、47 ms，未发现验收范围内残留的 Python 或包装器进程。 |
| 收尾与隔离数据库 | PASS | `PASS_DISABLED_RETAINED`、任务状态 1、`Enabled=false`，未删除任务；v8 隔离标记正确，完整性 `ok`，外键违规 0。 |

报告及日志位于 `%LOCALAPPDATA%/LifeOS/T006D/T006D-20261117075406-51ed660e/T006D3-4180c4f4b25b4674ac28a0c4cb69a90b/` 下的 `scheduler-verification.json` 和 `LifeOS/Logs/DailyBrief/`。只进行一轮实测，不再重跑或开启排障批次。真实库、真实 06:00 触发、注销、关机补跑、生产启用和云部署均不在本轮范围。
