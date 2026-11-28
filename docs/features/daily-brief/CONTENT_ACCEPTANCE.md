# T005-C 真实内容验收（2026-11-17）

## 素材清单与许可记录

[正式知识池 JSON](../../../backend/data/daily_brief/knowledge.zh-CN.json) 共 42 条。每条的稳定 ID、原始事实来源链接、核验日期、独立撰写的中文摘要和正文、许可与外发状态见该文件。仅收录实际核对到且正文可以由原始来源支持的事实。数学算例为自行编写，研究类内容说明适用范围；不收录机构图片、图表、商标、第三方素材或原文段落。

| 主题 | 共计 | 允许外发排序 | 仅本地 | 核验来源 |
| --- | ---: | ---: | ---: | --- |
| 科学与自然 | 6 | 6 | 0 | NOAA、NWS、USGS |
| 人体与生物 | 6 | 6 | 0 | NIH 旗下研究所 |
| 历史与文明 | 6 | 2 | 4 | UNESCO 世界遗产中心、美国国家公园管理局 |
| 数学与逻辑 | 6 | 0 | 6 | OpenStax 章节、自编算例 |
| 计算机与互联网 | 6 | 3 | 3 | NIST、ICANN、MDN、Pro Git |
| 心理与认知 | 6 | 2 | 4 | IES、NIH、原始论文摘要 |
| 地理与宇宙 | 6 | 6 | 0 | NASA Science、NASA Space Place |
| 合计 | 42 | 25 | 17 | 42 个条目来源链接 |

