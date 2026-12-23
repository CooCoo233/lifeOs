# 只读依赖扫描护栏

本轮只做只读扫描与基线报告，不阻断构建或测试。

## 规则依据

- 前端/手机端模块边界：docs/ENGINEERING.md 第 3 节
  - 依赖由页面和业务交互向数据与基础能力流动
  - 通用 UI（components）不导入业务 store
  - store 不导入页面或组件
  - 纯工具和类型不依赖视图、store 或网络
  - 请求层通过入口注入会话读取，避免反向引用 auth store
- 后端分层：docs/ARCHITECTURE.md
  - Router 编排；Schema 校验；Service 事务与规则；Model 映射结构
  - 未设独立 Repository；本扫描不发明更严的仓库层规则

## 保守可核对规则（本基线）

### Python（backend/app）

| 规则 ID | 禁止方向 | 说明 |
| --- | --- | --- |
| py.models_upward | models -> routers/services/schemas | Model 只映射数据 |
| py.schemas_upward | schemas -> routers/services | Schema 不编排业务 |
| py.services_upward | services -> routers | Service 不依赖 HTTP 层 |
| py.db_upward | db -> routers/services/schemas | 迁移/连接不依赖上层 |
| py.core_upward | core -> routers/services/schemas/models/db | 核心配置保持底层 |

允许且不记违规：routers -> *、services -> models/schemas/db/core、models -> db（仓库内已有大量既有用法）、同层互引。

### Frontend / Mobile（*/src）

| 规则 ID | 禁止方向 | 说明 |
| --- | --- | --- |
| fe.components_to_stores | components -> stores | ENGINEERING：通用 UI 不导入业务 store |
| fe.stores_to_ui | stores -> views/layouts/components | store 不导入页面或组件 |
| fe.types_upward | types -> views/layouts/components/stores/composables/router/mobile | 纯类型不依赖 UI/状态 |
| fe.utils_upward | utils -> views/layouts/components/stores/composables/router/mobile | 纯工具/请求层不反向依赖 UI/store |

手机端将 mobile/ 目录视为页面层（等同 views）：mobile -> stores 允许；components -> stores 仍禁止。

## 用法

```bash
python backend/tools/dependency_scan/scan_dependencies.py
python backend/tools/dependency_scan/scan_dependencies.py --json backend/tools/dependency_scan/baseline.json
```

默认扫描根：

- Python: <repo>/backend/app
- Frontend: <repo>/frontend/src（若缺失则只读 sibling lifeos-batch1-frontend/src）
- Mobile: <repo>/mobile/src（若缺失则只读 sibling lifeos-batch1-mobile/src）

退出码恒为 0（只读报告，不强制阻断）。
