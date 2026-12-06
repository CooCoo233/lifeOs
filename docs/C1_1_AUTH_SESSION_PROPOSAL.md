# LifeOS C1.1 / C1.2：Cookie 认证与自动续期（历史提案）

本提案在 C1.3 获准实施。以下保留提案时的历史背景与候选方案；已采纳的行为、边界和部署条件见 [ADR 0002](adr/0002-cookie-refresh-sessions.md) 和 [API 契约](BACKEND_API_CONTRACT.md)。

## 现状和改造边界

- FastAPI 以 HS256 签发含 `sub` 和 `exp` 的访问 JWT。当前工作区读取配置得到 30 分钟；环境变量可覆盖。鉴权校验签名、到期时间和用户存在性。登录无 `Set-Cookie`，没有 Refresh Token、服务端会话或撤销接口。
- 前端默认只在内存持有 Access Token；勾选「刷新后保持登录」才写入 `localStorage` 的 `lifeos.auth.session`。刷新用原 JWT 调 `/api/auth/me`，当前会话过期或收到 401 时清理。C1.2 已移除主动调用密码管理器的旧选项，保留原生表单自动填充。退出仍只在浏览器清理，已签发的 JWT 在原到期前可能继续有效。
- 浏览器发同源 `/api`，Vite 开发及预览代理转发，生产由反向代理同源转发；FastAPI 没有配置 CORS 中间件。本方案不开放凭据型跨域，也不依赖转发后被改写的 `Host` 推断用户可见 Origin。

## 会话期限建议

| 模式 | 服务器空闲上限 | 自登录起的绝对上限 | Cookie |
| --- | --- | --- | --- |
| 普通登录（默认） | 2 小时 | 12 小时 | 会话 Cookie，不发 `Max-Age` 或 `Expires` |
| 保持登录（主动勾选） | 7 天 | 30 天 | 持久 Cookie，续期时 `Max-Age` 只取距绝对上限的剩余秒数 |

