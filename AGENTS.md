# LifeOS 开发规范

## Project Overview

LifeOS 是基于 Vue 3 和 FastAPI 的个人习惯、计划、任务与历史记录管理项目。
前端使用 Vue 3、TypeScript、Vite、Vue Router 和 Pinia，后端使用 FastAPI。
具体依赖及版本以 `frontend/package.json`、锁文件和后端现有配置为准。
功能状态以源码为准；交接文档仅作背景，不将计划、占位页或 store 能力视为已完成的页面功能。

## Project Structure

- `frontend/`：前端应用；`frontend/docs/CODEX_HANDOFF.md` 存在时先阅读并核对源码。
- `backend/`：后端应用。
- `LifeOS/`：参考项目，未经明确授权不得修改。
- `frontend/src/views/`：页面。
- `frontend/src/components/`：公共和业务组件，公共组件位于 `common/`。
- `frontend/src/layouts/`、`frontend/src/router/`：布局与路由。
- `frontend/src/stores/`：Pinia 状态管理。
- `frontend/src/types/`、`frontend/src/data/`：类型与数据。
- `frontend/src/utils/`、`frontend/src/composables/`：共享工具与组合逻辑。
- `frontend/src/assets/styles/`：全局样式与 CSS 设计变量。
- `frontend/src/assets/icons/`：图标资源。
- `frontend/src/theme/`：Ant Design Vue 主题配置。

## Development Rules

- 使用简体中文沟通。非简单任务先说明需求理解、实施方案和影响文件。
- 修改前读取相关源码及适用规则，检查 Git 分支与工作区；保留用户已有改动。
- 遵循 KISS、YAGNI、DRY，优先复用已有组件、工具、类型和状态逻辑，不在组件中重复实现。
- 保持 Vue 3 + TypeScript 架构、代码风格与目录结构；最小化改动，不做无关的大规模重构。
- 组件职责单一，仅抽取有实际复用价值的能力，避免过度封装。
- 未经明确授权，不修改业务规则、数据模型、模拟数据、路由、统计逻辑或日期规则，不修改后端与参考项目。
- 新依赖确有必要时，先说明用途、必要性与更轻量的替代方案；不随意引入第二套 UI、图标或状态管理方案。
- 删除文件、批量修改文件、覆盖数据库、修改系统配置或 CI/CD 配置前，须获得用户明确授权；仅执行已授权范围。
- 未经明确授权，不执行 `git commit`、`push`、`reset`、`clean` 等改变仓库状态的操作，不清理既存未跟踪文件。
- 不为消除行尾提示而批量改写文件；不写入密钥、Token、密码、个人信息或机器专属绝对路径。

## UI Design System

- 保持现代、简洁的浅色生产力工具风格，以绿色为主要强调色。
- 渐进采用 Ant Design Vue 的成熟组件与交互规范，不为迁移而强行重写合理的业务组件。
- 使用 `ConfigProvider` 统一主题；通过现有主题模块映射 CSS Variables，避免维护重复的主题值。
- 颜色、字体、间距、圆角、阴影等全局设计变量集中在 `assets/styles/` 管理。
- 优先复用公共组件（如 `BaseModal`、`BaseProgress`、`BaseBadge`），避免重复开发 Modal、Progress、Tag 等基础 UI。
- 统一使用 Iconfont SVG Symbol，通过现有 `BaseIcon` 渲染；Symbol 资源在应用入口仅加载一次。
- 使用前核对图标来源、许可、实际图形与真实 Symbol ID；不得编造 ID 或引用不存在的资源。
- 不混用风格不一致的图标，不使用 emoji 代替正式操作图标；Symbol 方案不同时加载无必要的字体样式。
- 兼顾响应式布局、键盘操作和基本无障碍要求；纯图标按钮须有可访问名称，装饰图标应对辅助技术隐藏。

## State Management

- 共享业务状态以现有 Pinia stores 为来源，通过 store actions 修改业务数据，不在页面或组件中直接改写 store 数据。
- 日期功能复用 `utils/date.ts` 与应用 store 的全局工作日期；局部视图游标按现有职责管理。
- Dashboard、Habits、Plans、Tasks、History 的数据展示与日期口径保持一致。
- 每日聚合复用 `composables/useDailyRecord.ts`，统计复用 `utils/stats.ts`，不重复实现或擅改统计逻辑。
- 不擅自引入新的全局状态管理或持久化方案；历史数据展示语义以实际数据模型为准。

## Verification

- 每次修改前端代码后，在 `frontend/` 按实际脚本执行 `npm run type-check` 和 `npm run build`。
- 若有相关测试，运行与改动有关的测试；不存在时如实说明，不虚构执行结果。
- 命令失败时检查是否为原有问题、本次改动或环境原因，并报告依据；不得擅自扩大修改范围。
- UI 改动还需验证相关浏览器交互、窄屏布局和键盘操作；构建成功不等于交互测试通过。
- 仅文档修改时检查内容与修改范围，无需为此生成构建产物；明确说明未运行的检查。

## Task Completion

- 汇报新增和修改的文件、具体内容及是否涉及业务逻辑变更。
- 报告验证命令与真实结果，区分本次执行结果和交接文档中的历史记录。
- 明确未验证功能、潜在问题与需要用户确认的事项。
- 完成当前阶段后停止，等待用户下一步指令；后续建议不构成实施授权。
