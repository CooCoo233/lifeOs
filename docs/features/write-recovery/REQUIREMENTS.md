# 业务写入响应校验与恢复需求

来源：2026-11-15《LifeOS 前端下一阶段：写操作响应校验与数据一致性》。[设计](DESIGN.md) · [任务](TASKS.md)

| 编号 | 验收行为 |
| --- | --- |
| WRITE-R001 | Habits 定义新增、编辑、删除及打卡／取消；Plans 新增、编辑、删除、完成／取消；Tasks 新增、编辑、删除、状态更新。仅接收 [正式 API 契约](../../BACKEND_API_CONTRACT.md) 规定的成功状态及字段；无效结果不得写入 Store。 |
| WRITE-R002 | 明确拒绝时保留既有错误和草稿。超时、断网、5xx、错误成功状态码和无效正文按结果未知处理；先用只读请求核对，禁止自动重新提交。无 ID 的创建或查回后仍不匹配时，提示结果未确认，要求先检查列表才能继续编辑。 |
| WRITE-R003 | 业务页、Dashboard 和 History 共用同会话已校验的数据；无法读回时不能把旧缓存当作已确认统计。已保存快照不受影响；退出或切换账号后丢弃旧响应。 |
| WRITE-R004 | 保留认证、统计口径和服务端契约。用 Node、类型检查、构建和独立 SQLite v5 Chromium 覆盖正常、故障和跨页路径，本批桌面验证优先 1280、1440、1920 px。 |

此批基线之后，三条创建 POST 由 [REL-004](../create-idempotency/DESIGN.md#rel-004-d004-客户端与上线顺序) 接管：GET 核对不能解除未决创建，必须使用原键和相同内容恢复。其他写入仍遵循本规格。

原批次范围外：服务端幂等键、跨设备写入协调、重构 Store 或认证、产品布局优化、人工验收和真实库操作。既有 [Habits／Plans GET 校验](../habits-plans-reads/REQUIREMENTS.md)、[Tasks](../tasks/REQUIREMENTS.md) 和 [History](../history/REQUIREMENTS.md) 的业务规则保持不变。
