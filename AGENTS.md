# LifeOS 开发规则

- 技术栈为 Vue 3、TypeScript、Vite、Vue Router、Pinia、Ant Design Vue，以及 Python、FastAPI、Pydantic、SQLAlchemy、SQLite。以当前配置和源码为准。
- 使用简体中文。复杂任务先说明需求理解、实施方案和影响文件。做最小必要改动，复用已有组件、工具、请求层和 Store。前端负责交互与状态，后端负责校验、授权、归属和写入。模块与设计约定按需见[工程手册](docs/ENGINEERING.md)。`LifeOS/` 是参考项目。
- 保留既有暂存、未暂存和未跟踪内容。未经授权不改后端、参考项目、业务规则、数据模型、Mock、路由或统计日期口径，不删除文件、批量改写文件或修改系统／CI 配置。未经授权不执行 `git checkout`、`reset`、`restore`、`clean`、`commit`、`push` 等操作。依赖确有必要时先说明用途和轻量替代。代码和文档不写入密钥、Token、密码、个人信息或本机绝对路径。
- 数据库默认只读。测试使用隔离库。真实库写入、迁移、恢复和 Seed 必须对目标和操作取得独立授权，迁移前验证备份。
- 前端代码修改后执行 `npm run type-check`、`npm run build`，再按影响跑相关测试。UI 改动验证浏览器交互、窄屏与键盘。浏览器 E2E 使用隔离 SQLite、固定数据和单 worker，视觉候选经批准才成为基准。文档任务检查事实、链接、范围和 `git diff --check`，如实报告验证和未执行项。

日常启动时先遵守本文件及目标路径上更近的规则，读 [PROJECT_STATUS.md](docs/context/PROJECT_STATUS.md)，运行 `git status --short`。根据任务判断模块，定位有困难时读 [CONTEXT_INDEX.md](docs/context/CONTEXT_INDEX.md)，随后只读相关专项文档、源码和测试。避免默认扫描全仓或全部 Markdown，局部前端和 API 任务不默认加载后端架构、迁移历史或全部 ADR。正式接手或换对话时，再读[交接入口](docs/context/CODEX_HANDOFF.md)与[路线图](docs/context/DEVELOPMENT_ROADMAP.md)。历史归档默认不读，测试日志只提取相关结果。

每项实质开发、修复或阶段验收结束时，按[维护流程](docs/context/CONTEXT_MAINTENANCE.md)核对状态并按需更新。只在正式交接时更新交接页，路线图和 ADR 按各自职责更新。报告实际验证、影响和未完成项。完成已授权阶段后停止，后续建议不构成授权。

- 修改功能前必读该功能及受影响模块的相关规格。从[规格入口](docs/context/CONTEXT_INDEX.md#功能规格入口)定位。缺规格时先依据源码、契约和测试建立基线，再开发。
- 变更业务语义、数据库结构、API 契约或跨模块行为前必须评估影响。复杂需求按[规格流程](docs/context/CONTEXT_MAINTENANCE.md#规格驱动开发)完成设计与任务拆分，分别确认方案和实施批次。只在已批准范围内实施。
- 每完成一项任务必须更新任务状态、证据及受影响规格，并检查相关旧功能规格。禁止留下与代码不一致的规格，禁止仅凭文档更新将业务标为已实现。
