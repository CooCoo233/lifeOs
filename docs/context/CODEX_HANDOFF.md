# LifeOS 正式接手入口

LifeOS 是个人习惯、计划、任务和历史工作台。C1 的任务持久化和 C1.2.1 登录修复已验收，C1.3 已交付 Cookie 会话实现与隔离回归，等待用户验收。最新测试、未完成事项和已批准工作以[当前状态](PROJECT_STATUS.md)为准。

1. 读根 [AGENTS.md](../../AGENTS.md) 和[当前状态](PROJECT_STATUS.md)，核对当前工作目录、Git 分支、HEAD、暂存与 `git status --short`。保留既有变更。
2. 读[路线图](DEVELOPMENT_ROADMAP.md)相关阶段以了解依赖与验收条件。需要处理具体任务时，用[模块索引](CONTEXT_INDEX.md)定位专项入口，再核对实际源码和证据。
3. 沿用已明确的授权。若仅接手，报告当前接续点、风险和未批准事项后等待任务。

C1.3 新版启动要求 SQLite v3，真实开发库上次核对仍为 v2。真实库升级须单独授权，所有开发测试使用隔离数据库。认证调整从会话 ADR 和实际 API 入手，移交旧账号竞态时保留会话撤销和浏览器降级边界。[认证 ADR](../adr/0002-cookie-refresh-sessions.md) · [迁移 ADR](../adr/0001-sqlite-versioned-migrations.md)

需要还原过去的实施、验收或工作区保护清单时，才按标题定位[历史归档](HANDOFF_HISTORY.md)。正在换窗口或压缩上下文时，使用[移交流程](CONTEXT_MAINTENANCE.md#正式交接与上下文压缩)。

> 接手 LifeOS。按 AGENTS.md 和本页核对状态，只读查看 Git 与相关证据，报告已完成事项、未验收风险及当前授权范围。
