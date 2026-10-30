# LifeOS 项目状态

更新日期：2026-10-30（Asia/Shanghai）。本文是项目概览；最近交接细节见 [CODEX_HANDOFF.md](frontend/docs/CODEX_HANDOFF.md)，长期开发规则见 [AGENTS.md](AGENTS.md)。

## 当前阶段

Iconfont 接入、导航图标及顶部日期 UI 优化已完成，等待用户验收与下一步指令。本次状态整理仅更新文档，没有继续业务开发，也没有重新执行构建或浏览器测试。

## 技术与应用状态

- 前端：Vue 3、TypeScript、Vite、Vue Router、Pinia、Ant Design Vue；入口仍为 `frontend/src/main.js`。
- `package.json` 声明：Vue ^3.4.0、TypeScript ^5.4.0、Vite ^5.0.0、Router ^4.3.0、Pinia ^2.2.0、Ant Design Vue 精确 4.2.6。
- 本次读取的锁文件版本：Vue 3.5.42、TypeScript 5.9.3、Vite 5.4.21、Router 4.6.4、Pinia 2.3.1、Ant Design Vue 4.2.6；不是本次重新安装或运行环境探测结果。
- 后端：FastAPI；源码有根接口、健康检查、启动时数据库初始化，以及既有用户模型和安全辅助代码；前端尚未接入后端，不能据此声称登录或业务 API 已完成。
- `LifeOS/` 是参考项目。

| 页面 | 已实现 | 尚未完成或限制 |
|---|---|---|
| Dashboard | 工作日期对应的整体/分类完成率、习惯/计划/任务摘要 | 仍为模拟数据 |
| Habits | 按日期打卡、新增/编辑、删除确认、连续天数 | 完整交互回归未完成 |
| Plans | 按日期列表、完成切换、新增/编辑、删除确认、可选时间 | 时间仍为原生输入 |
| History | 月历、月份导航、选日、分类统计、当日详情弹窗 | 根据当前 stores 聚合，不是不可变历史快照 |
| Tasks | 已有路由、任务 store 和摘要展示 | 管理页面仅占位 |
| Settings | 已有路由 | 页面仅占位 |

## 共享 UI 与数据流

- `App.vue` 的 ConfigProvider 统一中文和主题，主题值映射既有 CSS Variables；公共组件包括 BaseModal、BaseProgress、BaseBadge、BaseIcon、DailySummaryCard。
- 已渐进迁移 Button、Input、Modal、Progress、Tag，顶部日期使用 DatePicker；未完成全站控件迁移，未开发 TimePicker 或 Drawer。
- 模拟数据初始化 habits/plans/tasks 内存 stores；全局工作日期来自 app store。Dashboard/History 通过 `useDailyRecord` 聚合，统计复用 `utils/stats.ts`。没有新增持久化或第二套日期状态。
- 顶部只显示星期，居中于日期框上方；非今天标记通过 visibility 显隐。DatePicker 使用 YYYY-MM-DD 字符串边界，中文数字月份、周一开始；回到今天有 180ms 过渡及预留空间。
- 本地 Iconfont 共 18 个 Symbol，挂载前同步注入一次，无字体运行依赖或 CDN。六项导航、菜单、侧栏控制及前后日期图标已接入，业务页面内部其他图标尚未迁移。来源与许可仍待确认。

## 验证状态

以下为最近开发阶段实际记录，不是本次文档整理重新测试：

- 最终 `npm run type-check` 通过；最终 `npm run build` 通过，Vite 13.20s、3270 modules，入口 JS 520.89kB / gzip 172.65kB，有超过 500kB 的体积提示。
- 浏览器已检查日期框打开/选日、前后日期与回到今天、跨页面工作日期同步、侧栏收起/键盘展开、菜单导航、Symbol 引用及中文日期显示。
- 星期与日期框中心对齐；月份切换显示 10、11；星期表头为一至日。320px 最终复查中日历表宽 280px，最后一列右缘 292px，未被裁切；此前也检查过 375/768px 布局。
- 未执行完整 CRUD 回归、跨浏览器/真实设备、屏幕阅读器、减少动画偏好专项、后端或新增自动化测试。此前 Modal 验证详情见交接文档，不能视为最近改动后的全量回归。

## Git 与待办

- 分支 `feature/auth`；本次整理开始时有 19 个已跟踪文件修改及 16 个未跟踪条目（目录按一个条目计）。工作区混有此前设计系统改动、本阶段图标/日期改动和其他改动，尚未提交。
- `WelcomeBanner.vue` 文案变化不属于本对话实施内容；原始下载资源、测试文件、日志、宠物包及未跟踪公共组件均需保留。详细归属清单见交接文档。
- 下一步先由用户验收当前页面，并确认图标许可与呈现；再按授权安排 UI 回归、可访问性修复和构建体积分析。Tasks、持久化与后端对接是独立后续需求，未开始。
- 尚存此前记录的 MonthCalendar 满完成态 hover 对比度、隐藏侧栏链接 Tab 顺序、长名称删除确认窄屏布局风险；这些未在本阶段修复，需专项复现。