- 建议采用候选值作为可配置初始值。普通登录覆盖连续工作和短暂离开；保持登录适合个人设备，但设备共享、丢失或凭据泄露的暴露时间更长，因此默认关闭。服务器校验两个期限，并以先到者为准。每枚 Access JWT 最长 30 分钟，也不超过绝对期限；即使 JWT 尚未过期，受保护接口也要检查会话是否已空闲过期或被撤销。参考 [OWASP 会话期限](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html#session-expiration)；表中的数值为 LifeOS 产品建议。
- 登录初始化 `last_activity_at`。建议以带活动标记、完成授权且成功的业务请求作为活动，包括用户打开业务页面、主动刷新及成功写入。后台预加载、轮询、健康检查、`/me`、`/refresh` 和 CORS 预检不计入。标记由现有请求层传递，只表示应用可观察的使用行为；服务器采用自身时钟，不接收客户端时间戳。用 `sid` 上的条件更新校验归属、未撤销、未过期，防止晚到请求复活会话；同会话最多每分钟落库一次，临界点以已落库时间为准，最多可能早约一分钟失效。SQLite v3 用例覆盖此边界和回退时钟防护。仅阅读已加载内容且没有请求，也按空闲计算。
- 不用后台定时器保活。打开或刷新应用时尝试 Cookie 恢复；已进入页面后，用户下一次发起业务请求时，如 Access Token 距到期不足 60 秒或已过期，就先刷新；认证 `401` 只允许同 `sid` 续期后重试一次。持续使用可平滑续期；完全闲置超过阈值后，下一次访问要求登录。浏览器通常关闭时丢弃会话 Cookie，但某些浏览器会恢复会话 Cookie；绝对和空闲期限始终由服务器限制。持久 Cookie 可在关闭后恢复，前提是没有过期、撤销或被用户清除。

## 拟定接口和 Cookie

| 接口 | 拟定行为 |
| --- | --- |
| `POST /api/auth/login` | 增加可选 `remember_me: boolean`，默认 `false`；保留 `200` 的 `{ access_token, token_type, user }`、错误状态及公开用户字段。只有显式启用 Cookie 协议且 Origin 匹配的浏览器登录签发 Cookie，在同一事务撤销该浏览器已有 Cookie 所属的旧会话；无 Origin 的既有 CLI 可继续取得短时 Bearer。有 Origin 但不受信任则拒绝。 |
| `POST /api/auth/refresh` | 必须使用受信任 Origin 和有效 Cookie。成功 `200`，同登录响应体。首次成功轮换 Cookie；5 秒内的直接前一代重放重发当前 Cookie。无效、过期、撤销或窗口外重放为 `401`；非直接前代或会话不匹配为 `409`。两类失败均不返回 Token，不发可能晚到并清掉新 Cookie 的 `Set-Cookie`。 |
| `POST /api/auth/logout` | 在受信任 Origin 下撤销 Cookie 对应的会话并清除 Cookie，成功、无会话和重复退出均 `204`。客户端有当前会话时随 JSON 提交预期 `session_id`；若与 Cookie 不同，返回 `409`，不撤销较新的会话、不清除 Cookie。Cookie 决定操作归属，客户端提供的 ID 只用于竞态检查。 |
| `GET /api/auth/me`、`POST /api/auth/register` | 保留现有请求、响应和业务语义。Habits、Plans、Tasks 保留 Bearer 与业务契约。 |

- Access Token 建议保留 30 分钟，浏览器只放内存。新增浏览器 JWT 的 `sid` 对应服务端会话；Bearer 校验确认 `sid` 未撤销、未过期并与 `sub` 一致，以便退出立即失效。旧无 `sid` Bearer 在发布过渡期间按原有效期校验；既有无 Origin 客户端仍可独立获取短时 Bearer。新版页面清掉旧存储项，已有浏览器会话需重新登录一次，不用旧 JWT 兑换长会话。生产启动必须提供显式签名密钥，不接受当前开发回退值。
- Refresh Token 使用 32 字节加密随机值，数据库只存摘要。Cookie 使用 HttpOnly、SameSite=Lax，不设 `Domain`。生产 HTTPS 使用 `__Host-lifeos_refresh`、Secure 和 `Path=/`，避免子域设置同名的 Domain Cookie；只有显式本地 HTTP 开发使用不同名称和 `Path=/api/auth`，可关闭 Secure。Cookie 仅由认证路由读取，普通 Bearer API 的 fetch 显式 `credentials: 'omit'`，认证请求同源携带 Cookie。清除时匹配原名称、Path 和作用域；续期不延长绝对期限。页面使用「保持登录」并说明时限，不写密码或令牌到浏览器存储。参见 [IETF Cookie 草案的 `__Host-` 规则](https://httpwg.org/http-extensions/draft-ietf-httpbis-rfc6265bis.html#name-the-__host-prefix)。
- 登录（Cookie 路径）、续期和退出使用配置中的精确 Origin 允许列表；续期与退出拒绝缺失、`null` 或不匹配的 Origin，返回 `403` 且无会话副作用。SameSite 作为补充保护；不使用带凭据的通配符 CORS。令牌响应及 Cookie 相关失败响应使用 `Cache-Control: no-store`。日志、错误、测试报告均不输出令牌或 Cookie 值。参考 [OWASP CSRF 防护](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)。
- 浏览器端固定使用一个入口：本地 Vite 推荐统一 `127.0.0.1`，包括访问地址和 Origin 配置；不要在 `localhost` 与 `127.0.0.1` 间切换期待共用 Cookie。代理保留浏览器的 `Origin`，不按后端监听地址校验。生产保持同源；如未来确需前后端跨 Origin 部署，另审凭据 CORS、精确来源和同站关系，默认不放宽 `SameSite`。

## 轮换、重放与跨标签页

- 刷新以 SQLite 事务和条件更新原子消费当前摘要，登记已用摘要后写入新摘要；只有一个请求能成功，提交成功后才发新 Cookie。直接前一代在消费后 5 秒内按 [ADR 0003](adr/0003-grace-window-idempotent-refresh.md) 重发当前 Cookie。不是直接前代时，即使仍有 5 秒窗口，也返回 `409`，不发凭据、不清 Cookie。窗口外再次出现已消费的摘要，撤销该会话及后继凭据；随机未知摘要只返回 `401`，不能用于撤销任意会话。已用摘要至少保留至该会话过期。参考 [RFC 9700 §4.14](https://www.rfc-editor.org/rfc/rfc9700.html#section-4.14)。
- 单标签页共用一个续期 Promise；同源标签用 Web Locks 串行化所有会改变 Cookie 的登录、续期和退出，持锁至响应完成；通过 BroadcastChannel 通知退出或账号变化，不传令牌。收到 `409` 后，在锁内等 Cookie 更新并至多重试一次；失败则提示重新登录。丢失轮换响应时，5 秒内可以重放刚消费的直接前一代 Cookie；服务端只从短时内存重发当前 Cookie，不从旧摘要恢复明文。对于缺少 Web Locks 或 BroadcastChannel 的环境，建议暂不启用 Cookie 模式，退回短时内存 Bearer；服务端的 `409` 不能解决不同账号登录/退出响应乱序覆盖 Cookie 的问题。
- 续期和重放只允许在相同 `sid` 和本地代次内进行。如果 Cookie 已切换到其他 `sid`，取消旧请求、清旧缓存，再按新会话加载；不使用另一个账号重发写操作。网络超时不自动重发结果未知的写请求。退出请求失败应显示可重试错误，收到服务端确认前不提示撤销成功；若另一标签已经换号，按 `409` 更新本地身份而不是撤销新会话。
- C1.2 已让 `tasks`、`habits`、`plans`、`app`、`historySnapshots` 及相关视图监听稳定的本地会话代次。将来绑定服务端 `sid`；同 `sid` 轮换只替换 Access Token，业务缓存和表单草稿保留。不同 `sid` 或退出才切换代次，迟到的读写响应不得落入新会话。

前后端时序：

1. **登录或恢复：** Router 等 Auth Store。登录提交账号、密码和保持登录选项；刷新页面只请求 `/refresh`。FastAPI 校验 Origin 和登录凭据或当前 Cookie，提交会话后返回 Access JWT 和 Cookie。前端记录内存身份，继续原来的安全路由跳转。
2. **业务请求和续期：** 请求层在必要时通过锁调用 `/refresh`，后端轮换摘要、写入已用记录并提交；同一 `sid` 的新 Token 继续原请求。业务依赖验证 Bearer、`sid`、`sub` 和两个期限；符合活动条件的成功响应推进空闲期限。未授权请求和后台恢复不推进期限。
3. **退出或换号：** 在锁内调用 `/logout`；后端先提交撤销，再清 Cookie。前端清空身份及业务缓存、通知其他同源标签并回登录。新版带 `sid` 的 JWT 即使尚未过期也立即失效；旧无 `sid` JWT 最长仍可用到原到期时间。

## v3 数据库影响和交付顺序

1. **后端。** 新增 `auth_sessions`（会话 ID、用户外键、当前摘要、轮换代次、`created_at`、`last_activity_at`、绝对过期、撤销时间、保持登录标记）与 `auth_refresh_uses`（已用摘要、会话外键、使用时间）；摘要唯一，索引覆盖用户归属和过期清理，外键级联。用冻结 DDL 扩展 `backend/app/db/migrations.py`，同步核对 `db/database.py` 的启动版本校验；沿用 `backend/scripts/migrate.py` 的备份、事务与 `user_version`，无需新增迁移工具。拟新增 `backend/app/models/auth_session.py`、`services/auth_sessions.py`，并调整 `models/__init__.py`、`core/config.py`、`core/security.py`、`schemas/auth.py`、`routers/auth.py`、`dependencies.py`。原有五张表及密码哈希不更新；启动只校验，v3 应用不会自动升级真实 v2 库。
2. **前端。** 拟调整 `frontend/src/config/api.ts`、`utils/apiClient.ts`、`stores/auth.ts`、`router/workspaceGuard.ts`、`components/layout/AuthDialog.vue`、`views/SettingsView.vue`；复用 C1.2 的会话标识与安全跳转。独立 SQLite 的 Playwright 夹具改用真实 Cookie 登录，不再注入旧存储。更新 API 契约和 ADR。
3. **验证计划。** 扩展 `backend/tests/test_auth.py`、`test_migrations.py`、前端 `tests/workspace.test.mjs` 和 `tests/e2e/smoke/login.spec.ts`，必要时单独放会话测试。隔离库验证 v2→v3 前后五表内容、密码哈希与关系一致，以及空库、重复执行、失败回滚、备份读取和另路径恢复。安全验证含 Cookie 属性与 JS 不可读、两种空闲和绝对边界、后台请求不保活、关闭浏览器后的恢复、退出撤销、重放、并行刷新、标签页切号、异常 Origin、401 最多一次重试和旧写请求丢弃。以上为未运行的后续测试。
4. **真实库。** 本提案获批只代表可实现和测试。`backend/lifeos.db` 升级须另行批准、停写、使用 CLI 备份并在迁移后核对完整性。失败保留现场；恢复先在另一文件上用匹配的 v2 应用验证，再决定是否切换。若 v3 上线后已有业务写入，恢复旧备份前先保全新版文件、评估写入差额，避免丢数据。

待确认：是否采用 2 小时／12 小时和 7 天／30 天，以及只按业务 API 活动计时；是否接受发布时现有浏览器重新登录一次、旧 CLI 继续用短时 Bearer；是否接受无跨标签页协调能力的浏览器降级为内存 Bearer。真实库迁移须另行批准。
