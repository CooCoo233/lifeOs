# LifeOS 正式接手入口

LifeOS 是个人习惯、计划、任务、目标和历史工作台。接续时从[当前状态](PROJECT_STATUS.md#当前接续点)核对实施与人工验收范围，从[角色入口](README.md#权威来源与角色入口)选择需要的上下文。

1. 读根 [AGENTS.md](../../AGENTS.md) 和[当前状态](PROJECT_STATUS.md)，核对当前工作目录、Git 分支、HEAD、暂存与 `git status --short`。保留既有变更。
2. 读[路线图](DEVELOPMENT_ROADMAP.md)相关阶段以了解依赖与验收条件。需要处理具体任务时，用[模块索引](CONTEXT_INDEX.md)定位专项入口，再核对实际源码和证据。
3. 沿用已明确的授权。若仅接手，报告当前接续点、风险和未批准事项后等待任务。

当前源码目标 SQLite v17，隔离开发与固定验收见 [README](../../README.md#隔离开发环境)。不会在交接时核验或接通真实库。真实库升级须单独授权。认证调整从[会话 ADR](../adr/0002-cookie-refresh-sessions.md)和[现行契约](../BACKEND_API_CONTRACT.md#现行接口导航)入手。

需要还原过去的实施、验收或工作区保护清单时，才按标题定位[历史归档](HANDOFF_HISTORY.md)。正在换窗口或压缩上下文时，使用[移交流程](CONTEXT_MAINTENANCE.md#正式交接与上下文压缩)。

> 接手 LifeOS。按 AGENTS.md 和本页核对状态，只读查看 Git 与相关证据，报告已完成事项、未验收风险及当前授权范围。
