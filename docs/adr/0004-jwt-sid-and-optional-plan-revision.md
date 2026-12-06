# ADR 0004：新签发 JWT 绑定会话，旧每日 Plan PATCH 可选版本校验

- 状态：已采纳并实现
- 日期：2026-12-06
- 实施顺序：在 [ADR 0003](0003-grace-window-idempotent-refresh.md) 落地之后，与续期修复分开提交。
- 确认来源：2026-12-06 LifeOS AI Team 评审，CooCoo 确认。B1D-003 计划归档不在范围内，继续搁置。

## 背景

B-AUDIT-01 记录两项已接受的契约残余：CLI 或降级客户端的无 `sid` Bearer，在所属登录退出后仍可用到 JWT 到期；旧 `/api/plans` PATCH 没有 `expected_revision`，同账号并发可能静默覆盖。这两项不是续期 409 那类缺陷，但 CooCoo 要求凭证和接口一并处理，且不与续期混在同一笔实现里。

## 决策

1. 新签发的 Access JWT 一律带 `sid`，并绑定服务端会话。CLI 登录也创建会话；无浏览器 Cookie 时仍有可撤销的服务端会话。退出或撤销该会话后，带该 `sid` 的 JWT 立即不能授权新请求。已经发出的无 `sid` 令牌仍可用到原到期时间（最长约 30 分钟），不做全量黑名单，也不把「无 sid」一律拒绝。本轮不引入 Access `jti` 黑名单；若日后要求无 `sid` 旧令牌也在退出时立即作废，再单独评估短期黑名单，且只作废目标令牌。
2. 旧每日 Plan 的 `PATCH /api/plans/{plan_id}` 增加可选 `expected_revision`。省略时仍按最后成功写入生效，兼容旧客户端。传入且与当前版本不符时返回 `409`，不写入。GET、POST、PATCH 成功响应中的 `PlanItem` 增加 `revision`。旧 `/api/plans` 与 v2 长期 Plan 仍是不同实体。
3. 真实库迁移、定期清理、启动期 foreign_key_check，以及测试验收，放在相关代码改完之后另批执行。

## 考虑过的方案与选择原因

- 本轮维持 ADR 0002、只把无 `sid` Bearer 写进验收：未满足「凭证也要处理」的要求。
- 退出时对当前 Access 做 `jti` 短期黑名单：可作为日后加严手段，本轮不必为无 `sid` 旧令牌引入黑名单存储。
- 强制 PATCH 必须带 `expected_revision`：会破坏旧客户端，不采用。

## 影响与代价

- 受影响的是认证签发、CLI 登录、契约中 JWT 条款，以及旧 `/api/plans` 的 Schema 与前端写入。契约对应段落已按本决策更新，见 [API 契约](../BACKEND_API_CONTRACT.md#服务与认证) 和 [旧每日 Plan](../BACKEND_API_CONTRACT.md#plans)。不改变 ADR 0003 的宽限期重放。真实库迁移、定期清理、启动期 foreign_key_check 和 B1D-003 归档仍不在本轮。
