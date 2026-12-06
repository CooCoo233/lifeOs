# ADR 0002：Cookie 会话与 Refresh Token 轮换

日期：2026-11-11  
状态：已采纳并实现。真实开发数据库的 v3 升级单独审批。2026-12-06 修订收窄后的 CLI 退出 Origin 例外：决策已采纳，实现与 API 契约由后端另行落地。  
设计来源：[C1.1 会话提案](../C1_1_AUTH_SESSION_PROPOSAL.md)。

## 会话与存储

浏览器在内存持有最长 30 分钟的 Access JWT。JWT 的 sid 绑定服务端会话，原有业务端点继续使用 Bearer。每次鉴权校验会话归属、空闲期、绝对期和撤销状态。退出后，旧 Cookie 和带该 sid 的 JWT 都无法授权新请求。撤销前已通过鉴权的在途操作可能完成。CLI 或降级客户端获得的无 sid Bearer 仍能用到原到期时间。

| 登录方式 | 空闲上限 | 绝对上限 | Cookie |
| --- | --- | --- | --- |
| 普通登录 | 2 小时 | 12 小时 | 会话 Cookie，省略 Max-Age 和 Expires |
| 自动登录 | 7 天 | 30 天 | 每次发出的 Max-Age 为剩余绝对期限 |

成功且带 X-LifeOS-Activity: 1 的业务请求推进空闲计时。前端只为可见页面的业务请求设置标记，排除登录后的任务预取。认证、失败和隐藏页请求不计入。服务端每分钟至多更新一次，临界时以落库时间为准。单纯阅读已加载页面也会计入空闲时间。

SQLite v3 新增 auth_sessions 和 auth_refresh_uses，保存用户外键、当前 SHA-256 摘要、签发／活动／过期／撤销时间，以及已用摘要和替代关系。时间以 UTC Unix 秒保存。每枚刷新令牌由 32 字节随机值生成。事务在 BEGIN IMMEDIATE 内完成验证、历史登记和摘要替换，提交后才发新 Cookie。直接前一代摘要在消费后 5 秒内按 [ADR 0003](0003-grace-window-idempotent-refresh.md) 重发已经轮换的当前 Cookie，不再次轮换。不是直接前代的近期重放返回 409。过了窗口的有效令牌族重放会撤销整族。409 和撤销均不写 Cookie。历史用于重放判断，目前没有定期清理过期会话的任务。[RFC 9700 §4.14](https://www.rfc-editor.org/rfc/rfc9700.html#section-4.14)。

## 同源与浏览器协调

- 生产使用同源 HTTPS 入口，配置 LIFEOS_ENV=production、独立签名密钥及精确的 AUTH_TRUSTED_ORIGINS。Cookie 名为 __Host-lifeos_refresh，设置 Secure、HttpOnly、SameSite=Lax 和 Path=/，省略 Domain。根路径由 __Host- 前缀规则要求。开发允许回环 HTTP，Cookie 名为 lifeos_refresh_dev，Path=/api/auth。
- Cookie 登录、刷新，以及带 Cookie 的退出，都要求恰好一个可信 Origin，拒绝无来源、多个来源和不可信来源。仅在没有 Cookie，并且 Bearer 是可验证、带有效 `sid`、绑定仍可识别会话的 JWT 时，退出才允许缺 Origin。只要请求带 Cookie，无论是否有 Bearer（含无效值），退出都必须继续校验 Origin。不得仅因请求带 `Authorization: Bearer` 就跳过 Origin，也不得对所有 `/logout` 取消 Origin 校验。当前同源部署结合 Origin 和 SameSite 防护 CSRF，无额外 CSRF Token 或凭据 CORS。业务请求省略 Cookie，令牌响应不缓存。代理须保留浏览器 Origin，日志不记录 Cookie 或 Authorization 值。[OWASP CSRF 防护](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)。
- 同一标签页共用续期 Promise。Web Locks 串行化各同源标签页的登录、续期和退出。各页需要自己的内存 JWT，可以先后轮换。BroadcastChannel 只传会话变动通知，接收方在锁内用真实 Cookie 同步。缺少任一能力时使用短时内存 Bearer，自动登录选项禁用。[Web Locks API](https://www.w3.org/TR/web-locks/)。
- 客户端用服务器 Date 与单调时钟估算何时续期。Bearer 401 后仅同一会话可以重试原请求一次。账号切换清理业务状态，旧请求不以新账号重试。新版初始化删除旧 localStorage JWT，用户需重新登录一次。
- 浏览器会话恢复功能可能保留会话 Cookie，服务器仍执行两个会话期限。网络失败造成轮换结果不明时，可能需要重新登录。原生密码管理器保存提示由浏览器决定。

### 2026-12-06 修订：CLI 退出的 Origin 例外

CooCoo 确认采用上述收窄后的例外，便于无 Cookie 的 CLI 退出。CLI 登录已按 [ADR 0004](0004-jwt-sid-and-optional-plan-revision.md) 创建可撤销会话并签发带 `sid` 的令牌，本修订作为现行决策立即生效，不必再等其他 ADR。

拒绝「见到 Bearer 就跳过 Origin」或「对所有 `/logout` 取消 Origin 校验」：Cookie 与 Bearer 可以同时出现，无效 Bearer 会回退到有效 Cookie，这两种写法都有跨站退出风险。

本修订只更新本 ADR 及索引中的对应说明。API 契约、路由实现和回归测试由后端按本决策落地，不在本次文档提交范围内。实现时至少覆盖：

- 无 Origin、无 Cookie、Bearer 为可验证且带有效 `sid`、绑定仍可识别会话的 JWT：退出成功。
- 请求带 Cookie 但缺少可信 Origin：退出返回 403，无论是否有 Bearer、Bearer 是否有效。
- 无 Cookie、无 Origin，且 Bearer 无效、缺失或没有有效 `sid`：不得按本例外放行。

## 迁移与回滚

沿用 [ADR 0001](0001-sqlite-versioned-migrations.md) 的显式迁移、备份与原子回滚。应用启动需要 v3。开发库停写、备份、验证和恢复步骤见[后端契约](../BACKEND_API_CONTRACT.md#开发库升级和恢复迁移操作手册)。

### B-FIX-03 生产入口与认证限额

正式启动入口为 `python -m scripts.serve_production --cert <证书链文件> --key <私钥文件>`。服务进程显式设置 `LIFEOS_ENV=production`。生产需要安全随机源生成的独立签名密钥、绝对路径的 SQLite 文件、准确的 HTTPS Origin 和有效证书。入口以单 worker 直接提供 TLS，默认绑定回环 8443，关闭代理头信任。生产应用也会拒绝 HTTP 请求。登录、刷新和退出的 JWT 和 Cookie 契约继续沿用本 ADR。

登录和注册共用入口限额。各模式在解析前限制整个请求体为 16 KiB，读入限时 5 秒，密码及确认密码最多 1024 字符。生产每个进程使用 60 秒固定窗口，按直接连接 IP 最多 12 次，进程内共 48 次，同时最多两个已准入请求。限流返回 429 和 `Retry-After`，计数不读取用户名，客户端提供的转发头不参与计数。登录失败继续为已知账号执行实际哈希校验，为未知账号执行同成本的虚拟校验。沿用注册重复用户名返回 409 的公开契约。

仓库未提供已验证的正式反向代理配置。接入代理后，默认看到的是代理连接 IP，共享其限额。转发信任、证书、同源路由、边缘流量控制和目标机器的内存预算需在部署环境验收。窗口为单进程内存状态，重启时重置。
