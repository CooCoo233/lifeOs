# Habits／Plans 读取响应校验需求

- **HPREAD-R001**：Habits 定义、打卡范围和 Plans 日期范围三个 GET 在数据进入 Store 前，按[正式契约](../../BACKEND_API_CONTRACT.md#habits-与打卡)校验外层数组及每项必填字段；[Plans 契约](../../BACKEND_API_CONTRACT.md#plans)允许省略时间，Habits 允许省略备注，三个列表都允许为空。
- **HPREAD-R002**：响应无效时拒绝整份列表，对应月份不标为就绪，保留既有有效数据。源页面、Dashboard 与 History 显示读取失败或统计不可用，重试取得合法数据后恢复一致。
- **HPREAD-R003**：沿用现有会话隔离。旧账号的迟到响应不得修改新账号的数据、加载状态或错误。写入接口、统计口径、缓存策略和后端契约不在本批范围内。
- **F-AUDIT-01-FIX-A**：当日打卡读取失败时，习惯清单显示状态未知和可用的重试。仅当选中日的数据成功读取，才标记为当日无需打卡、待打卡或已打卡。读取仍未知时保持打卡操作禁用。[整改记录](../../audits/F_AUDIT_01.md#f-audit-01-fix-a)

[设计](DESIGN.md) · [实施台账](TASKS.md)