- `license` 是对 LifeOS 独立撰写中文素材的用途记录，不是对链接网页的重新授权。全部 42 条只引用事实并链接原始来源，允许本地展示和留存；仅逐条审核通过的 25 条中文文本允许送选定的 Qwen 排序。参考 [美国版权局 Circular 33（事实与表达）](https://www.copyright.gov/circs/circ33.pdf)。
- 外发审核参考 [NOAA FAQ](https://oceanservice.noaa.gov/about/faq.html)、[NWS 使用说明](https://www.weather.gov/disclaimer)、[USGS 版权与署名](https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits)、[NIH 使用说明](https://www.nih.gov/web-policies-notices)、[NIDDK 版权](https://www.niddk.nih.gov/copyright)、[NIMH 该事实表的复用说明](https://www.nimh.nih.gov/health/publications/so-stressed-out-fact-sheet)、[NPS 免责声明](https://www.nps.gov/aboutus/disclaimer.htm)、[NIST 版权说明](https://www.nist.gov/copyrights-disclaimers)和 [NASA 使用说明](https://www.nasa.gov/nasa-brand-center/images-and-media/)。机构规则中的署名、第三方例外与禁止暗示背书仍适用；供应商接收的只是独立撰写的正文，不接收来源网页、署名字段或图文附件。
- 17 条保持外发关闭；例如 [OpenStax 此版教材明确为 CC BY-NC-SA 4.0](https://openstax.org/books/contemporary-mathematics/pages/preface)，[MDN 列有署名和相同方式共享要求](https://developer.mozilla.org/en-US/docs/MDN/Writing_guidelines/Attrib_copyright_license)。本库没有把其教材正文、示例或页面许可贴到自编事实卡片上。更换来源、改写为引用或扩大使用范围时，应重新审核该条的许可标记。

## 同日对照与实测

以同一份 42 条知识池和相同空历史，固定上海工作日期 2026-11-17、时钟为 10:00。不改变机器系统时间。先计算本地排序，不写简报；随后通过现有服务和 API 对隔离库实际发布。

- 真实调用 **1 次**，百炼北京 HTTPS，模型 `qwen-flash-2025-07-28`，HTTP **200**，排序调用 **734 ms**（10 秒预算）；无重试、无其他模型。12 个候选中的 7 个获准外发；实际发出前校验每个 ID、主题、标题、正文均来自核准集，未外发其他候选或账号数据。
- 候选（按发出顺序）：`body-kidney`、`space-saturn-rings`、`nature-water-cycle`、`tech-mfa`、`body-retina`、`history-golden-spike`、`space-mars-red`。
- 本地基线：`body-kidney`、`history-statue-liberty`、`space-saturn-rings`、`mind-spacing`（4 个主题）。
- 实际发布：`body-kidney`、`nature-water-cycle`、`space-saturn-rings`、`space-mars-red`（3 个主题；第 3、4 条都是地理与宇宙）。四条均采用模型顺序，无重复 ID、无本地补足；最终正文、摘要、标题、来源和顺序与 SQLite 及原始素材逐字段一致。
- **质量结论：没有观察到模型改善内容组合。** 模型替换了两条，前两条仍跨主题，但整体从四个主题降到三个，且连续两条来自 NASA。变化只能归于本次“先过滤外发许可、再由模型排序”的整条流程，不能单独归因给模型；一次样本也不足以推断普遍表现。事实质量来自核准池，模型不核验或改写事实。若把多样性作为首要目标，当前证据支持保留本地排序作为基线，是否启用真实模型由人工验收后决定。

## 实际发布样本

以下为隔离 API 实际返回的完整正文，素材主题取自知识池；对外 API 分类均为 `knowledge`。四条均有 Qwen 参与排序，无本地补足。

### 1. 肾脏过滤之后，还会把需要的物质收回来

人体与生物 · [NIH 美国糖尿病、消化和肾脏疾病研究所](https://www.niddk.nih.gov/health-information/kidney-disease/kidneys-how-they-work)

肾单位里的肾小球先从血液中滤出液体。随后，肾小管把身体还需要的水和一些物质重新送回血液；剩下的水和废物最终成为尿液。肾脏并不是简单地把所有滤出的东西都排掉。

### 2. 水循环没有固定起点

科学与自然 · [NOAA](https://www.noaa.gov/education/resource-collections/freshwater/water-cycle)

海面和陆地的水会蒸发，水汽在大气中凝结成云，降水把水带回地表。落到陆地的水，一部分汇入河流，一部分渗进土壤；一滴水不必每次都走完同一条路线。

### 3. 土星环不是一张实心唱片

地理与宇宙 · [NASA Science](https://science.nasa.gov/saturn/facts/)

望远镜下，土星环像一圈圈完整的薄片；实际上，许多大小不一的颗粒和块体分别绕土星运行。它们主要由冰和岩石构成，各环的位置和运行速度也不一样。

### 4. 火星看起来红，是因为铁发生了氧化

地理与宇宙 · [NASA Science](https://science.nasa.gov/mars/facts/)

火星不是处处都鲜红，近看还会见到棕色、黄褐色等地表。岩石、土壤和尘埃中的铁发生氧化，带来偏红的颜色；尘埃又能进入大气，让从远处看到的火星整体显得更红。

卡片分别解释过滤与回收、水循环不同路径、行星环的组成及火星颜色成因；都能从所列官方来源核对，正文不依赖术语堆砌。例子短，适合首页卡片。视觉呈现沿用 B3 历史验收，本轮未重跑浏览器。土星和火星相邻是本次组合最明显的不足。

## 隔离与回归证据

- [语料与降级测试](../../../backend/tests/test_daily_brief_content.py)、[显式实测入口](../../../backend/tests/daily_brief_content_live.py)。正常全量不会发现实测入口。实测库为隔离运行器随机目录内的 `brief.sqlite`，通过 `PRAGMA database_list` 核对实际路径，版本 8、标记 `0x4C4F4532`、`integrity_check=ok`、外键启用且违规 0；运行器退出清理临时库。
- 真实发布用例：POST 200、两个测试账户 GET 200 返回相同条目、重复 POST 不覆盖，只有一个简报和四条明细。Mock 验证合法排序、短列表补足、超时、401、429、未知及重复 ID；验证确定性排序、上海七日排除和第八日复用、单主题发布、一条及零条。隔离外未启动服务。
- 迁移 25、Daily Brief 原有 26、内容验收新增 3，合并 54/54；后端全量 177/177；显式实测 1/1。均退出 0，失败、跳过均为 0。命令见 [任务台账](TASKS.md#t005-c-正式知识素材与真实模型验收)。
- 真实开发库未接触；最后正式记录仍为 v5。未改前端、API 契约、环境配置或调度。
