# ADR 0002：Cookie 会话与 Refresh Token 轮换

日期：2026-11-11  
状态：已采纳并实现。真实开发数据库的 v3 升级单独审批。  
设计来源：[C1.1 会话提案](../C1_1_AUTH_SESSION_PROPOSAL.md)。

## 会话与存储

浏览器在内存持有最长 30 分钟的 Access JWT。JWT 的 sid 绑定服务端会话，原有业务端点继续使用 Bearer。每次鉴权校验会话归属、空闲期、绝对期和撤销状态。退出后，旧 Cookie 和带该 sid 的 JWT 都无法授权新请求。撤销前已通过鉴权的在途操作可能完成。CLI 或降级客户端获得的无 sid Bearer 仍能用到原到期时间。

| 登录方式 | 空闲上限 | 绝对上限 | Cookie |
| --- | --- | --- | --- |
| 普通登录 | 2 小时 | 12 小时 | 会话 Cookie，省略 Max-Age 和 Expires |
| 自动登录 | 7 天 | 30 天 | 每次发出的 Max-Age 为剩余绝对期限 |

成功且带 X-LifeOS-Activity: 1 的业务请求推进空闲计时。前端只为可见页面的业务请求设置标记，排除登录后的任务预取。认证、失败和隐藏页请求不计入。服务端每分钟至多更新一次，临界时以落库时间为准。单纯阅读已加载页面也会计入空闲时间。

SQLite v3 新增 auth_sessions 和 auth_refresh_uses，保存用户外键、当前 SHA-256 摘要、签发／活动／过期／撤销时间，以及已用摘要和替代关系。时间以 UTC Unix 秒保存。每枚刷新令牌由 32 字节随机值生成。事务在 BEGIN IMMEDIATE 内完成验证、历史登记和摘要替换，提交后才发新 Cookie。已用摘要 5 秒内出现返回 409，过了窗口的有效令牌族重放会撤销整族。两种失败均不写 Cookie。历史用于重放判断，目前没有定期清理过期会话的任务。[RFC 9700 §4.14](https://www.rfc-editor.org/rfc/rfc9700.html#section-4.14)。

## 同源与浏览器协调

- 生产使用同源 HTTPS 入口，配置 LIFEOS_ENV=production、独立签名密钥及精确的 AUTH_TRUSTED_ORIGINS。Cookie 名为 __Host-lifeos_refresh，设置 Secure、HttpOnly、SameSite=Lax 和 Path=/，省略 Domain。根路径由 __Host- 前缀规则要求。开发允许回环 HTTP，Cookie 名为 lifeos_refresh_dev，Path=/api/auth。
- Cookie 登录、刷新和退出都校验单个精确 Origin，拒绝无来源和不可信来源。当前同源部署结合 Origin 和 SameSite 防护 CSRF，无额外 CSRF Token 或凭据 CORS。业务请求省略 Cookie，令牌响应不缓存。代理须保留浏览器 Origin，日志不记录 Cookie 或 Authorization 值。[OWASP CSRF 防护](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)。
- 同一标签页共用续期 Promise。Web Locks 串行化各同源标签页的登录、续期和退出。各页需要自己的内存 JWT，可以先后轮换。BroadcastChannel 只传会话变动通知，接收方在锁内用真实 Cookie 同步。缺少任一能力时使用短时内存 Bearer，自动登录选项禁用。[Web Locks API](https://www.w3.org/TR/web-locks/)。
- 客户端用服务器 Date 与单调时钟估算何时续期。Bearer 401 后仅同一会话可以重试原请求一次。账号切换清理业务状态，旧请求不以新账号重试。新版初始化删除旧 localStorage JWT，用户需重新登录一次。
- 浏览器会话恢复功能可能保留会话 Cookie，服务器仍执行两个会话期限。网络失败造成轮换结果不明时，可能需要重新登录。原生密码管理器保存提示由浏览器决定。

## 迁移与回滚

沿用 [ADR 0001](0001-sqlite-versioned-migrations.md) 的显式迁移、备份与原子回滚。应用启动需要 v3。开发库停写、备份、验证和恢复步骤见[后端契约](../BACKEND_API_CONTRACT.md#开发库升级和恢复迁移操作手册)。
