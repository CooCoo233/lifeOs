# Daily Brief T005-A：内容来源选型与技术调研

官方资料查询日期为 **2026-11-16**。以下对比和 B1 记录保留当时的选型、预算与生成测试。2026-11-17 用户确认新的内容策略方案 A：本地知识为唯一来源，Qwen 仅排序。它与下方历史预算表的「A 完全免费」是不同决策。排序请求的成本、效果与延迟尚未实测，实施方案见 [BRIEF-D010](DESIGN.md#brief-d010-方案-a-知识素材筛选)。

证据标记：**官**＝官方资料确认；**未**＝官方未明确或账户条件未核实；**测**＝须在授权后实际验证；**批**＝需用户确认。官方资料确认提供 API，不等于确认本项目可用、有服务承诺或可永久使用。

**推荐：方案 B。** 主模型选阿里云百炼中国内地北京区 `qwen-flash-2025-07-28`，只生成中文 `joke`、`inspiration`。新闻本期默认关闭；需要补充科技内容时，优先审核 NASA 等第一方发布的事实与原文链接。GNews 仅保留为授权明确后的中文新闻检索候选。`knowledge` 从本地人工核准的事实池轮换。GLM 不排除；DeepSeek 仅作为另行批准的备选，不自动切换。

## AI 模型对比

模型和额度按表中精确 API ID、地域和产品比较，不把消费版免费聊天、活动赠金、其他地域、旧型号或合作应用额度算作当前开放平台的长期免费额度。

| 平台与 API 模型 ID | 额度、实名、计费条件 | 请求限制、上下文与延迟 | JSON 与 SDK | 中文与稳定性判断 |
| --- | --- | --- | --- | --- |
| 智谱开放平台 `glm-4.7-flash` | **官**：官方列入免费模型。**未**：长期免费承诺、账户专属免费并发、每日配额、是否要实名或充值才获得本模型的当前资格；不套用付费型号或体验权益。 | **官**：上下文 200K，最大输出 128K；平台权益与并发相关。**未**：该账户准确 RPM、TPM、日限额和端到端延迟。 | **官**：支持结构化输出，官方有 OpenAI 兼容用法；**测**：禁用思考后具体 JSON 行为。 | **测**：中文笑话和启发内容。T001 唯一历史尝试 12.121 秒超时、未收到 HTTP 状态；不能判断密钥无效或模型下线。本轮未重试。 |
| 阿里云百炼北京 `qwen-flash-2025-07-28` | **官**：所选快照按量收费，无此型号免费额度；短输入档每百万输入 ¥0.15、输出 ¥1.50。内地账号开通需依百炼开通及实名规则；**未**：实际账户余额、开通和扣费条件。 | **官**：北京此快照 60 RPM、100 万 TPM；上下文 100 万，最大输入 997,952，最大输出 32,768。**未**：独立日限额、LifeOS 端到端延迟。勿使用 `qwen-flash` 别名的限流值评估此快照。 | **官**：OpenAI 兼容；非思考 JSON Object，提示词要求明确提及 JSON。不能把 JSON Object 当严格 Schema。 | **测**：中文自然度、笑话重复和 10 秒内完成率。快照便于复验，但不保证永久供给；阿里云状态页仅辅助观察。 |
| DeepSeek 官方 `deepseek-flash` | **官**：充值或赠送余额结算；不按长期免费预算。缓存未命中每百万输入 ¥1／¥2、输出 ¥4／¥8（空闲／高峰）；北京时间 06:00 在空闲段，人工尝试可能在高峰。**未**：账户实名及赠送资格。 | **官**：1M 上下文、最大输出 384K，公开并发 2,500，不能换算成 RPM／TPM 或日额度。文档的保活不是延迟承诺。页面版本标 V4.1 Flash，更新日志记载已升级至 1017；对外 ID 不变。 | **官**：OpenAI 兼容，支持 JSON Output；需明确提示 JSON 并设合适上限；须显式关闭默认思考，不启用工具。 | **测**：中文质量和实测时限；官方状态页可查事故，别名可能随服务升级而改变输出。 |
| 硅基流动国内服务 `Qwen/Qwen3.5-4B` | **官**：官方 Cube Agent 文档确认 ID，且写明该应用中的免费使用；平台免费模型需实名认证。**未**：普通国内 API Key 下此 ID 是否免费、充值门槛、按量单价。不能将 Cube Agent 免费资格套用到 LifeOS。 | **官**：平台按模型、账户等级限制，拥堵时可能调整。**未**：该 ID 对普通账户的 RPM／TPM、日额度、部署实际输入／输出上限和延迟。 | **官**：OpenAI 风格兼容接口；平台提供 JSON Object／Schema，实际支持依模型。**未／测**：该 ID 的具体模式和结果。 | **测**：4B 一次写两类中文内容的质量、重复率和可用性。免费资格和实测均无证据，暂不作主备。 |
| 腾讯云 TokenHub 广州 `hy4-flash` | **官**：按量每百万输入 ¥0.50、输出 ¥2。产品页列新用户体验 100 万 token；通用体验包细则未列该型号，不能按可续、已获或长期免费的额度预算。**未**：该账户实名、领取、充值和扣费条件。 | **官**：1024K 窗口、最大输入 960K、最大输出 64K。**未**：此型号普通按量账户的 RPM／TPM、日配额和端到端延迟。 | **官**：OpenAI Chat Completions 兼容，混元指南有 JSON Schema 示例。**测**：示例用 `hy4`，`hy4-flash` 及非思考组合需验证。 | **测**：中文风格、端到端稳定性和重复率。比主选多一个账户和维护面，作为额外候选。 |

### 隐私、使用边界与稳定性

| 服务 | 输入、输出和训练 | 个人项目及后续商业使用 |
| --- | --- | --- |
| 智谱 | **官**：受平台用户协议和隐私政策约束。**未**：该免费端点的留存期限、是否可逐账户关闭训练或优化用途；不能承诺零留存、不训练。 | **官**：有开放平台服务与使用限制。**未／批**：免费型号的具体商用资格与下游输出发布范围；上线前以账号协议核对。 |
| 阿里云百炼 | **官**：账号服务及数据处理按百炼协议执行。**未**：本项目具体产品、地域和配置下的训练、保留、删除承诺；不能套用体验应用或其它产品声明。 | **官**：有内地按量 API；**批**：开通时核对实际协议、输出发布与商用范围，不能保证生成内容不侵犯第三方权利。 |
| DeepSeek | **官**：开放平台专用隐私政策第七节说明，除另有书面约定，输入和输出经安全处理、去标识化后可能用于训练优化。 | **官**：开放平台条款适用，输出受合规及第三方权益约束。**批**：备选启用前确认接受该数据条件。 |
| 硅基流动 | **官**：平台隐私政策及数据安全说明适用。**未**：普通 API、特定模型部署和账户下的输入输出留存以及不用于训练承诺；不以企业方案覆盖免费账户。 | **官**：有服务协议。**未**：具体免费权益、下游发布和商业使用许可及模型相关条款，启用前分别确认。 |
| 腾讯云 TokenHub | **官**：服务条款 §2.17 承诺不将输入用于腾讯云自身模型等的训练和改进；不外推至输出、不保证零留存，也不适用外部供应商。 | **官**：平台服务条款适用；**批**：核对个人账户开通与下游输出发布的合规条件。 |

只提交固定模板和任务所需的非个人参数；不上传用户档案、业务数据、Cookie、新闻或其他受保护材料。统一按 10 秒采集预算测试，不能用厂商模型基准、状态页、首 token 延迟或 T001 的单次超时替代本机整包 P95。预期各候选都能生成中文文本；没有证据给笑话、思考内容或稳定性排实测名次。若主模型中断，沿用现有失败／本地笑话降级，不临时启用其他供应商。

### 月度模型费用

假设每次 **2,000 输入 + 1,000 输出 token**，一次生成两类，不启用思考、联网或附加工具。正常 31 次＝6.2 万输入／3.1 万输出；含 9 次人工补采预算为 40 次；按每日最多两次实际采集，31 天上限 62 次。按缓存未命中估算；厂商实际账单、最低充值、余额和税费是不同概念。

| 模型 | 31 次 | 40 次 | 62 次 |
| --- | ---: | ---: | ---: |
| GLM | ¥0（有免费资格时） | 同左，额度待验证 | 同左，无付费自动兜底 |
| 百炼 Qwen | ¥0.0558 | ¥0.0720 | ¥0.1116 |
| DeepSeek | ¥0.186–0.372 | ¥0.240–0.480 | ¥0.372–0.744 |
| 硅基流动 | 普通 API 资格与单价未确认；若确实免费则 ¥0 | 若付费，费用＝调用次数 ×（0.002 × 输入百万单价 + 0.001 × 输出百万单价） | 核价前不纳入长期预算 |
| 腾讯云 TokenHub | ¥0.093 | ¥0.120 | ¥0.186 |

**官方证据**：智谱[模型](https://docs.bigmodel.cn/cn/guide/models/free/glm-4.7-flash)、[结构化输出](https://docs.bigmodel.cn/cn/guide/capabilities/struct-output)、[HTTP／SDK](https://docs.bigmodel.cn/cn/guide/develop/http/introduction)、[权益](https://docs.bigmodel.cn/cn/guide/platform/equity-explain)、[用户协议](https://docs.bigmodel.cn/cn/terms/user-agreement)、[隐私](https://docs.bigmodel.cn/cn/terms/privacy-policy)；百炼[型号与限流](https://help.aliyun.com/zh/model-studio/qwen-flash)、[价格](https://help.aliyun.com/zh/model-studio/model-pricing)、[免费额度](https://help.aliyun.com/zh/model-studio/new-free-quota)、[结构化输出](https://help.aliyun.com/zh/model-studio/qwen-structured-output)、[协议](https://help.aliyun.com/zh/model-studio/related-agreements)、[云服务状态](https://status.aliyun.com/)；DeepSeek [模型价格](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)、[更新日志](https://api-docs.deepseek.com/zh-cn/updates/)、[限流](https://api-docs.deepseek.com/zh-cn/quick_start/rate_limit/)、[JSON](https://api-docs.deepseek.com/zh-cn/guides/json_mode/)、[状态](https://status.deepseek.com/)、[开放平台协议](https://cdn.deepseek.com/policies/zh-CN/deepseek-open-platform-terms-of-service.html)、[开放平台隐私](https://cdn.deepseek.com/policies/zh-CN/deepseek-open-platform-privacy-policy.html)；硅基流动[应用模型目录](https://docs.siliconflow.cn/docs/usercases/use-siliconcloud-in-cube-agent)、[实名](https://docs.siliconflow.cn/docs/userguide/faqs/authentication)、[限流](https://docs.siliconflow.cn/docs/userguide/faqs/rate-limit-and-upgradation)、[Chat API](https://docs.siliconflow.cn/docs/api/chat-completions-post)、[JSON](https://docs.siliconflow.cn/docs/userguide/guides/json-mode)、[条款](https://docs.siliconflow.cn/docs/legals/terms-of-service)、[隐私](https://docs.siliconflow.cn/docs/legals/privacy-policy)。
补充官方证据：百炼[开通和实名认证](https://help.aliyun.com/zh/model-studio/faq-about-alibaba-cloud-model-studio)；腾讯云 TokenHub [广州价格和体验额度](https://cloud.tencent.com/product/tokenhub)、[混元调用指南](https://cloud.tencent.com/document/product/1823/132252)、[免费包活动细则](https://cloud.tencent.com/document/product/1823/130053)、[服务条款](https://cloud.tencent.com/document/product/301/129852)。

## 新闻数据源与版权

| 来源 | 额度、价格和更新 | 中文、覆盖和字段 | 可用性与取舍 |
| --- | --- | --- | --- |
| GNews | **官**：Free 100 次／日、每次最多 10 条、12 小时延迟、可查近 30 天。Essential €49.99／月、1,000 次／日、实时索引，历史可查至 2020 年；暂无独立 RPM 保证。 | **官**：`zh`，搜索支持关键词、时间区间，头条有 technology 分类；标题、描述、原文 URL、来源、发布时间；**测**：中文 AI／互联网覆盖、缺字段和重复率。 | 免费额度足够：日常 1 次，最多 2 次；免费和 Essential 不具备 Business／Enterprise 的 99.95% SLA。429 按上游规则和已有冷却处理。**不启用**，发布许可待核。 |
| NewsAPI | **官**：Developer 100 次／日，延迟 24 小时、可查近 1 个月；只准开发测试。Business $449／月、25 万次／月，实时可检索、可查至 5 年，无 SLA；限流错误可识别，未将月配额解释成 RPM。 | **官**：Everything 文档支持 `zh`，可用时间和关键词；头条支持 technology；有标题、简介、URL、来源、时间，正文是截断片段。**测**：中文来源覆盖。 | 免费档不允许内部生产或 staging，付费也不解决第三方转载。**不选**。 |
| The Guardian Open Platform | **官**：Developer 非商业 500 次／日、1 次／秒；商用单独询价。**未**：可检索延迟和免费 SLA。 | **官**：技术板块、检索词、按日期；标题、原文链接、发布时间、来源，另有可选 `trailText`。主要是英文单一出版方，不能代替多站中文资讯。 | **官**：免费额度足够但开发许可最多保留 24 小时，且限制自动化、改写和 AI 使用。**不选**。 |
| NASA 官方 RSS／站点（第一方备选） | **官**：公开 RSS 目录；无订阅价格。**未**：固定更新延迟、API 式配额、RPM 或 SLA。 | 科学、空间工程、航天技术；不是综合 AI 或互联网新闻站，主要英文。候选只使用可核实的标题或自拟标题、机构、链接、原始时间；简介、发布时间及许可按条目校验。**测**：目标栏目元数据和网络可用性。 | **推荐作为之后的科技快讯白名单候选**，先人工选题。无权利证据、无新内容或授权有疑义，直接省略；不默认嵌图或复制文章。 |

以下逐项区分 **API 功能、平台授权和出版方授权**。表中「待确认」即不进入采集与发布白名单；可以访问或查询旧记录不能作为本地长期留存许可。

| 来源 | 标题展示 | 原摘要展示 | 原文链接展示 | 自制摘要或翻译 | 本地长期保存 | 历史简报 |
| --- | --- | --- | --- | --- | --- | --- |
| GNews | 待确认出版方授权 | 待确认；不复制正文或摘要 | 单独核对条款与出版方；未确认前不入正式历史 | 待确认出版方与方式；不把新闻给 AI | 平台普通终止可按 §3.3 继续用；违规终止要删除。出版方授权及本项目留存仍待确认 | 待确认；没有适用于此项目全部字段的无条件长期归档授权 |
| NewsAPI | 待确认权利；免费档不发布 | 待确认权利；不得未经许可再发受保护材料 | 待确认具体发布方式，免费档仍不适用 | 不推定付费产生改写授权；待确认 | 待确认；可按日查询历史并不授予永久保存权 | 待确认；本期不选 |
| Guardian | 注册站点的受限许可；须链原文 | API 返回的有权内容须原样且遵守条件 | 可按条款链原文，不能挪用标题链其他内容 | 开发者条款禁止改编、翻译、AI 合成 | **不允许**；OP Content 24 小时内重新请求替换或删除 | **不符合**本项目永久历史 |
| NASA 第一方 | 逐条确认 NASA 原创及权利声明；不明时仅用核实事实自拟标题 | 第三方、特标材料待确认，本期不复制 | **官**：通常可链接 NASA 网页，不暗示背书 | 只用核实事实自行写中文；若拟译原有表达需逐条确认 | 只存明确允许长存的事实卡及来源元数据；不缓存原文、图标、未知权利材料 | 可作已核准事实卡；不能将全部 RSS 内容整体视作开放授权 |

| 来源 | 个人非商业 | 署名 | 免费与付费区别 | 终端展示／再分发风险 |
| --- | --- | --- | --- | --- |
| GNews | **官**：Free 允许非商业用途；出版方权利仍适用 | 不得误认来源；API 署名通常非强制，套餐另有规定除外；出版方署名另核 | 商业检索需有效付费；既有免费数据不自动转为商用，买套餐不取得第三方权利 | 禁止为了竞争、再分发或绕配额而系统性建库；违约停用与历史长期存储可能冲突。仅标题加链接也须逐字段核实。 |
| NewsAPI | **官**：个人开发测试可；真正个人内部运行也不能用 Developer | 不移除版权和来源声明；第三方额外要求另核 | 付费可解除运行环境限制，不授转载权 | 对受保护内容不准擅自复制或再发布；终端字段授权待确认。 |
| Guardian | **官**：注册站点可按开发者条件非商业展示 | 保持要求的来源、链接、品牌及适用的广告和测量条件 | 商业条件需单独签约，不能推定放宽期限 | 仅注册站点、终端个人非商业；不适合当前简报、归档和自动处理。 |
| NASA 第一方 | 通常可用明确开放的机构资料，留意第三方、隐私、地域和特定限制 | 署名 NASA，保留资料来源；标志、肖像和背书另受限制 | 无聚合套餐授权可依赖；看具体资料 | 不复制第三方材料；不能暗示 NASA 背书。遇到新闻稿版权标识、协议冲突或保存期限不清则跳过。 |

**上线条件**：若用户坚持中文聚合新闻，先取得字段级书面确认（免费／付费、原字段或自行摘要、登录用户展示、留存期限、历史检索、署名、终止与撤稿）。同时对出版方核对授权。需要下架或限期删除且无法与项目的历史保留原则兼容时，不采集该来源。普通 GET 不接触供方；不因新闻不足而用 AI 补数。

**官方证据**：GNews [价格](https://gnews.io/pricing)、[条款 §3、§5–8](https://gnews.io/legal/terms-of-service)、[搜索](https://docs.gnews.io/endpoints/search-endpoint)、[头条](https://docs.gnews.io/endpoints/top-headlines-endpoint)、[错误与限流](https://docs.gnews.io/error-handling)；NewsAPI [价格](https://newsapi.org/pricing)、[条款](https://newsapi.org/terms)、[Everything](https://newsapi.org/docs/endpoints/everything)、[Top Headlines](https://newsapi.org/docs/endpoints/top-headlines)、[错误](https://newsapi.org/docs/errors)；Guardian [准入和配额](https://open-platform.theguardian.com/access/)、[查询文档](https://open-platform.theguardian.com/documentation/search)、[条款 §4–8](https://www.theguardian.com/open-platform/terms-and-conditions)；NASA [RSS 目录](https://www.nasa.gov/rss-feeds/)、[品牌中心（链接、署名及限制）](https://www.nasa.gov/nasa-brand-center/)、[科研信息复用](https://sti.nasa.gov/disclaimers/)。

## 每日知识素材池

| 来源 | 事实、中文与审核成本 | 保存、改写、署名和衍生作品 | 访问限制和建议 |
| --- | --- | --- | --- |
| Wikidata | 结构化、中文标签覆盖不一；不是事实的最终来源，逐条检查引文与版本。 | **官**：主命名空间结构化数据为 CC0，允许保存、改写、个人／商业使用，不强制署名或相同许可。外部引文、媒体及其他命名空间另查；LifeOS 仍保留原始事实来源。 | 公共查询服务有限流与超时，过载返回 429；只作离线审核线索，不每天在线抽取。 |
| Wikipedia | 中文阅读成本低，条目可变、质量有差异，首选追溯机构原始资料。 | **官**：通常按 Wikimedia 文本 CC BY-SA 4.0，确认页面例外；允许保存和改写，但复制、翻译或分发改编文本需署名、标记改动、附许可并按兼容的相同方式共享；媒体逐文件。 | Wikimedia API 有独立限流及 UA 要求；手工引用独立核实的事实，避免复制表达。 |
| 中国公共机构（先核 CNIPA 等机构原页和许可声明） | 中文权威、语境准确；适合历史、地理、计算机与公共知识，需要区分公文、统计与署名作品。 | **官**：机构声明的范围和条件各自不同；公开浏览不等于复制、改写、建库或商用许可。政府门户中第三方内容尤其需要核对。缺明示许可时只做核实线索，不录原文卡片。 | 没有统一 API 或限流；对明确开放的数据逐项记录来源和权利依据。 |
| NASA／USGS | 第一方科学、地理、天文权威，主要英文；核对事实后独立写中文。 | **官**：NASA 科研信息指南、USGS 版权说明各有范围及第三方例外。可选有明确公有领域／开放依据的材料，保留机构信用，不迁入图像、标志或特标内容；商业前确认相应范围。 | 站点／数据集配额因接口而异；本地预先审核，不设置运行时依赖。 |
| OpenStax 开放教材 | 经教材编辑，适合数学和科学，中文需人工改写或校对。 | **官**：当前许可说明有 CC BY-NC-SA；旧版或具体书目可能标其他许可，以使用的具体书、版次和版权页为准并保留证据。允许范围内须署名、标变更、相同方式共享；NC 内容不能进入商用素材池。 | 无运行时 API 需求。只采用明确版次和许可的事实资料；首期优先选更宽松来源。 |

**许可要点**：[CC0](https://creativecommons.org/publicdomain/zero/1.0/) 不附署名/相同许可义务（仍可能有其他权利）；[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 允许商业与改写，须署名、链接许可并标变化；[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 另要求共享改编时使用相同或兼容许可；[CC BY-NC-SA](https://creativecommons.org/licenses/by-nc-sa/4.0/) 再加非商业限制。自己核实和表达事实与改写他人有版权的表达需分清。

建议首批 **42 条**，7 类各 6 条：科学与自然、人体与生物（不写诊疗建议）、历史与文明、数学与逻辑、计算机与互联网、心理与认知（仅稳定共识）、地理与宇宙。以核准条目 `id`、`category`、`title`、`content`、`source_name`、`source_url`、`verified_at`、`license`、`display_order` 为基础；审核台账另记录权利依据链接、来源版次、审核者和变更，不要求增加数据库字段。每条先查原始来源、事实、独立中文表达和配图禁用，再审核许可、署名与留存。避开动态数字、不确定科研发现和未经许可转载。按稳定顺序轮换，修订只作用于未来发布；每月复查坏链、纠错和授权，争议条目先停止未来选取并按历史政策单独评估。无合格素材时省略，不联网临时抓取，不让模型编造。

**官方证据**：[Wikidata 许可](https://www.wikidata.org/wiki/Wikidata:Licensing)、[查询服务和限流](https://www.mediawiki.org/wiki/Wikidata_Query_Service/User_Manual/en)、[Wikimedia 使用条款](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use)、[API 限流](https://www.mediawiki.org/wiki/Wikimedia_APIs/Rate_limits)、[中国国家知识产权局版权声明](https://www.cnipa.gov.cn/col/col209/index.html)、[NASA 科研信息](https://sti.nasa.gov/disclaimers/)、[USGS 权利说明](https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits)、[OpenStax 许可说明](https://help.openstax.org/s/article/Licensing-information-of-OpenStax-textbooks)。

## 整体预算

均为人民币／月。用 **USD 1＝¥7.20、EUR 1＝¥8.00** 做预算假设，非实时汇率；不含税费、机器、网络或尚未谈判的内容许可费。编辑时间按 ¥60／小时折算，是维护成本估计，不是现金支出。每种方案的内容能力以实际采集成功为前提，没有达到发布门槛时照现有逻辑降级。

| 方案 | AI | 新闻 API | 知识与来源维护 | 总月度成本 | 每日能力与风险 |
| --- | ---: | ---: | ---: | ---: | --- |
| A 完全免费 | GLM ¥0，限免费资格与可用性通过 | ¥0，不接聚合 | 1–2 小时，¥60–120 | **现金 ¥0；含时间 ¥60–120** | 2–3 条。无可承诺的免费长期额度、延迟和 SLO；中断可能只剩本地降级。 |
| B 低成本（推荐） | 百炼 ¥0.0558 常态、¥0.072 含预留、¥0.1116 上限 | ¥0；本期关闭，后续可选人工审核 NASA 第一方快讯 | 1.5–2.5 小时，¥90–150 | **现金约 ¥0.06–0.12；含时间约 ¥90–150.12** | 首期 2–3 条；确认并启用第一方科技快讯后有条件达 4 条。风险是模型版本、账户、时限和人工审核。 |
| C 长期稳定 | 百炼为主；DeepSeek 备选经授权后人工切换；¥0.06–0.75，同一月合计 ≤62 次 | ¥0，维护已许可的第一方来源白名单，不买聚合套餐 | 2–4 小时，¥120–240 | **现金约 ¥0.06–0.75；含时间约 ¥120–240.75** | 2–4 条。减少单点依赖，但两家均可能中断；须跟踪版本、价目、隐私条款与来源授权。 |

对照：GNews Essential **€49.99／月≈¥399.92**；NewsAPI Business **$449／月≈¥3,232.80**。都明显高于本项目 API 量级，而且不含出版方许可；不推荐购买。若领域覆盖确有需求，只在书面授权和用户预算均确认后再重估。

## 原方案 B 的选型与接入顺序（历史）

1. **T005-A 已完成**。用户选择方案 B，确认首期关闭新闻、AI 仅生成两类内容、本地知识池 42 条及北京时间 06:00 采集目标。早期 [设计](DESIGN.md) 保留 GLM＋GNews 的历史选型。
2. **原方案 B 的历史计划：T005-B1 已执行，当时 T005-B2 未授权**。单次连通性结果见下节。B2 沿用 [Provider 接口](../../../backend/app/services/daily_brief_sources.py) 和同一 CLI／手动采集流程，一次取成对 JSON。验证字段、类型、成对完整、长度和纯文本，用隔离 Fake 或 HTTP stub 覆盖超时、429、5xx、非 JSON、字段错和半包。沿用 10 秒共享预算、每天最多两次全局采集和失败保护。GET 保持只读。
3. **原方案 B 的历史计划（已由方案 A 取代）**：单独批准实际调用后，用同一模板在目标环境比较中文、重复、敏感内容、非事实启发、JSON 成功率和端到端延迟。建议每个获批候选 15 次受控样本，记录样本量、P95 和超时；初始门槛至少 14 次通过成对校验，P95 不超过 8 秒，剩余预算留给其他来源及流程。费用单列，失败处理和历史保护以隔离测试验证。新闻逐条验证权利、原链接和事实；知识按素材台账审核。没有实测前不声称已符合这些门槛。
4. **T006（未授权）**：只有内容质量与运行批准通过后，启用北京时间 06:00 的 Windows 任务调度。沿用独立 CLI、只补采当天、同日全局互斥、重试名额与有效历史保护；真实库启用与部署条件另行核准。

## T005-B1 单次真实连通性验证

2026-11-16 在项目 Python 子进程中通过标准库 HTTPS 发送一次非流式 POST。请求使用 `DASHSCOPE_API_KEY` 做 Bearer 认证，`enable_thinking=false`、`response_format.type=json_object`，提示词明确要求 JSON。使用官方仍列出的北京 DashScope 兼容域名。官方优先推荐业务空间专属域名用于生产，本次验证的是通用域名。该快照官方限流为 60 RPM、100 万 TPM，账户的实际限额未做压力测试。[模型与限流](https://help.aliyun.com/zh/model-studio/qwen-flash) · [北京接入域名](https://help.aliyun.com/zh/model-studio/beijing-access-information) · [OpenAI 兼容认证](https://help.aliyun.com/zh/model-studio/compatibility-of-openai-with-dashscope) · [JSON Object 模式](https://help.aliyun.com/zh/model-studio/qwen-structured-output)

| 项目 | 结果 |
| --- | --- |
| 凭证存在性 | Codex 当前环境和项目 Python 子进程均可读取 `DASHSCOPE_API_KEY`。 |
| Endpoint 与模型 | `https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions`，`qwen-flash-2025-07-28`。 |
| HTTP、认证与耗时 | HTTP 200，返回模型 ID 与请求一致，正常生成结束。完整响应 1,771 毫秒，满足 10 秒总预算。 |
| JSON 与字段 | 标准 JSON 解析成功，现有 `GeneratedBatch` 通过。`items` 含 `joke` 和 `inspiration` 各一条，每条含 `category`、`title`、`summary`、`content`。 |
| 笑话样本「猫的哲学」 | 中文通顺、轻松，无低俗内容。用猫把躺着说成蓄力来制造反差，结尾偏说理，笑点偏弱；单次样本无法确认原创性。 |
| 思考样本「安静的力量」 | 长度适合卡片，但使用「静水流深」等熟悉表达，缺少具体情境或可实践的启发，未达到避免空泛的要求。 |

连通性检查通过，生成样本未整体达标。单次 1,771 毫秒只代表这次生成请求。新的排序场景会发送多个候选，需按实测单独记录延迟、完成率和费用。B2 接入、追加真实请求与备用模型均待用户授权。

## T005-B2 方案 A 后端落地（2026-11-17）

- 生产候选依然是百炼北京区 `qwen-flash-2025-07-28`，通过后端 `DASHSCOPE_API_KEY` 配置。Qwen 只输出候选 ID 顺序，无生成内容入库。最多 12 个已获准外发的候选、一次请求、无自动重试或供应商切换；超时或坏结果直接使用本地排序。具体见 [BRIEF-D010](DESIGN.md#brief-d010-方案-a-知识素材筛选)。
- 本轮 Mock HTTP 验证正常 JSON、空列表、非法返回、超时、4xx/5xx 和缺少密钥；未发出真实请求。B1 的 200 和 1,771 毫秒属于单次旧生成试验，不能用于声明当前真实排序的质量或延迟。
- 首期继续关闭新闻。素材池默认不开启；正式 42 条需人工核准展示、长期留存及各条是否可交第三方处理。仅有本地展示许可的条目仍能离线发布。T005-B3 前端适配、T005-C 素材与真实筛选验收分别待批。

## T005-C 真实排序验收（2026-11-17）

已批准并实测 1 次北京区 `qwen-flash-2025-07-28`，HTTP 200，734 ms，7 条获准候选、4 个合法唯一 ID，隔离库发布成功。模型改变了组合，但覆盖 3 个主题（本地排序覆盖 4），没有观察到质量改善。该次为筛选实测，独立于 B1 的旧生成试验。未改默认配置、未调用新闻及其他模型。[许可、对照和实际样本](CONTENT_ACCEPTANCE.md)
