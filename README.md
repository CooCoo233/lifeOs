# LifeOS

LifeOS 是个人习惯、每日计划、任务和历史记录管理工具，也是一个软件工程实践项目。前端使用 Vue 3、TypeScript、Vite、Pinia 与 Ant Design Vue，后端使用 FastAPI、SQLAlchemy 与 SQLite。

- 新版工作区包含总览、习惯、每日计划、任务、目标、长期计划、历史和设置。任务与规划实体的已开放创建、联动及服务端历史使用真实 API。[应用架构与模式](docs/ARCHITECTURE.md)
- 人工验收实例按账号保存业务数据、快照和偏好。目标 Schema v17 的字段、外键与索引见[数据库结构](docs/DATABASE_SCHEMA.md)。
- `LifeOS/` 为只读参考项目。当前实现、验收证据与限制见 [项目状态](docs/context/PROJECT_STATUS.md)。

## 本地运行

按依赖清单准备 Python 3.11+ 和 Node.js。以下命令适用于 Windows PowerShell。

### 隔离开发环境

首次在仓库根目录安装依赖。已有环境可跳过此步骤。

```powershell
python -m venv backend/.venv
.\backend\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r backend/requirements.txt
npm --prefix frontend ci
```

#### 固定人工验收入口

从仓库根目录执行：

```powershell
.\backend\.venv\Scripts\python.exe -B backend/scripts/dev_isolated.py --review
```

打开 [LifeOS 人工验收](http://127.0.0.1:15732/)。启动器固定使用新版功能模式、历史快照 v3 和后端端口 `18732`。沿用 `.lifeos-dev/f-ui-02-review/lifeos-dev.sqlite` 和原验收账号，[本机登录资料](frontend/.e2e/f-ui-02/review-access.txt) 由 Git 忽略。原库缺失或版本不匹配时启动失败，避免无意间使用空库。前台运行时可按 Ctrl+C 停止，重启后按需用同一账号重新登录。

兼容模式继续用于 [自动化回归](frontend/docs/E2E_TESTING.md#当前-schema-的兼容与-f3-验收)。人工验收库和回归库相互独立。[切换与数据核验](docs/features/desktop-ui/F_INT_01.md)

#### 方式 A：通用隔离开发，前后端一起启动

从仓库根目录执行。

```powershell
.\backend\.venv\Scripts\python.exe -B backend/scripts/dev_isolated.py
```

就绪后打开 [LifeOS](http://127.0.0.1:15173/)，首次使用注册隔离账号。通用隔离开发默认启动新版工作区和历史快照 v3，可从侧栏访问目标与长期计划。在同一终端按 Ctrl+C 停止两个服务。后端健康检查位于 `http://127.0.0.1:18171/api/health`，OpenAPI 页面位于 `http://127.0.0.1:18171/docs`。

默认配置的业务数据保存在 `.lifeos-dev/default/lifeos-dev.sqlite`，重启后可继续使用。

使用 `--profile` 启动独立的开发库。默认端口占用时，可同时指定两个端口：

```powershell
.\backend\.venv\Scripts\python.exe -B backend/scripts/dev_isolated.py --profile sandbox --frontend-port 15273 --backend-port 18271
```

#### 方式 B：只启动后端

从 `backend/` 执行。此模式只需要 Python 依赖。

```powershell
.\.venv\Scripts\python.exe -B -m scripts.dev_isolated --backend-only
```

默认端口为 `8001`。[健康检查](http://127.0.0.1:8001/api/health) · [OpenAPI 文档](http://127.0.0.1:8001/docs)

如果 8001 已被占用，可在命令末尾加 `--backend-port 28701`，并用该端口访问健康检查和文档。

默认数据库为仓库下的 `.lifeos-dev/_backend/default/lifeos-dev.sqlite`。这个目录与方式 A 的数据库独立，同名账号需要分别注册。可用 `--profile` 切换后端专用库。修改代码后按 Ctrl+C 停止并重启。

两种方式均由启动器覆盖 `DATABASE_URL` 并禁用后端 `.env` 加载。启动器在迁移前打印并核对 SQLite 绝对路径，只初始化全新开发库，对已有库执行只读校验。版本不匹配时，可用新的配置名继续开发，或按迁移手册显式备份并迁移该隔离库。Playwright 使用 `frontend/.e2e/` 下的独占测试库，后端自动化使用系统临时目录。

隔离启动器用对外端口区分开发续期 Cookie。通用和固定实例如仍在使用变更前的进程，各自在下次正常启动后加载新 Cookie 名称，并用原隔离账号重新登录。原数据库沿用。现场复验状态见 [F-AUDIT-01-FIX-B](docs/audits/F_AUDIT_01.md#f-audit-01-fix-b)。

### 真实数据环境

`backend/lifeos.db` 是真实开发库。直接运行 `python -m uvicorn app.main:app` 会先读取进程环境，再尝试 `.env`。两处都缺少 `DATABASE_URL` 时会使用真实开发库。日常开发请执行方式 A 或 B。当前源码的目标版本可在 `backend/` 运行 `python -m scripts.migrate --target-version` 查询。真实库迁移、恢复和切换须独立授权，按 [SQLite 运维手册](docs/DATABASE_RUNBOOK.md) 执行。

## 生产运行

从 `backend/` 通过 `python -m scripts.serve_production --cert <证书链文件> --key <私钥文件>` 启动。启动器要求在服务进程环境里设置 `LIFEOS_ENV=production`，正式配置需提供由安全随机源生成的独立签名密钥、精确 HTTPS Origin 和显式 SQLite 绝对文件路径。证书与私钥由部署方提供和维护。使用单 worker、直接 TLS，默认绑定回环 8443。前端发布仍需要已验证的同源 HTTPS 路由。配置、资源限制和拓扑边界见[认证部署约束](docs/adr/0002-cookie-refresh-sessions.md)。

## 测试与交接

- 后端测试使用 `requirements-test.txt`。已验证的平台、依赖核对、安全公告与更新流程见[后端依赖](docs/BACKEND_DEPENDENCIES.md)。
- 在 `backend/` 设置 `LIFEOS_ENV=test` 和 `PYTHON_DOTENV_DISABLED=1`，运行 `./.venv/Scripts/python.exe -B tests/run_isolated.py`。测试 runner 独立创建、迁移并限制 SQLite 路径，业务联调继续使用上节独立的开发库。
- 前端目录内可运行 `npm test`、`npm run type-check`、`npm run build`。
- Playwright 使用独立 SQLite、固定数据和 Chromium。浏览器安装、E2E 命令及候选审核见 [E2E 测试手册](frontend/docs/E2E_TESTING.md)。
- 新 Codex 对话先遵守 [AGENTS.md](AGENTS.md)，从[上下文入口](docs/context/README.md)按任务加载。正式接手读[交接记录](docs/context/CODEX_HANDOFF.md)与[路线图](docs/context/DEVELOPMENT_ROADMAP.md)。
