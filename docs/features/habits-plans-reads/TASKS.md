# Habits／Plans 读取响应校验台账

## HPREAD-T001 校验三个读取入口

- **状态：已验证。** 对应 [HPREAD-R001–R003](REQUIREMENTS.md) 和 [HPREAD-D001](DESIGN.md)，归属路线图 B。
- **确认一：** 2026-11-15 用户消息《LifeOS 前端任务授权：Habits / Plans GET 响应运行时校验》确认只校验三个 GET，拒绝异常列表及错误类型，保留既有重试和账号隔离。
- **确认二：** 同一消息批准本批前端实施及验证：Node 单测、类型检查、构建、Chromium 定向及必要完整回归。浏览器仅使用现有隔离 SQLite v5 运行器；真实库及后端变更不在授权范围内。
- **实现：** [API 客户端](../../../frontend/src/utils/apiClient.ts)在解析三个 GET 后校验完整数组，再交给原有 Store。写入、月缓存及会话逻辑保持原样。
- **单测：** [工作区单测](../../../frontend/tests/workspace.test.mjs)新增四项，覆盖合法、空和省略可选字段的响应，异常元素、缺字段和错误类型，以及缓存、重试、会话隔离。共 33 通过、0 失败、0 跳过，退出 0。类型检查与构建均退出 0。
- **定向回归：** [工作区 E2E](../../../frontend/tests/e2e/functional/workspace.spec.ts)对三个真实隔离 GET 注入异常响应，验证源页面错误、Dashboard 无完成率、History 月历和分类统计不可用；恢复后重试，四页一致。默认沙箱拒绝回环连接，首轮未运行任何用例，停止后退出 1；获准运行同一隔离夹具后，[定向报告](../../../frontend/playwright-report/run-qa0loR/index.html) 3 通过、0 失败、0 跳过，退出 0。
- **完整回归：** 2026-11-15，`npm run test:e2e` [完整报告](../../../frontend/playwright-report/run-foSJ56/index.html) 87 通过、0 失败、0 跳过，退出 0，含功能、四种视口、视觉候选与认证。未批准或更新视觉基准。核对范围内的真实隔离 API 和契约，未发现响应不一致。
- **数据与范围：** 定向及全量运行各用独立文件，确认版本为 v5 且均有 LifeOS 测试标记。真实开发库只比较文件元数据，大小及创建、修改、访问时间不变；未打开文件内容、连接、写入或迁移真实库。History 旧规格的未就绪与快照规则、Settings 规格及 Tasks 日期规则仍适用，无需更新。写入响应及缓存策略留在本批范围外。
