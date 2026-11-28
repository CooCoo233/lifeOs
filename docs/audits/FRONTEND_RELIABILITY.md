# 前端可靠性问题台账

来源为上一轮《LifeOS 前端代码健壮性审查》。当时未复现 P0 或跨账号数据串入，Node 36/36，类型检查及构建通过，已有 Chromium 定向 10/10。审查还在独立 Chromium 与 FastAPI 测试实例运行七项探针，其中跨标签页是正常业务操作，畸形响应与故障顺序是隔离注入。[审查定向报告](../../frontend/playwright-report/run-B5bb6y/index.html)

2026-11-15 用户授权仅实施 FIX-001 至 FIX-003。下表保留其他问题及原始证据。状态记录以自动化验证为限。

| 编号 | 优先级与状态 | 表现、证据和影响范围 | 建议与后端配合 |
| --- | --- | --- | --- |
| FIX-001 | P1 · 已修复 | 同账号 B 创建并完成当天任务后，A 的列表缺项，Dashboard 与 History 显示 43%，刷新后才变为 50%。Habits、Plans 也存在长期缓存。原证据为真实双标签页。 | 只发送模块失效信号，由接收方按本地会话重取。焦点／可见事件按 15 秒校验窗口控制，通知至少间隔 500ms 并合并在途刷新。只加载当前工作月份和 History 正浏览的月份，不批量重载旧月份。Habits 对重叠日期按查询顺序替换，保留比读请求更晚的本地确认写入。无需后端。 |
| FIX-002 | P1 · 已修复 | 模拟业务 Bearer 401 后 Refresh 503，前端原先跳登录。真实 Cookie 随后续期仍为 200。工作区和未提交的操作被中断。 | 保留临时故障前的本地会话与当前页，拒绝重发已被挑战的 Access Token，同一会话合并续期并设置 1 秒冷却。Refresh 401 才确认 Cookie 会话终止。无需后端。 |
| FIX-003 | P1 · 已修复 | 注入 v1 计划字段字符串 false，原先显示已完成；习惯中的 null 会使冻结详情抛错。影响快照读取与核对。 | 校验 v1 外层、时间日期、逐类条目、日期归属和冻结统计一致性，失败走原查询错误分支。无需后端。 |
| REL-004 | P1 · 已修复并通过隔离专项；待正式启用 | 原先实测客户端先收到未知结果，GET 暂时查空，模拟第一次请求随后在隔离后端落库，用户手动提交后库内有两条、页面缓存仅一条。 | 已按账号和操作实现幂等键。未知结果沿用原键，浏览器已验证 GET 先查空、原请求迟到时也只落一行。见[任务与证据](../features/create-idempotency/TASKS.md)。 |
| REL-005 | P2 · 暂缓处理 | Settings 请求周日，但注入格式合法、回显周一的 PATCH 200 会显示已保存并清空草稿，History 仍用周一。 | 核对回显与提交值，不同则保留草稿并 GET 核对。无需后端。 |
| REL-006 | P2 · 暂缓处理 | Plans GET 重复一条已完成记录时出现两行，Dashboard 误从 43% 变成 50%。Habits／Plans 列表唯一性及日期范围契约缺口由源码核对，越界响应未单独注入。 | 在列表 API 边界拒绝重复项与越界条目。无需后端。FIX-001 的按区间写缓存不改变列表契约。 |
| REL-007 | P2 · 暂缓处理 | 浏览器时钟跨午夜后，「今日」标签和「回到今天」未重新计算。保持历史选日是既有行为。 | 将浏览器的今天作为响应式状态，在午夜和前台恢复时更新。无需后端。 |
| REL-008 | P2 · 暂缓处理 | 已有 Chromium 用例确认断网本地退出后撤销未确认，界面未提示。服务端会话可能仍有效。 | 传达本地退出与撤销确认的区别，复用已有协议提供安全重试。无需修改契约。 |
| REL-009 | P3 · 暂缓处理 | 源码与引用检查发现 App Store 遗留周起始状态，生产页面使用 Preferences Store，测试仍引用旧 setter。未复现用户问题。 | 先把相关测试迁到真实偏好路径，再移除旧状态。无需后端。 |

## 第一轮验证

- FIX-001 验证 Tasks 创建、完成及删除后原标签页更新，Habits 打卡和取消、Plans 完成以及 Dashboard／History 同步。还验证旧 GET 晚到、重叠打卡响应及 40 组焦点和可见事件只触发一次 Tasks GET。
- FIX-002 注入 503、断网和实际 AbortSignal 超时，验证保留会话、并发共用一次续期、冷却期内不发送已被拒绝的 Access Token、恢复后再次成功。Refresh 401 清理会话，旧续期不覆盖新登录。真实隔离浏览器复验 History 当前页和重试。
- FIX-003 覆盖合法完整、合法空白和半入边界快照。拒绝字符串或 null 完成状态、null 条目、缺字段、无效或不匹配的日期、错误统计和未知版本。重试有效响应可再次打开冻结详情。
- 最终 `npm test` 43 通过、0 失败、0 跳过，退出 0。类型检查和构建均退出 0。Chromium 定向 5 通过、0 失败、0 跳过，退出 0。[Node 回归](../../frontend/tests/workspace.test.mjs) · [定向用例](../../frontend/tests/e2e/functional/reliability-round1.spec.ts) · [定向报告](../../frontend/playwright-report/run-xTllHF/index.html)
- 首轮 Node 42/43，旧测试依赖二次业务 401 后退出。保留原续期与业务请求次数断言，扩展断言为先保留本地会话、拒绝旧 Access Token，再由明确的 Refresh 401 结束会话。复验通过。

- Chromium 完整回归 104 通过、0 失败、0 跳过，退出 0。定向和全量各用独立 SQLite v5。[完整回归报告](../../frontend/playwright-report/run-bloSbB/index.html)。Git 开工与收尾均为 `feature/auth`、HEAD `e9c3764`，暂存区为空。真实开发库仅检查文件元数据，未连接、写入或迁移。隔离验证不代表人工验收。

## 第一轮文件清单

- 业务同步涉及 `frontend/src/stores/` 的 `businessCacheSync.ts`、`sessionWriteLock.ts`、`habits.ts`、`plans.ts`、`tasks.ts`，以及 `frontend/src/composables/useDailyRecord.ts`、`frontend/src/views/HistoryView.vue`。
- 续期和快照校验涉及 `frontend/src/stores/auth.ts`、`frontend/src/utils/authApi.ts`、`frontend/src/utils/apiClient.ts`。
- 验证涉及 `frontend/tests/workspace.test.mjs` 和 `frontend/tests/e2e/functional/reliability-round1.spec.ts`。
- 接续记录涉及本台账、`docs/context/PROJECT_STATUS.md`、`docs/context/DEVELOPMENT_ROADMAP.md`、`docs/context/CONTEXT_INDEX.md`、`docs/features/history/DESIGN.md`、`docs/features/history/TASKS.md` 和 `docs/features/tasks/TASKS.md`。
