# 技术决策记录（ADR）

用于记录影响多个模块或长期维护成本的技术取舍，例如替换认证方式、引入持久化或改变共享数据契约。普通实现细节留在代码与任务变更说明。现有架构见 [ARCHITECTURE.md](../ARCHITECTURE.md)。

确认决策后使用 `NNNN-short-title.md`（四位顺序编号）创建记录，并在相关架构章节链接。只有能从源码、已有文档或明确讨论核实的背景和原因才可写入。若历史原因缺失，可标注未知。方案被替代时更新状态并链接新旧记录。

决策是否采纳与某个环境是否部署分别记录；采纳 ADR 不等于授权执行迁移。未获批准的独立提案不能标为已采纳。

- [0001 使用显式 SQLite 版本迁移](0001-sqlite-versioned-migrations.md)：已采纳。
- [0002 Cookie 会话与 Refresh Token 轮换](0002-cookie-refresh-sessions.md)：已采纳。
- [0003 宽限期内幂等重放刷新](0003-grace-window-idempotent-refresh.md)：已采纳。直接前一代在 5 秒内重发当前 Cookie；不改变 ADR 0002 的窗口外撤销。
- [0004 新签发 JWT 绑定会话，旧每日 Plan PATCH 可选版本](0004-jwt-sid-and-optional-plan-revision.md)：已采纳并实现。新 Access JWT 带 `sid`；旧每日 Plan 的 `expected_revision` 可选。不改变 ADR 0003 的宽限期重放。

## 模板

```markdown
# NNNN 决策标题

- 状态：提议 / 已采纳 / 已废弃 / 已替代
- 日期：YYYY-MM-DD

## 背景

当前约束、需要解决的问题及相关源码、文档或讨论。

## 决策

采用的方案、适用边界和生效条件。

## 考虑过的方案与选择原因

列出实际考虑过的方案和关键取舍。历史原因缺失时标注未知。

## 影响与代价

受影响模块、兼容性、迁移或回滚方式及验证条件。
```
