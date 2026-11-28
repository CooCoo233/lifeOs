# LifeOS V1.0 F2-B 前端兼容底座验收

核对日期 2026-11-19（Asia/Shanghai）。状态为已实施，当前 v14 自动化验证通过，历史 v9／B1-D 复跑 BLOCKED，等待用户验收。F2-A 设计和 F2-B 主批次由用户在本会话分别批准。当前接续点为审核本记录。 [批准的 F2 设计](../architecture/LifeOS_V1_FRONTEND_F2_COMPATIBILITY_DESIGN.md) · [F1 审计](LIFEOS_V1_FRONTEND_AUDIT.md)

## 1. 实施记录

| 模块 | 已实施及边界 |
| --- | --- |
| API / DTO | 从工作区 FastAPI OpenAPI（内存引擎、不启动应用）与路由服务核对 v2/v3 线格式，新增版本资源类型及响应校验，复用现有 Bearer、续期和同源传输。无收据的五个 v2 创建入口关闭。旧 REL-004 创建键、命令 operation_id、条件写 expected_revision 各自保留。 |
| 错误与恢复 | 区分结构化错误、网络、超时和协议故障。对旧 Task 升级 409、D1 不兼容 406、D1 确定重复 409 按端点和准确正文识别。未知 D1 保存按日期查询，命令按原操作 ID 核对，使用原参数的重放需用户触发。普通写读回仅报告当前值，不能据此归属原请求。 |
| D1 / 展示 | 默认保留 v1。将前端环境变量 `VITE_LIFEOS_SNAPSHOT_API=v3` 显式设给已验证的 v14 环境后，新保存写 v3，读 v3 端点的 v1/v2/v3 按原版本解析。恢复和展示只使用冻结正文或其原投影。日详情按需读实时摘要，现有月历导航和旧统计入口保留。 |
| 日期、会话和缓存 | 新业务日和事件展示显式使用 Asia/Shanghai，旧设备日入口保留，B1D-001 延期边界不变。可变查询按会话、查询键和请求代次隔离；同日去重，关系、跨日改期和 Habit 撤销触发关联失效。跨标签页传模块脏信号。冻结记录不参与实时失效。 |
| 夹具 | 新增 v14 专用 runner、Chromium 配置和工作区内独占 SQLite 夹具，单 worker。监听前验证数据库路径、v14、标记、外键及完整性。旧夹具和历史报告保留。 |

## 2. 本轮验证

| 检查 | 实际结果 |
| --- | --- |
| 前端 `npm test` | **59/59**，原 52 项及新增 7 项，失败和跳过为 0。覆盖 401/404/406/409/410/422/503/502、结构化 detail、损坏头、断网、超时、畸形 JSON、错误成功码和非法 204。 |
| 前端 `npm run type-check`、`npm run build` | 两项退出 0。 |
| 后端 `.venv/Scripts/python.exe -B tests/run_isolated.py` | 隔离 SQLite **276/276**，失败、错误和跳过为 0。 |
| `npm run test:e2e:v14` | Chromium 最终 **6/6**，单 worker，无失败或跳过。最终本地报告 `frontend/playwright-report/run-v14-WaWEDb/index.html`。默认沙箱拒绝回环连接，正式测试使用已批准的隔离运行权限。早期运行的 UI 定位和测试会话问题已修正，保留原产物。 |
| D1 | Playwright 真实 HTTP 验证 **9/9** 存储版本与读取路径组合，及 v1 GET/POST 不兼容、跨账号 404、重复 409、三路径同日并发单条 201、源改名及删除后冻存值不变。375px／1440px 验证 v1/v2 查看和 v3 保存、丢失响应后核对，单次点击只提交一次。 |
| 日期 | Node 与 Chromium 验证 UTC 15:59:59／16:00:00 对应上海周日／周一。浏览器包括默认上海、UTC 与 America/Los_Angeles。月切换未发逐日请求，同一日期在途请求合并为 1 次。 |
| 缓存与会话 | Node 覆盖完成、重开、Habit 取消、关系变更、安排跨日、删除／恢复、冻结缓存和迟到响应。Chromium 用两个账号及两个标签页验证旧 Task 升级提醒及会话隔离。真实提交后丢响应使用同操作 ID 读回收据，定向撤销原 Habit 来源。 |
| 历史 v9 / B1-D | **BLOCKED**。仓库现有 refs、stash 和唯一工作区中未定位到与历史 B1-D 匹配的源码和依赖快照。HEAD 的迁移最多为 v5，实际工作区要求 v14。现有 B1-D 有报告、测试日志、浏览器产物及 SQLite 文件，这些工件无法替代完整可执行基线。未用当前后端代跑并宣称通过。 |

## 3. 实际文件清单

目录内名称相对各行路径。更新项目状态仅用于记录 F2-B 审核位置。

| 类别 | 文件 |
| --- | --- |
| 修改 · 前端配置及请求 | `frontend/package.json`、`frontend/src/config/api.ts`、`frontend/src/utils/apiClient.ts`、`frontend/src/utils/date.ts` |
| 修改 · Store / 视图 | `frontend/src/stores/` 下 `businessCacheSync.ts`、`historySnapshots.ts`、`tasks.ts`，以及 `frontend/src/views/HistoryView.vue` |
| 新增 · 类型和客户端 | `frontend/src/types/` 下 `historyV14.ts`、`planning.ts`、`recurrence.ts`、`recycleBin.ts`、`taskV2.ts`；`frontend/src/utils/` 下 `historyV14Api.ts`、`planningApi.ts`、`recurrenceApi.ts`、`recycleBinApi.ts`、`taskV2Api.ts`、`wire.ts`、`wireSchemas.ts` |
| 新增 · 恢复及投影 | `frontend/src/stores/` 下 `liveHistory.ts`、`operationRecovery.ts`、`versionedCache.ts`、`versionedWorkspace.ts`；`frontend/src/components/history/SnapshotDetail.vue` |
| 测试 | 修改 `frontend/tests/workspace.test.mjs`。新增 `frontend/playwright.v14.config.ts`、`frontend/tests/e2e-v14/compatibility.spec.ts`、`frontend/tests/e2e/fixtures/v14_database.py`、`frontend/tests/e2e/fixtures/v14_run.mjs`。 |
| 文档 | 修改 `frontend/docs/E2E_TESTING.md`、`docs/context/PROJECT_STATUS.md`；新增本验收记录。 |

## 4. Git 和后续边界

| 项目 | 实施前 | 实施后 |
| --- | --- | --- |
| 分支 / HEAD | feature/auth / e9c3764 | feature/auth / e9c3764 |
| 暂存文件 | 0 | 0 |
| 已跟踪修改 | 76 | 78 |
| 未跟踪文件（`-uall`） | 210 | 232 |

比对完整 porcelain 状态，已有条目保留。前端改动与验收文档均在授权范围。后端业务代码、迁移和真实库未操作；测试迁移仅在隔离文件内。经 `git diff --check` 与新增文件空白检查。回退前端写能力时仍须保留可读取 v2/v3 的包以兼容已经写入的数据。

待办为确认历史 v9／B1-D 可复现工件来源并独立复跑。五个 v2 创建入口继续关闭，收据扩展等待单独授权。Goal 导航、回收站 UI、月历交互和 F3 仍待批准。
