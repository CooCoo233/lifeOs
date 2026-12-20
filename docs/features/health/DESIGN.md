# 健康数据设计

## HEALTH-D001 Intervals 最小接入

- SQLite v19 新增 `health_daily` 与 `health_sync_state`，均以 `user_id` 隔离；`health_daily` 主键为 `(user_id, date)`。日期为 `Asia/Shanghai` 业务日文本。
- 后端固定请求 `https://intervals.icu/api/v1/athlete/0/wellness`，禁止重定向，15 秒超时，响应上限 256 KiB，只请求并保存 `id,steps,sleepSecs,sleepScore,restingHR,avgSleepingHR`。不引入新依赖，使用标准库 HTTPS。
- `INTERVALS_API_KEY` 仅从后端环境变量读取；Basic 用户名固定为 `API_KEY`。日志和持久状态只记录脱敏错误码，不记录请求头、上游正文或异常原文。
- 手动同步每用户 5 分钟冷却并加进程内锁；按日期幂等 upsert，空值不覆盖非空。401/403 记为 `auth_failed`，失败保留旧数据。
- 接口为 `GET /api/me/health?days=30` 与 `POST /api/me/health/sync`，均需现有 Bearer 鉴权并返回 `Cache-Control: no-store`。契约见 [后端 API 契约](../../BACKEND_API_CONTRACT.md#健康数据intervals)。

- 健康数据本批不进入用户业务数据导出包；v19 来源包仍可导入既有业务集合。
