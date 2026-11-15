# LifeOS 上下文管理

日常开发从根目录 [AGENTS.md](../../AGENTS.md)、[当前状态](PROJECT_STATUS.md)和 `git status --short` 开始。修改功能前从[规格入口](CONTEXT_INDEX.md#功能规格入口)读目标功能和受影响模块的相关章节，再查看[模块索引](CONTEXT_INDEX.md)对应源码、契约与测试。

正式接手或换对话时，完成日常启动，再读[交接入口](CODEX_HANDOFF.md)和[路线图](DEVELOPMENT_ROADMAP.md)。结束有意义的开发任务、准备交接或处理上下文压缩时，执行[维护流程](CONTEXT_MAINTENANCE.md)。

| 文件 | 职责 |
| --- | --- |
| [PROJECT_STATUS.md](PROJECT_STATUS.md) | 当前能力、风险、最新验证、验收状态及下一项已批准工作。 |
| [CONTEXT_INDEX.md](CONTEXT_INDEX.md) | 按模块定位源码、契约、决策和测试。 |
| [CODEX_HANDOFF.md](CODEX_HANDOFF.md) | 正式接手入口和接续限制。 |
| [HANDOFF_HISTORY.md](HANDOFF_HISTORY.md) | 重要阶段和正式交接的归档。默认跳过，只在追查证据时按标题定位。 |
| [DEVELOPMENT_ROADMAP.md](DEVELOPMENT_ROADMAP.md) | 长期阶段、依赖、优先级和验收条件。 |
| [CONTEXT_MAINTENANCE.md](CONTEXT_MAINTENANCE.md) | 启动、任务收尾、交接和压缩时的操作步骤。 |
| [功能规格](CONTEXT_INDEX.md#功能规格入口) | `REQUIREMENTS.md` 管产品行为与验收，`DESIGN.md` 管设计及实现映射，`TASKS.md` 管任务状态与实际证据。目前 Tasks 已建档。 |

技术手册、架构、API 契约、ADR 和 E2E 手册保留原位置，通过索引进入。Codex 按[规格流程](CONTEXT_MAINTENANCE.md#规格驱动开发)在开工前、每项任务完成后和中断时维护文档。支持项目 Skill 的 Codex 可以选用或显式调用 `$lifeos-context-maintenance`，也可从 AGENTS.md 进入同一流程。
