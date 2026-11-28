# Daily Brief 技术设计

方案 A 的目标架构和实施边界见 [BRIEF-D010](#brief-d010-方案-a-知识素材筛选)。D004–D009 保留 v7 实现、既有交互与原先供方评估的历史基线。

[需求](REQUIREMENTS.md) · [任务台账](TASKS.md)

## 静态原型基线

- **BRIEF-D001（R001／R003）**：沿用 Dashboard 的欢迎与统计区及工作区。复用 SectionCard 外壳、BaseBadge，以及现有字号、颜色和间距变量；内部等宽两列，摘要最多四行，正文展开后自然增高，不在卡片内滚动。沿用总览原有窄宽断点，验收范围为三档桌面。
- **BRIEF-D002（R002）**：静态数据置于 `frontend/src/data/dailyBriefMock.ts`，用稳定条目 ID 维护单卡展开与更多状态，组件卸载后重置。可选时间使用原值的日期和时间，演示链接只允许 HTTP(S)，在用户主动打开时导航。没有 Store 或网络请求。将来替换组件的数据来源与演示标识；真实加载、空内容、异常与更新语义须另行设计。
- **BRIEF-D003（R003）**：Chromium 启动现有 Vite，拦截原有总览和会话 API；未声明请求直接阻断。测试验证原有统计和任务快捷完成，以及简报的键盘、折叠、布局、链接和截图；无 FastAPI 或数据库依赖。

## BRIEF-D004：数据源与授权（R004、R008）

2026-11-16 核对公开官方文档。下表 A、B 保留原 T001 调研对比，未调用这些数据接口；原 Qwen Flash 推荐已撤下，不作为自动备援。修订后的 C 是产品方向，具体模型仍待验证。

| 方案 | 中文、内容、筛选和字段 | 额度、成本与限制 |
| --- | --- | --- |
| A：单一供应商 TianAPI | [目录](https://www.tianapi.com/openapilist.html)包含[科技](https://www.tianapi.com/apiview/10)、[人工智能](https://www.tianapi.com/apiview/22)、[互联网](https://www.tianapi.com/apiview/79)、[笑话](https://www.tianapi.com/apiview/25)和[励志古言](https://www.tianapi.com/apiview/186)等中文接口。按主题选接口，新闻接口依具体文档支持数量/关键词，使用 `ctime` 在本地筛日期，不依赖供方统一日期过滤；新闻可含标题、来源、链接、发布日期及可空描述，时间精度不一定到时分，无保证可用的正文。笑话、古言不是新闻，无原始链接或时间时为空。[科普知识](https://www.tianapi.com/apiview/108)为科普资讯，不当成已经核实的通识事实库。没有一次调用返回四类的统一接口。科技新闻接口明确仅限内部数据分析与机器学习、不得用于终端展示，排除作为展示源。 | 仅作候选测算：3–4 次/日（一个获准新闻接口加 2–3 个内容接口）；每多查一个新闻分类加一次。[会员定价](https://www.tianapi.com/vip.html)及对应接口页：对适用接口，普通账户最多申请 10 个、100 次/接口/日；科技新闻接口页列 3 QPS（免费）、20 QPS（¥29/月高级），具体以获准接口限制为准。免费可用时 ¥0，会员档 ¥29/月起。账号申请相应接口后用 Key。无已核实 SLA；新闻过时、分类相关性差及上游空结果须降级。 |
| B：GNews + TianAPI 内容接口 | GNews [Search](https://docs.gnews.io/endpoints/search-endpoint)可用 `lang=zh`、关键词及 UTC 的 `from/to`，用中文关键词覆盖科技、AI、互联网；[Top Headlines](https://docs.gnews.io/endpoints/top-headlines-endpoint)另支持 `technology` 分类。新闻[响应](https://docs.gnews.io/json-response)提供标题、原文链接、来源、UTC 发布时间、可能缺失的描述和正文。笑话、思考或已获授权的知识内容另取 TianAPI；中文标签不保证来源覆盖或质量。 | 预计 3–4 次/日，GNews 一次、TianAPI 两至三次。[GNews 定价](https://gnews.io/pricing)与 [FAQ](https://gnews.io/faq)：免费 100 次/日、每次至多 10 条、延迟 12 小时、近 30 天、正文截断，仅适合符合免费条款的开发；06:00 不能指望看到前夜 18:00 后的新闻。Essential €49.99/月、1,000 次/日、每次 25 条，索引后实时可用。账号控制台获取 Key；所列日配额不是每秒速率承诺；按 429 处理突发限制，套餐不保证新闻源覆盖或 06:00 送达。合条件的开发 €0 + ¥0；付费新闻 €49.99/月起，另加可能的内容接口费用及授权。 |
| C（首期方向）：GNews 免费档＋智谱 GLM 候选＋本地素材 | GNews 仅查 `tech_news`；拟用 GLM 批量生成 `joke` 和 `inspiration`；`knowledge` 只读取本地预先核准的事实池，没有合格素材就省略。 | 新闻和模型均可用且授权通过时，每次最多各 1 请求；正常共 2 请求/日，含手动最多 4 请求/日。免费档预算不含内容授权，不购买付费套餐。[GLM-4.7-Flash](https://docs.bigmodel.cn/cn/guide/models/free/glm-4.7-flash)列于官方免费模型文档，不承诺额度或服务可用性；唯一测试超时，模型选择待定。 |

**发布与留存门槛。** 接受 GNews 免费档约 12 小时延迟。启用前按 [GNews 服务条款](https://gnews.io/legal/terms-of-service)核查免费档用途及出版方对标题、摘要、链接、归属和长期留存的许可。只面向获准来源采集；如果无法把查询限制在获准范围，停用该新闻来源。只许可标题和链接时，只转载获准字段；摘要和正文仅用许可内容或独立原创主题说明，无法合规形成整卡就省略。禁止持久化或发布未经授权的字段；本轮未调用 GNews。TianAPI [服务协议](https://www.tianapi.com/article/1)及 [VIP 协议](https://www.tianapi.com/article/3)同样不代表上游版权授权。来源或条款变化应暂停该来源，不新增日常历史清理。

**Provider 边界。** [Provider 接口](../../../backend/app/services/daily_brief_sources.py)定义 AI、授权新闻、本地核准知识三个入口，API 与 CLI 共用配置入口。默认三者未启用；`ApprovedKnowledgePool` 支持读取已审核的本地条目，但本批未添加正式素材。Fake 只在测试中使用。将来 [GLM HTTP 适配器](https://docs.bigmodel.cn/cn/guide/develop/http/introduction)可集中配置模型与获批 HTTPS 地址，使用 `GLM_API_KEY`，不启用联网工具、不传用户信息或新闻正文。T002 没有实现或调用真实 GLM、GNews 适配器。

一次请求生成一个结构化 JSON 对象 `{"items":[...]}`，恰好包含 `joke`、`inspiration` 各一条，每条只允许 `category`、`title`、`summary`、`content`；后端补写 AI 来源标签、条目 ID 和顺序，原始链接及发布时间留空。后端独立校验响应封装、JSON、条目数量与类别、纯文本、非空和长度限制，拒绝额外字段、假来源和不合适内容。畸形、截断、空内容或任一条不合格使整次生成失败，两条都不入库；非模型来源仍独立校验，够 2 条方可发布。免费模型不通或限流时不自动改用其他供应商或付费模型。[本轮测试证据](TASKS.md#glm-连通性证据)

## BRIEF-D005：每日采集与重试（R004–R006）

下列为 T002 的历史设计基线。现行内容形态和 v8 校验见 [BRIEF-D010](#brief-d010-方案-a-知识素材筛选)；现行 CLI 行为与后续调度方案见 [BRIEF-D011](#brief-d011-自动调度)。

| 方案 | 行为与限制 |
| --- | --- |
| A. FastAPI Lifespan 内调度 | reload 或多 worker 会各启一份；重启和停机漏跑，需要额外持久化和补跑策略，采集随 HTTP 服务启动，当前不选。 |
| B. 独立 Python 定时任务 | 同一份一次性 CLI 可单独运行和重试，不依赖 Uvicorn。若用常驻 Python 循环，则仍需进程守护和错过触发的补跑；建议保留一次性 CLI，由外部管理调度。 |
| C. Windows 任务计划程序＋独立 CLI（推荐） | 专用任务在使用北京时间时区的 Windows 主机上以 06:00 触发；CLI 总是以服务端北京时间日期复核，同步验证调度时区，其他时区明确换算。使用 [StartWhenAvailable](https://learn.microsoft.com/en-us/windows/win32/api/taskschd/nf-taskschd-itasksettings-get_startwhenavailable) 补跑，配置 [IgnoreNew / WakeToRun](https://learn.microsoft.com/en-us/powershell/module/scheduledtasks/new-scheduledtasksettingsset?view=windowsserver2025-ps)；硬件与电源策略决定是否能唤醒，关机不能执行，错过日程不保证立即补跑。迁移部署后由 cron、systemd timer 或平台调度器按北京时间时区调用同一个 CLI。 |

1. Windows 定时命令和认证 POST 共用采集服务。以可信时钟取北京时间日期；06:00 前两者都不申领，只补跑当天。建议新闻窗口为前日 06:00 至本日 06:00（右端排除）；接受免费延迟，不扩大窗口或自动升级套餐。
2. 每日独立保留一个定时名额、一个手动名额，共最多两次；定时没跑时手动可先使用手动名额，不使用定时名额。若定时在手动执行中到达，不消耗定时名额；同日允许错过后补跑，且仍须检查已发布状态。短事务成功申领即扣掉对应名额，覆盖所有账号、进程、请求丢失和崩溃。有效租约、已用名额、未到时间、冷却或已发布均不启动新尝试。
3. 在事务外取来源。服务给 Provider 传递共同 10 秒预算；未来真实网络适配器必须按剩余预算限制连接、读取和总时限，不自动重试。限流冷却最多 1 小时。30 秒租约覆盖预算及事务余量；超期或跨日不能发布。未实现真实适配器，本次不声称验证了外部网络时限。
4. 只在合格内容为 2–4 条且类别不同的情况下原子发布，新闻非必需。顺序沿用科技、知识、趣味、思考，缺项顺延。失败只更新尝试状态，历史和已发布结果不变。未用名额可在同日按规则发起，已扣名额不因失败或断电返还。

[已实现的独立 CLI](../../../backend/scripts/collect_daily_brief.py)：从后端运行 `python -m scripts.collect_daily_brief --database <现有库路径> --trigger scheduled`，也可传 `manual`。只接受现有 v7 文件，不建库、不迁移；退出码 0 为 ready/pending，2 为 unavailable，1 为文件、版本或存储失败。未配置 Windows 任务。

## BRIEF-D006：SQLite v7 数据模型（R004、R005）

单表 JSON 便于一次存整个响应，但分类、序号去重和后期检索主要依赖应用校验。选主表＋明细：按日查询简单，条目身份稳定，约束可由 SQLite 强制；批量事务维持单份简报一致性。

| 表 | 建议字段与约束 |
| --- | --- |
| `daily_briefs` | UUID PK；北京时间日期唯一；时区固定；状态 `collecting / failed / published`；可空 `fetched_at/published_at`，及必填 UTC `created_at/updated_at`；协调字段 `scheduled_attempted_at`、`manual_attempted_at`（非空即名额已使用）、`attempt_id`、`lease_expires_at`、`retry_not_before`、`last_error_code`。 |
| `daily_brief_items` | UUID PK；`brief_id` 外键 `ON DELETE RESTRICT`；四种分类；`title/summary/content/source_name` 限长非空；`source_url/published_at` 可空，原发布时间须为有时区的精确时间；`display_order` 1–4；`created_at` 必填 UTC；唯一 `(brief_id,category)` 与 `(brief_id,display_order)`。 |

`BEGIN IMMEDIATE` 短事务内联动检查日期、发布状态、冷却、有效租约及本触发来源的名额，成功时同时扣名额并写入租约和 `attempt_id`。过期只释放互斥权，不退回名额；仅未用的另一来源可以重新申领。发布或记录失败前再次验证日期、所有者和租约，跨午夜或失去所有权即丢弃候选。发布事务写入整批明细再标记发布，异常回滚明细而不退回此前登记的名额。未发布行不出现在历史读取；无覆盖、删除、定期清理或 `user_id`。

[迁移器](../../../backend/app/db/migrations.py)已注册 v7，仅新增两表、约束及数据库触发器。发布触发器要求连续 2–4 条且 AI 相伴，发布后主表和明细不可更改、删除或替换。两表已能持久化名额、执行所有权和冷却，不增加辅助表。隔离验证 v6→v7 十张表、v5→v6→v7 九张旧表逐表保留。T002 时应用启动要求 v7；真实库最后正式记录为 v5，本轮未连接，迁移与备份、恢复另行批准。

## BRIEF-D007：API 建议契约（R004–R006）

**已实现**：`GET /api/daily-brief` 使用 `CurrentUser` 和 [正式契约](../../BACKEND_API_CONTRACT.md#daily-brief当日全局简报)。按服务器北京时间日期只读、不触发供方、不写简报表；禁缓存。切换 Dashboard 工作日期不改变简报。

| 状态 | 响应 |
| --- | --- |
| `200 ready` | 只返回当天整份正式简报，`fetched_at` 为 UTC ISO 8601，`items` 按顺序共 2–4 条。 |
| `200 pending` | 当天未发布且 06:00 前，或当天正在有效租约内采集；`fetched_at: null`，`items: []`。 |
| `200 unavailable` | 06:00 后无结果、任务失败或租约过期；`fetched_at: null`，`items: []`。不暴露上游错误。 |
| `401` / `500` | 认证失败用现有 401；存储未能读取等真实服务异常沿用受控 500，前端局部降级，不以 200 掩盖。 |

成功响应（原创占位，并非真实供方内容）：

```json
{
  "brief_date": "2026-11-16",
  "fetched_at": "2026-11-15T22:01:30Z",
  "published_at": "2026-11-15T22:01:31Z",
  "server_time": "2026-11-15T22:02:00Z",
  "timezone": "Asia/Shanghai",
  "status": "ready",
  "manual_retry_available": false,
  "unavailable_reason": null,
  "items": [
    {
      "id": "11000000-0000-4000-8000-000000000001",
      "category": "joke",
      "title": "程序员的菜单",
      "summary": "今天吃什么？",
      "content": "这件事直到饭点才通过了需求评审。",
      "source_name": "LifeOS 示例",
      "source_url": null,
      "published_at": null,
      "display_order": 1
    },
    {
      "id": "11000000-0000-4000-8000-000000000002",
      "category": "inspiration",
      "title": "给明天留个起点",
      "summary": "收工前写下下一步。",
      "content": "把下一步写成一件五分钟就能开始做的小事。",
      "source_name": "LifeOS 示例",
      "source_url": null,
      "published_at": null,
      "display_order": 2
    }
  ]
}
```

**手动采集：`POST /api/daily-brief/retry`。** 复用 `CurrentUser` 的 Bearer 认证；请求携带 Origin 时验证允许列表。不接受日期、账号、来源或模型参数；同步执行业务，不依赖 FastAPI 后台任务。客户端断线不返还已扣名额。与 GET 同结构；`manual_retry_available` 是响应时提示，服务端申领时重新检查。

| POST 结果 | HTTP 与响应 |
| --- | --- |
| 已有简报，或本次发布成功 | `200 ready`。直接返回既有或新简报；已发布时不发上游请求。 |
| 已有执行在进行，或尚未到 06:00 | 前者 `202 pending`，后者 `200 pending`，均不启动、不扣名额。202 表示已有执行，不代表重复请求被排队。 |
| 内容不足、模型或上游失败、名额已用、处于冷却 | `200 unavailable`；空条目、采集/发布时间为 null，固定 `unavailable_reason` 和 `manual_retry_available`，不透传上游错误。 |
| 认证、请求或存储错误 | `401` 未认证；`403` 不可信 Origin；`422` 无效正文；`500` 存储故障。沿用受控错误响应。 |

重复点击和网络重发既不能绕过手动名额，也不能启动与现有尝试并行的采集；名额按触发来源区分，不绑定用户。后端不因重复点击重放上游调用；分页、轮询和外部队列均不在本期。

**历史（后续）**：模型支持按日查询。拟评估独立 `GET /api/daily-brief/{date}`；日期严格为实际日历日期，不合法或未来日期 `422`，过去日期无正式结果 `404`，成功返回原日正式数据。目前不注册路由、不开发历史页面。

## BRIEF-D008：前端接入、隔离与安全（R006–R008）

- [DailyBriefCard](../../../frontend/src/components/dashboard/DailyBriefCard.vue)使用 [useDailyBrief](../../../frontend/src/composables/useDailyBrief.ts) 的组件级状态，挂载关系仍由 [DashboardView](../../../frontend/src/views/DashboardView.vue) 提供。正式数据与 [本地笑话](../../../frontend/src/data/dailyBriefFallback.ts) 分开，原 [四条演示内容](../../../frontend/src/data/dailyBriefMock.ts) 用于原型测试。
- [API Client](../../../frontend/src/utils/apiClient.ts) 统一发送 `GET /api/daily-brief` 与不带正文的 `POST /api/daily-brief/retry`。首次进入及「刷新简报」发 GET。服务端提示可申领时，用户可点击「重新采集」。标签页内采集在途只允许一笔，按钮同步禁用。POST 可先续期，遇 Bearer 挑战可完成续期，提交本身不会重发。待认领、待发布、名额用完、冷却及结果未知分别展示提示。结果未知后只允许用户先用 GET 核对。请求代次防止卸载、换号和旧请求的结果覆盖当前页面。
- 在渲染前整包检查响应结构、状态分支、`manual_retry_available` 布尔值、严格 ISO 日期与时间、可信 `server_time` 的上海日是否等于 `brief_date`，以及 UTC 采集时间是否落在当天且不晚于响应时刻；不依赖设备时间判定服务器日期。拒绝重复 ID/分类/序号、未知枚举、非连续顺序、空或超长文本、假时间和非法 URL。历史接口实现后应按显式查询日期校验。不保留跨日旧数据：通过响应的 `server_time` 与本地单调时钟的经过时间估算北京时间日界，恢复可见时复核。已知跨过服务端日期后转本地降级并等待手动重新读取或重新打开页面；不自动发起请求。
- [响应适配器](../../../frontend/src/utils/dailyBriefResponse.ts) 检查 GET 仅接收 200，POST 的 202 仅用于 pending。ready 必须有 2–4 条，序号从 1 连续，按序展示；校验 UUID、四类枚举、可空来源字段及 160／400／4000／100 字符上限。无效字段使整包降级。非 ready 条目必须为空，采集与发布时间为 null。
- 保持原布局和键盘操作，正式结果替换「演示数据」文案，降级只显示本地笑话。接入时用单个 `expandedItemId`；打开新条目关闭上一条，隐藏更多条目或换批时清理不可见的展开状态。时间有值才格式化为北京时间。外部字符串只用文本插值；链接经解析，仅允许合法 HTTP(S) 外部主机，无用户信息、环回、本地或私有 IP 字面量，优先 HTTPS，发布时核对来源域。新标签页使用 `noopener noreferrer`；后端不跟随内容链接，不请求用户可指定的 URL。
- 后端只对固定的获批供方地址出站，限制请求时长、响应体长度和文本大小；可先评估 Python 标准库的 HTTPS 客户端（生产依赖目前未列 HTTPX），不必引入常驻调度器。Key 由后端任务进程的环境变量或现有安全配置注入，仅服务端可读，不进入版本库、浏览器、命令示例或日志。日志只含供方、阶段、脱敏错误类别、请求或执行 ID；防止查询参数中的 Key 经 URL、异常链、重定向和原始响应泄漏。

## BRIEF-D009：验证与回归（R004–R008）

| 层 | 验收范围（实际结果见任务台账） |
| --- | --- |
| 数据源适配 | Fake 覆盖不可用、冷却、空结果、畸形 JSON、成对验证及异常链脱敏。真实 HTTP 超时、上游响应封装与新闻授权留在单独启用批次。 |
| 任务与存储 | 隔离 SQLite 验证定时与 POST 并发、不同账号重复 POST、手动先执行、不返还失败名额、租约过期和午夜截止；注入事务故障验证零残留明细及已发布简报不变。迁移验证旧表、外键、唯一性、重复和回滚。 |
| API | 认证、Origin、无日期参数、双账号全局读取和配额、GET 无上游或简报写入、POST 防重和各状态、no-store、错误脱敏、按日期查询存储。 |
| 前端 | 隔离库 E2E 验证成功、空、坏数据、失败回退、区分 GET 与显式 POST、连续点击、202 或响应丢失后无自动重发；保留单卡开合、浏览器原文链接和总览回归。 |

## BRIEF-D010 方案 A 知识素材筛选

2026-11-17 用户确认。此前方案 B 由模型生成笑话和思考，再补本地知识。方案 A 的新简报只发布本地核准知识，Qwen 只提供顺序建议。浏览器缺数据时显示的本地笑话仍按 R007 处理。

| 位置 | v7 实现基线 | 方案 A 实现 |
| --- | --- | --- |
| [来源与服务](../../../backend/app/services/daily_brief_sources.py)、[发布](../../../backend/app/services/daily_brief.py) | `AIContentProvider.generate` 接收日期，`GeneratedBatch` 要求一对生成条目。`ApprovedKnowledgePool` 按日期只取一条，服务用分类作字典键，再按固定类别顺序写入。 | 用候选池和排序 Provider 组合。服务按稳定素材 ID 去重，用有序列表发布。一份新简报可含多条 `knowledge`。旧形状通过预置 v7 历史后迁移测试。前端隔离夹具使用测试素材和进程内排序 Fake。 |
| [模型](../../../backend/app/models/daily_brief.py)、[迁移](../../../backend/app/db/migrations.py) | v7 的 `(brief_id, category)` 阻止同篇多条知识。发布触发器要求 2–4 个连续位置，并拒绝恰好一条 `joke` 或 `inspiration`。它允许两者都缺席，但单靠 `knowledge` 既过不了数量门槛，也过不了分类唯一约束。 | 采用 v8 显式迁移。新知识简报按素材 ID 和位置去重，允许 1–4 条。历史仍沿用四种 API 分类和既有保护。 |
| [响应模型](../../../backend/app/schemas/daily_brief.py)、[路由](../../../backend/app/routers/daily_brief.py) | `items` 是列表，四种分类枚举包含 `knowledge`。模型和路由没有写死必须返回笑话或思考。 | 保持响应字段、类型、分类枚举、GET 与 POST 路由及状态码。只新增内部排序输入和 ID 输出校验。正式契约的 ready 数量与重复类别语义在 B2 更新，零条继续用 `insufficient_content`。 |
| [前端校验](../../../frontend/src/utils/dailyBriefResponse.ts)、[卡片](../../../frontend/src/components/dashboard/DailyBriefCard.vue) | 卡片用 UUID 做 key、展开状态和 DOM ID，没要求两个固定类别。响应校验要求 2–4 条且分类不能重复。 | 接受 1–4 条全 `knowledge`；旧混合简报保留原 2–4 条及类别唯一校验。继续验证 UUID、顺序、文本、链接与时间。单条正式简报占满网格，多条布局和错误占位沿用。旧前端会拒绝部分新响应，发布前先更新前端或同步上线。 |

### 候选、排序和降级

1. **读取核准集。** 本地版本化素材保留 `material_id`、七类主题之一、标题、核准摘要、正文、来源、来源链接、核验日期、许可。原文发布时间单独记录，未知时用空值。ID 按素材长期稳定，修订不会重用其他素材 ID 或改写已发布正文。校验唯一性、核准状态、来源和许可。使用服务端配置路径 `DAILY_BRIEF_KNOWLEDGE_PATH` 指向本地 UTF-8 JSON 数组，素材需显式标记 `approved: true`；只有另行标记 `allow_provider_processing: true` 的素材能送给排序服务。T005-C 交付 [正式素材文件](../../../backend/data/daily_brief/knowledge.zh-CN.json)，仍由现有路径配置显式选择，不改默认行为或环境。JSON 字段为 `id`，落库称为 `material_id`；`license` 记用途，实际外发仍严格检查 `allow_provider_processing`。七类主题只用于选材；发布 wire `category` 仍为 `knowledge`。
2. **过滤近期重复。** 服务申领成功后用短读事务查当前北京时间日期前 7 个完整自然日的已发布素材 ID，排除这些素材。固定窗口含 D-7，不含 D-8；超过 7 个北京时间自然日可再次选用。历史 v7 条目缺少稳定 ID，保持空值并跳过，不按标题猜测匹配。排除后只有一条则可发布一条，零条则不可用。通过现有北京时间日界、租约与原子提交检查保护跨日和并发。
3. **生成候选与本地顺序。** 本地目标为 4 条，有多少合格素材就发布多少（最多 4 条）。优先使用近期较少出现的主题及历史使用次数较少的素材，按北京时间日期与稳定素材 ID 打破平局；轮转主题，使每个可用主题先贡献一条，再取同主题第二条。取前 12 条作为候选上限。无历史、相同历史与同一素材集的结果均可重现。历史过滤处理近期相同素材，近期主题频次帮助避免题材重复。本地发布也使用这份有序候选，补足时优先未出现的主题。
4. **请求 Qwen。** 仅在候选至少有 2 条、模型配置有效且素材可获准送第三方处理时请求一次。仅发送候选 ID、标题、正文和主题，要求按知识价值、趣味性、实用性和主题多样性排序。近期重复与频次在后端预选中处理，不传展示历史。返回仅 `{"selected_ids":["素材ID1","素材ID2"]}`，数组顺序即排名。无需发送 API 条目 UUID、账号数据或来源字段。固定获批 HTTPS 端点，`DASHSCOPE_API_KEY` 仅后端可见，关闭思考，不启用工具，不自动重试。现有总预算 10 秒内预留本地处理时间，网络使用剩余时限并限制响应大小。HTTP 在数据库事务外执行。无法向供方发送候选时直接走本地顺序。
5. **校验再发布。** 严格检查 JSON 对象、唯一字段 `selected_ids`、字符串类型、同一候选集合、最多 4 条且无重复。保留任何合法结果的模型顺序；空列表采用本地顺序，合法短列表由本地规则优先补入尚未出现的主题，补至 4 条或可用数。主题多样性只是排序偏好，只有一个主题或模型结果偏向一个主题时仍可发布。发布仅按 ID 取回本地核准字段并写出快照，而非存储模型原始响应。
6. **统一降级。** 超时、401/403、429、5xx、畸形 JSON、未知或重复 ID、超上限、额外字段都令本次停止模型调用并按本地顺序发布。认证失败只记录脱敏错误，当前尝试不再请求，运维可关闭模型配置直到凭证修复。选择器故障不引入采集全局冷却，不阻止足量的本地结果。没有合格素材时才返回 `unavailable/insufficient_content`；数据写入失败仍走受控存储错误。一次定时、一次手动的全局名额，以及 GET 只读仍按 D005–D007。

### v8 迁移与历史兼容

- 给 `daily_brief_items` 添加可空 `material_id`，新方案写入稳定素材 ID。保留条目 UUID，保留 `(brief_id, display_order)` 唯一、1–4 序号、原分类枚举、文本检查及 `ON DELETE RESTRICT`。将分类唯一约束换成 `(brief_id, material_id)` 唯一，由 SQLite 允许历史行的 `NULL`。约束非空素材 ID 只能对应 `knowledge`，且不得为空白。
- 保留旧版迁移及 v7 的结构验证。接入 v8 时按版本校验表列、唯一约束和触发器。SQLite 不能直接移除表内 UNIQUE，需在现有 `BEGIN IMMEDIATE` 事务内停用相关触发器、以 v8 定义重建明细表、显式按原列复制全部条目（新列填 `NULL`），再原子替换并重建触发器。保持外键开启，迁移验证检查完整字段、索引、外键、冻结保护和数据校验；成功后提交版本号。失败回滚旧结构及旧数据。已发布主表、条目 ID、正文、类别、来源、时间与顺序保持原样。
- v8 新发布只接受 1–4 条连续顺序的 `knowledge`，每条必须有稳定素材 ID。唯一约束只在同一简报内生效，其他日期可以复用该 ID。旧版已发布行无需重新发布，保留全部已发布更新、删除、替换及条目写入保护，不回填历史素材 ID。GET 继续原样读取，历史 HTTP 查询仍待定。
- 隔离部署先验证 v7→v8，也验证从当前已知真实库版本对应的临时 v5 向上升级。应用启动要求 v8；B3 的 Chromium 夹具迁移独立临时库至 v8，并在启动前校验文件头和 PRAGMA 标记。正式迁移需要另行授权、停写及验证备份。旧应用仍要求 v7，回退要配套迁移前备份或专用副本。

### T005-B3 前端响应与展示

- API 无版本字段。全 `knowledge` 的 `ready` 接受 1–4 条；含任一旧分类时沿用 2–4 条且分类唯一的旧校验。两种形状均检查必填字段、条目 UUID 唯一、连续位置、文本长度、来源、外链和时间，按 `display_order` 展示。已发表旧数据无需转换；没有新增历史查询入口。
- 单条正式简报使用满宽单列和自然高度。摘要等于正文时直接显示全文；有额外正文时保留原有单卡开合。多条继续默认两条，额外条目折叠。`useDailyBrief` 和 API 类型沿用原实现，状态与行为保持不变：手动采集才发 POST，提交结果未知需主动 GET 核对，异常只展示标注的本地笑话。

### T005-C 内容验收

[实际发布与许可记录](CONTENT_ACCEPTANCE.md)记录 42 条的来源和逐条授权、相同输入下本地与真实模型排序的对照、Mock 降级、隔离 v8 持久化与 API。一次实测未改善主题覆盖，不改变现有排序规则；是否启用真实 AI 及调度由下一步人工审阅。

### 隔离验收

| 层 | 必测用例 |
| --- | --- |
| 选材与排序 | 冻结时间证明 7 个上海日只读已发布历史；历史空素材 ID 跳过；相同输入顺序稳定；候选上限和主题覆盖；模型排序保留；合法单 ID 补足；零、一、二和四条；单主题、撤销审核、重复本地 ID。不向模型发送无许可素材。 |
| Provider | 用 Fake、可控时钟或 HTTP stub 验证 10 秒计时、每次最多一调用、401/403/429/5xx、非法 JSON、超限/重复/未知 ID、注入额外字段、主题单一，以及所有故障仍可用本地发布。 |
| 数据库 | 临时 v7 预置已发布旧简报，v8 后逐字段对比；拒绝重复素材、混合形状、断号、第五条和已发布内容变更，旧条目仍可读。验证 v5 升级链、回滚、外键及 `integrity_check`。 |
| API 与浏览器 | 两账号共享结果；POST 与 CLI 不并行写，发布后不重采；GET 零写入、零出站；旧混合简报和新 1–4 条知识能展示；保留本地笑话、单卡开合、安全链接、手动按钮、会话保护及 `no-store`。 |

## BRIEF-D011 自动调度

覆盖 BRIEF-R004–R006、R008、R009。T006-A 已完成设计，T006-B 实施记录见[统一 Runner](#t006-b-统一-runner)；[分阶段台账](TASKS.md#t006-调度实施台账)记录审批及验收边界。

### T006-A 审查基线

| 核对项 | 已有能力／缺口 |
| --- | --- |
| 独立入口 | [现有 CLI](../../../backend/scripts/collect_daily_brief.py)从 `backend/` 执行 `python -B -m scripts.collect_daily_brief --database <已迁移库> --trigger scheduled`，也支持 `manual`。显式解析既有文件，通过 SQLite URI `mode=rw` 防止误建，再调用 `require_current_schema` 检查 v8 及结构；不启动 FastAPI、不自动迁移。它用显式路径，不继承 Web 的 `DATABASE_URL` 作为任务目标；部署时须保证两者指向同一个文件。 |
| 调用链 | CLI → 共用 Engine 和 Session → `get_brief_providers()` → [DailyBriefService.collect()](../../../backend/app/services/daily_brief.py)。认证 [POST](../../../backend/app/routers/daily_brief.py) 走同一服务的手动名额。GET 只读，不加载供方或申领；Uvicorn reload、多 worker、FastAPI 重启均不是调度触发器。无需第二个采集实现、常驻线程或文件锁。 |
| 诊断 | 现有 CLI 写日期、API 状态和原因；`0` 为 ready/pending，`1` 为已捕获的文件、迁移、SQLAlchemy 或校验错误，`2` 为 unavailable，也与参数错误重叠。最终 API 状态不能说明本次是否实际申领或发布，也没有排序路径、发布条数、耗时、运行关联 ID。素材池缺少配置时可能消耗名额后失败；没有已验证的 Windows 定时触发、独立任务日志或后台账户权限证据。 |
| 配置 | [供方工厂](../../../backend/app/services/daily_brief_sources.py)读取 `DAILY_BRIEF_KNOWLEDGE_PATH`；素材文件路径相对当前工作目录或由部署方传绝对路径。配置了素材路径且任务环境可读取 `DASHSCOPE_API_KEY` 时才装配 Qwen；缺 Key 可纯本地发布。一轮内容对照未观察到 Qwen 提升主题覆盖，建议首轮明确使用本地排序。 |

### 时间、互斥和恢复

- UTC 感知时钟是输入，服务将其转换为北京时间业务日期。当前 `SHANGHAI` 实现用固定 UTC+08:00 表示现代北京时间，接口标为 `Asia/Shanghai`；不取 Windows 或服务器系统默认时区。数据库保存北京时间业务日期，执行、尝试、租约、发布等时间戳用 UTC（SQLite 内为无偏移 UTC，API 序列化为带时区时间）。Runner 日志同样用 UTC 时间与独立的北京时间日期。
- 上海 `[06:00, 次日 00:00)` 可申领。调度器只触发一次性命令，不传触发日；错过 06:00 后，仅按实际申领时刻尝试当天。同日 06:00 前补触发无操作；跨日不补过去，不支持日期参数。申领和发布均重查时间，午夜前申领但午夜后完成不能发布前一天。
- 申领以短 `BEGIN IMMEDIATE` 事务串行处理。同一上海日全局唯一；实际字段 `scheduled_attempted_at`、`manual_attempted_at` 分别在事务提交后消耗一次名额，手动可先执行。已有发布、当来源名额已用、租约有效、未到 06:00 或存在冷却均不申领。定时与手动、两个 CLI 或多个 Web worker 都遵守同一数据库规则；抢不到租约时不耗名额、不访问供方、不排队。
- 申领生成 `attempt_id` 和 30 秒租约，取材和最多约 10 秒排序预算在事务外执行。完成用第二个短事务核对日期、状态、尝试 ID 和租约，原子落明细与发布状态。过期或被新尝试接替的旧进程不得迟到写入；写入失败回滚明细。数据库约束与触发器保护已发布历史，不做清理或覆盖。
- 崩溃后租约自然到期，释放阻塞，不会返还已用名额。若定时名额已扣，当天只有尚未使用的手动名额可恢复（经认证 POST）；反之亦然。若定时撞上手动租约且没有实际申领，待租约结束后可通过获授权的 Runner 再触发当天定时名额。若两个名额用完或已跨日，停止并等下一天；不清表、不改名额、不配置盲重试。

### T006-B 统一 Runner

从 `backend/` 使用同一模块；尖括号路径需替换为已批准的 v8 文件。示例仅为操作说明，T006-B 不对真实库执行：

```text
python -B -m scripts.collect_daily_brief --database "<v8 数据库文件>" --check
python -B -m scripts.collect_daily_brief --database "<v8 数据库文件>" --status
python -B -m scripts.collect_daily_brief --database "<v8 数据库文件>" --trigger scheduled --format json --ranking local
```

- 旧调用仅传 `--database` 和可选 `--trigger` 时保留原供方装配、文本日志及退出码 0/1/2。使用 `--format json`、`--ranking`、`--check` 或 `--status` 会启用新版 JSON Lines；采集默认 `scheduled` 和 `local`。显式 `--ranking configured` 才按任务进程环境选择 Qwen，缺 Key 时用本地。首期定时配置明确传 `local`，不会读取 Key 或构造 Ranker；调用既有本地选材、七天去重、分类轮换及发布校验。
- 数据库参数始终显式；相对库路径按调用目录解析，自动化建议使用绝对库路径。通过 SQLite URI 打开已存在的文件，采集用 `mode=rw`，查询和检查用 `mode=ro`，均先校验现有 v8，不创建或迁移。不同工作目录调用模块时需让项目 `backend/` 在 Python 模块搜索路径中。新版相对素材路径以 `backend/` 为基准；旧 CLI 与 Web 的相对素材路径仍按各自的工作目录解析。
- `--check` 检查 v8 结构及本地素材文件是否存在、可读且非空，`ranker_enabled` 只表示按当前进程的环境是否装配 Ranker；不验证 Key 有效性、文件中每条素材是否合格或任务账户是否具备写权限，也不调用供方。新版采集在申领前完成相同检查。可读但零合格素材属于实际尝试。 `--status` 不加载供方，不使用名额，仅返回当前 `status`、`unavailable_reason`、`item_count`、`manual_retry_available`。
- 每次运行向 stdout 输出一行 JSON：`schema_version=1`、`event_id`、`brief_date`、`timezone`、`action`、`trigger_source`、`started_at`、`finished_at`、`duration_ms`、`outcome`、`sorting_mode`（`none|local|qwen|qwen_then_local`）、`published_item_count`（本次新发布条数）、`failure_category`。时间戳为 UTC，耗时用单调时钟；出错且未取得申领结果时，日期是启动时的上海日。业务结果来自申领和发布事务，不由前后 GET 推断；HTTP 仍返回既有读模型。

| JSON 模式退出码 | 运维含义 |
| --- | --- |
| 0 | `published`（含 Qwen 失败后本地成功）、`check_ok`、`status`，或安全跳过：`before_window`、`already_published`、`lease_busy`、`slot_used`、`cooldown`。 |
| 2 | 参数错误；保留 argparse 的使用说明。语法错误不承诺 JSON。 |
| 3 | `configuration_error`：目标缺失、数据库版本/结构不匹配或素材配置不可读。 |
| 4 | 实际已申领但未发布：`unavailable`、`attempt_expired`、`date_changed` 或 `attempt_superseded`。 |
| 5 | `database_error`：数据库操作或事务失败。 |
| 6 | `unexpected_error`：未预期内部失败。 |

- 诊断使用受控分类，例如 `provider_timeout`、`provider_http_429`、`provider_invalid_selection`。结构化日志不包含 Key、请求头、第三方错误原文、正文、SQL 参数或堆栈；保留现有数据库参数隐藏设置。先看 JSON 结果、任务历史和 `--status`。Runner 不创建或清理日志文件；30 天保留由后续 Windows 或云端日志接收端配置。

### Windows 11 任务配置

T006-C 已交付 [Windows 运维手册](SCHEDULER_RUNBOOK.md)和仓库脚本，任务未注册。Windows 层只负责预检、触发和结果日志，不增加 Python 入口或采集逻辑。

| 项目 | 已实现配置与待验证项 |
| --- | --- |
| 执行与工作目录 | 动作使用绝对 PowerShell、项目 venv、包装器和数据库路径，工作目录固定为 `backend/`。包装器调用 `--trigger scheduled --format json --ranking local`；不依赖 PATH、交互 shell 或 FastAPI。安装预览和运行前均要求显式隔离库路径，校验版本 8 和标记 `0x4C4F4532`，拒绝真实库、链接目标或网络盘。[ExecAction](https://learn.microsoft.com/en-us/windows/win32/taskschd/execaction) |
| 日触发 | 只接受 Windows `China Standard Time`；不符即停止。下一次 06:00 使用带 `+08:00` 的 `StartBoundary`，之后每天一次；实际任务的下次运行时间由 T006-D 确认。[StartBoundary](https://learn.microsoft.com/en-us/windows/win32/taskschd/trigger-startboundary) |
| 补跑、唤醒及多实例 | `StartWhenAvailable`、`IgnoreNew`、15 分钟上限，无自动重试、不要求网络，不主动唤醒。设备已运行时允许电池供电，不补写过去日期。Windows 漏跑补触发可能在队列中延迟；行为由 T006-D 验证。[补跑](https://learn.microsoft.com/en-us/windows/win32/taskschd/tasksettings-startwhenavailable) |
| 账户、未登录及 Key | 当前用户 SID、`S4U`、`LeastPrivilege`，不给密码登录兜底。S4U 不访问网络或加密文件；必须在 T006-D 验证实际注销后的账户权限。包装器强制本地模式，子进程移除 Qwen Key 及外部数据库 URL，显式注入项目素材路径。[登录类型](https://learn.microsoft.com/en-us/windows/win32/taskschd/principal-logontype) |
| 日志 | 当前账户的 `%LOCALAPPDATA%/LifeOS/Logs/DailyBrief/`；每次运行保留原有单行 JSON 或受控故障记录。每次写入后清理超过 30 天的自有命名日志。包装器错误码与 Runner 保持区分，见[日志与诊断](SCHEDULER_RUNBOOK.md#日志及诊断)。 |

### 云部署迁移

复用同一个 Python 命令及退出码。单台 Linux 主机建议 [systemd timer](https://www.freedesktop.org/software/systemd/man/latest/systemd.timer.html)：`OnCalendar=*-*-* 06:00:00 Asia/Shanghai`、`Persistent=true`；部署时用 [systemd 日历表达式](https://www.freedesktop.org/software/systemd/man/latest/systemd.time.html)检查本地版本下的下次触发。也可用支持显式时区的 Cron 或云调度器，未提供补触发能力时由部署层保证可观测性，Runner 仍只处理当天。云环境注入素材路径、数据库绝对路径及可选密钥，输出交给 journald 或平台日志。SQLite 阶段只在服务和 Runner 都能访问同一受控本地文件的部署节点写入，不使用各实例独立副本或跨主机共享盘冒充同一数据库；多节点写入另行评估。

### 上线前决策

后台任务身份、批处理登录、触发和实际日志落地由 T006-D 验证。当前源码 v8；真实开发库最后正式记录 v5，本轮未接触。隔离安装脚本不用于真实目标；迁移和正式启用仍需独立授权。
