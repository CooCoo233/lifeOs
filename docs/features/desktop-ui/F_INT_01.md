# F-INT-01 统一人工验收环境

2026-11-27 建立固定入口，供同一账号验收总览、习惯、每日计划、任务、目标、长期计划、历史记录和设置。隔离启动器负责选择模式、版本、端口与数据库，产品代码和发布门禁沿用现有实现。

## 启动

在仓库根目录执行：

```powershell
.\backend\.venv\Scripts\python.exe -B backend/scripts/dev_isolated.py --review
```

打开 [人工验收](http://127.0.0.1:15732/)，使用 [原本机验收账号](../../../frontend/.e2e/f-ui-02/review-access.txt)。前端固定为 `core`，历史固定使用 v3，后端仅监听回环 `18732`。数据库路径为 `.lifeos-dev/f-ui-02-review/lifeos-dev.sqlite`。已有库须通过 SQLite v17、开发库标记、外键和完整性验证。缺库时退出，原库由本机保管。启动前无需设置环境变量，前台运行时按 Ctrl+C 停止，重启后按需用同一账号重新登录。

F-AUDIT-01-FIX-B 后，隔离启动器按对外端口命名开发续期 Cookie。同一个浏览器可以并行登录 `15173` 和 `15732`，每个后端只续期自己的会话。配置在各实例下一次正常启动时生效，届时使用现有账号重新登录。原隔离库继续沿用。[双实例验证](../../audits/F_AUDIT_01.md#f-audit-01-fix-b)

## 原隔离库盘点

| 配置 | 未删除任务 | 已删除任务 | 习惯／打卡 | 独立日程 | 目标／长期计划 | 历史快照 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `f-ui-02-review` | 8 | 0 | 5／3 | 4 | 3／3 | 1 |
| `f-ui-02-compat` | 8 | 5 | 5／2 | 4 | 0／0 | 0 |
| `default` | 3 | 0 | 2／1 | 2 | 0／0 | 0 |

沿用新版验收库，其中还包括 3 个里程碑、3 个阶段、1 条任务安排和已保存的设置偏好。原兼容人工实例的端口 `15733` 已停用，各数据库分别保留，本轮无合并、覆盖或 Seed。通用隔离开发与兼容自动化各自使用原有独立数据库。真实开发库未读取、连接或迁移。

## 实测

- 在实际 `15732` 实例用原账号核对八页、工作区高亮、任务编辑入口、目标到长期计划的关联和阶段详情、每日任务安排及可打开的 v3 冻结快照。旧启动、新命令启动、同一命令再启动三次读取的业务 API 数据摘要一致。浏览器验证仅登录和读取验收数据，写操作由独立 Playwright 数据库覆盖。
- 1440×900 Chromium 实拍：[总览](../../../frontend/.e2e/f-int-01/dashboard.png) · [习惯](../../../frontend/.e2e/f-int-01/habits.png) · [每日计划](../../../frontend/.e2e/f-int-01/daily-plan.png) · [任务](../../../frontend/.e2e/f-int-01/tasks.png) · [目标](../../../frontend/.e2e/f-int-01/goals.png) · [长期计划](../../../frontend/.e2e/f-int-01/long-term-plans.png) · [历史记录](../../../frontend/.e2e/f-int-01/history.png) · [设置](../../../frontend/.e2e/f-int-01/settings.png)。
- 新版任务、目标、长期计划的创建，以及新建或取消任务安排、周期模板创建、设置导入和导出继续受现有门禁约束。兼容任务创建继续在 [兼容回归](../../../frontend/docs/E2E_TESTING.md#当前-schema-的兼容与-f3-验收) 范围内。保留 B1D-001 原延期记录。

启动器专项在 `backend/` 运行 `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_dev_isolated.py`，6 通过、0 失败、0 跳过。三套开发库的 v17、快速完整性、外键和关键业务表计数在切换前后均通过只读核对。

Playwright 在 `frontend/` 使用 `node tests/e2e/fixtures/v14_run.mjs <文件>`。按照下表设置 `VITE_LIFEOS_F3_MODE` 和对应夹具开关，每组使用独立测试库。

| 文件 | 模式与夹具 | 结果和覆盖范围 |
| --- | --- | --- |
| `core-pages.spec.ts` | `core`，默认夹具 | [3/3](../../../frontend/playwright-report/run-v14-xdZlZm/index.html)，任务身份、状态、并发冲突和创建门禁 |
| `core-workflow.spec.ts` | `core`，`LIFEOS_F3_WORKFLOW_FIXTURES=1` | [5/5](../../../frontend/playwright-report/run-v14-Zf5Xaf/index.html)，跨页关系、任务完成与回收恢复、冻结快照和写入恢复 |
| `compatibility.spec.ts` | `legacy`，默认夹具 | [7/7](../../../frontend/playwright-report/run-v14-xFYEO6/index.html)，旧协议、各版本快照读取和账号隔离 |
| `daily-execution.spec.ts` | `core`，`LIFEOS_F3_EXECUTION_FIXTURES=1` | [4/4](../../../frontend/playwright-report/run-v14-FzBXTO/index.html)，任务安排、习惯补记撤销、周期实例和日期边界 |

首轮将 `core-pages` 和 `core-workflow` 使用同一工作流夹具运行，5 通过、3 失败、0 跳过。三个页面用例在读取默认夹具的「共享目标」时失败。改用文档指定的默认夹具后 3/3 通过，未调整断言。以上是针对环境切换的专项，未复跑全量回归。
