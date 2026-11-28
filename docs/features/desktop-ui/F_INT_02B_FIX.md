# F-INT-02B-FIX 北京时间、总览问候与导航

本轮覆盖工作日期和时间展示、总览问候及固定验收实例的任务工作区导航。写操作验证使用独立 SQLite v17。后续天气功能和 F-INT-02C 留待各自阶段。

## 北京时间

`utils/date.ts` 集中处理 IANA `Asia/Shanghai` 的真实时点与 `YYYY-MM-DD` 日历运算。纯日历日使用 UTC 锚点完成跨月、闰日和星期算术，公共日历的「今天」按北京时间。所有模式共享 App Store 时钟，默认今天跨日自动更新，明确选中的历史日期继续展示。

后端共享 UTC 和北京时间换算。任务完成、活动习惯、历史快照、周期和每日简报仍遵循既有来源及统计规则。数据库时间戳以原 UTC 表示存储，业务日与具体时刻分别表达，SQLite 原 UTC+08:00 规则继续适用。本轮无时间戳数据转换和结构迁移。[工程规范](../../ENGINEERING.md#40-北京时间与业务日期) · [API 契约](../../BACKEND_API_CONTRACT.md)

B1D-001 的根因是兼容模式从设备本地取默认工作日。改为共享时钟，海外设备与后端按北京时间切换业务日。历史测试记录保留原来的失败结果。

## 总览与导航

- 沿用审核稿总览 `2:2` 的工作日标签、主操作和卡片结构。白天浅绿至暖黄，夜晚低饱和蓝灰。问候使用当前登录昵称。06:00、11:00、14:00、18:00、23:00 按北京时间切换，图标轻微浮动两轮，系统减少动态效果时静止。浏览器后台恢复时重新同步，查看历史日期不会改变问候。后续可在 `WelcomeBanner` 按实际气象数据扩展图标、气温与配色。
- 固定 `15732` 的原账号实测，旧一级「目标」按钮展开时即推入 `/goals`，浏览器返回总览后路径监听又关闭二级菜单。旧版两页在成功进入后都有真实数据，未复现 HTTP 404 或权限拦截。将一级按钮改为只控制展开，实际跳转由二级链接驱动。浏览器返回保留菜单，点击其余一级入口正常收起。二级顺序保持「任务、目标、计划」。账户箭头移除，账户设置链接保留。
- 固定环境第一次修复后验证遇到 Vite 新依赖优化触发的整页重载，期间登录接口返回 200，导航尚未完成。隔离启动器预包含公共日期控件依赖，避免首访才发现这些依赖。产品生产构建不走开发时依赖优化。

## 固定实例 Chromium 验证

使用原验收账号在 `127.0.0.1:15732` 登录新版工作区，真实目标及长期计划列表、详情和关联读取均返回 HTTP 200，页面渲染出该账号原有记录。验证一级「目标」只展开，二级顺序是「任务、目标、计划」。分别进入 `/goals` 和 `/long-term-plans`，通过列表到详情、详情回列表、直接访问、刷新、前进后退和选中状态验证。390px 下确认侧栏可展开并在选择计划后收起。浏览器登录前尝试刷新匿名会话时有一次预期 401。固定 v17 验收库的 13 张业务表在最终复验前后只读摘要一致。[验收库摘要比对](../../../frontend/.e2e/f-int-02b-fix/review-data.json)

两张总览截图实际渲染于 1440×900 Chromium，固定同一天的浏览器时钟分别显示北京时间 12:00 和 23:15，使用原验收账号与数据。浏览器之外的系统时间与服务端时间保持正常。

- [白天总览](../../../frontend/.e2e/f-int-02b-fix/dashboard-day.png) · [夜晚总览](../../../frontend/.e2e/f-int-02b-fix/dashboard-night.png)
- [目标页面](../../../frontend/.e2e/f-int-02b-fix/navigation.png) · [长期计划页面](../../../frontend/.e2e/f-int-02b-fix/navigation-plans.png) · [修复前导航记录](../../../frontend/.e2e/f-int-02b-fix/before.json) · [修复后导航与接口记录](../../../frontend/.e2e/f-int-02b-fix/after.json)

## 专项回归

按代码影响选择用例，最终覆盖 50 个不同的 Chromium 用例，全部通过，0 个跳过。固定实例的浏览器操作是独立验收，未计入 50 个用例。所有写入回归均使用独立 SQLite v17。

| 命令（在对应目录运行） | 结果及范围 |
| --- | --- |
| `frontend` 中 `npm run type-check`、`npm run build` | 均退出 0。[构建输出](../../../frontend/.e2e/f-int-02b-fix/build.log) |
| `frontend` 中 `npm test` | 65/65，0 失败，0 跳过。覆盖工作区工具、创建意图、幂等收据、草稿和恢复等。 |
| `backend` 中 `.\.venv\Scripts\python.exe -B tests/run_isolated.py test_business_time test_habit_history test_habit_linkage_v12 test_recurrence_v13 test_task_creation_v2 test_history_snapshot_api test_history_recycle_v14 test_daily_brief` | 76/76，0 失败，0 跳过。覆盖北京时间午夜、跨月闰日和跨年、UTC 与自带偏移时间戳、任务完成及习惯联动、周期、历史和简报。 |
| `backend` 中 `.\.venv\Scripts\python.exe -B tests/run_isolated.py test_seed_demo`、`.\.venv\Scripts\python.exe -B tests/run_isolated.py test_daily_brief_runner` | 4/4、12/12，均 0 失败、0 跳过。验证隔离演示数据和简报 Runner 边界、并发及只读模式。 |
| `frontend` 中设置 `VITE_LIFEOS_F3_MODE=core`，运行 `npm run test:e2e:current -- beijing-workspace.spec.ts core-pages.spec.ts task-create.spec.ts`，再定向复跑 `beijing-workspace.spec.ts` | 初轮 8/9。冻结时钟测试在进入任务日期控件前恢复浏览器定时器后，新时钟和导航复验 2/2。最终 9 个用例均有通过证据，含海外时区、五档问候、可见性变化、减少动态效果、历史日期独立性、空日历跨月、导航和新建任务恢复。[初轮](../../../frontend/test-results/run-v14-gA0w91/report.json) · [复跑](../../../frontend/test-results/run-v14-VR0Lfq/report.json) |
| `frontend` 中设置 `VITE_LIFEOS_F3_MODE=core`、`LIFEOS_F3_EXECUTION_FIXTURES=1`，运行 `npm run test:e2e:current -- daily-execution.spec.ts` | 5/5，新版每日执行、打卡及关联。[报告](../../../frontend/test-results/run-v14-zgkehl/report.json) |
| `frontend` 中运行 `npm run test:e2e -- habit-history-joint.spec.ts history.spec.ts desktop-ui-round1.spec.ts`、`npm run test:e2e -- habit-history-joint.spec.ts daily-brief.spec.ts history.spec.ts`，最终复跑 `npm run test:e2e -- habit-history-joint.spec.ts daily-brief.spec.ts` | 初轮 11/14（桌面布局 3/3），联合回归 22/26（History 7/7），最终复跑 19/19。原 B1D-001 场景通过。保留简报的精确北京时间并补 UTC 属性断言，计划目录在实际下拉中继续核对 153 条加占位项。[初轮](../../../frontend/test-results/run-y5LuKE/report.json) · [联合回归](../../../frontend/test-results/run-wqULVx/report.json) · [复跑](../../../frontend/test-results/run-XS62l3/report.json) |
| `frontend` 中设置 `VITE_LIFEOS_F3_MODE=legacy`，运行 `npm run test:e2e:current -- compatibility.spec.ts` | 7/7。覆盖 UTC 和洛杉矶设备时区边界、历史协议读写、跨账号隔离与任务命令恢复。[报告](../../../frontend/test-results/run-v14-NGh6CX/report.json) |

简报 Runner 首轮 10 通过、1 失败、0 跳过，fail-fast 使 12 项中的末项未运行。CLI 改为从公共模块导入时钟后，子进程夹具仍替换旧服务入口，未进入预期的冻结时间采集窗。修正替换位置后 12/12，保留真实进程间竞争及数据库断言。首次普通沙箱复验无法启动回环服务，终止该尝试后用专用端口完成以上测试。未重复执行无关全量矩阵，未更新视觉基准。

## 主要变更位置

- 前端共享时间、时钟和日期输入由 `src/utils/date.ts`、`src/composables/useBusinessClock.ts`、`src/stores/app.ts`、`src/utils/businessDatePicker.ts`、`BaseDatePicker.vue` 提供。习惯、任务、每日计划、历史、日历和简报沿用现行接口与公共组件。
- 问候和导航见 `WelcomeBanner.vue`、`DashboardView.vue`、`AppSidebar.vue`。隔离前端启动时的依赖配置见 `isolated-vite.mjs`。
- 后端日界与 UTC 转换见 `app/core/business_time.py`，由任务、历史、简报及隔离可测的命令入口共用。真实数据库未访问，现有表结构及迁移 SQL 继续使用。

## 后续范围

目标和长期计划的新建仍由发布门禁控制，留待 F-INT-02C。后续天气扩展可以在同一问候区域显示真实图标、气温和相应氛围，本轮只提供太阳和月亮。每日简报的应用逻辑和 CLI 统一按北京时间计算，专用 Windows 任务计划程序的既有安装／运行时区门禁继续有效，未动系统任务或生产配置。

## 下次启动

在仓库根目录执行以下命令，使用原账号打开固定验收地址。[固定验收首页](http://127.0.0.1:15732/) · [F-INT-01 启动及隔离说明](F_INT_01.md)

```powershell
.\backend\.venv\Scripts\python.exe -B backend/scripts/dev_isolated.py --review
```

## 关机前收尾

报告、截图和测试记录已保存，项目未暂存、提交或推送。已确认本轮测试进程及其回环端口退出。向核对过的固定验收控制台发出正常关闭信号后，Uvicorn 记录应用关闭完成，启动器退出，`15732` 和 `18732` 均停止监听。关机由 Windows 正常处理，使用 `shutdown.exe /s /t 0`，保留系统对未保存文件的处理流程。

## 用户原浏览器复现与修复

在用户已有的 Chrome 标签页和登录会话中复现。实际地址是 `15173`，后端监听 `18171`，通过无参数的通用隔离启动器运行。之前的验收覆盖 `15732` 上独立的 `--review` 配置。排障时从 `15173` 正在服务的 Vite 模块确认运行值为 `legacy` 和历史 `v1`。此时两项二级入口只有禁用文字、没有 `href`。点击均停留原 URL，直接打开 `/goals` 或 `/long-term-plans` 均回到 `/dashboard`，浏览器控制台没有相关错误。

通用隔离启动器的默认工作区改为 `core` 和历史 `v3`。明确选择兼容模式时仍默认使用 v1，独立的 `--review`、兼容回归和产品发布门禁继续沿用各自配置。使用相同通用配置重新启动原端口，保留原隔离 SQLite v17 和登录账号。[原库启动验证](../../../frontend/.e2e/live-planning-navigation/restart.json)

在同一 Chrome 标签页恢复原会话后，用鼠标分别进入两页，再直接访问两条 URL。列表 API 均返回 200，页面高亮正确。只读核对确认该账号的目标和长期计划各为 0 条，空列表是实库结果。隔离库的八张业务表在重启前后摘要一致。修复前、目标页和长期计划页的现场截图保存在当前对话的浏览器验证记录。

在 `backend` 运行 `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_dev_isolated.py`，7 项通过。前端源文件未改，按范围未重复运行生产构建和全量回归。当前 `15173` 与 `18171` 保持运行，待用户确认。
