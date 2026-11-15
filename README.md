# LifeOS

LifeOS 是个人习惯、每日计划、任务和历史记录管理工具，也是一个软件工程实践项目。前端使用 Vue 3、TypeScript、Vite、Pinia 与 Ant Design Vue，后端使用 FastAPI、SQLAlchemy 与 SQLite。

- 登录、习惯、打卡和每日计划接入真实 API。
- Dashboard 和 History 聚合习惯、计划及会话任务。任务、手动历史快照及周起始偏好随会话重置。
- `LifeOS/` 为只读参考项目。当前实现、验收证据与限制见 [项目状态](docs/context/PROJECT_STATUS.md)。

## 本地运行

按依赖清单准备 Python 3.11+ 和 Node.js。使用仓库锁文件安装前端依赖。以下是 Windows PowerShell 示例，前后端分别在各自目录运行。

后端首次运行时创建虚拟环境并安装依赖。新版应用要求 SQLite v3。真实开发库目前为 v2，升级需另行授权。可用独立新库进行开发验证，步骤见[升级与恢复说明](docs/BACKEND_API_CONTRACT.md#开发库升级和恢复迁移操作手册)。

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

前端：

```powershell
cd frontend
npm ci
npm run dev
```

Vite 默认将同源 `/api` 转发到 `http://127.0.0.1:8000`。本地联调和数据边界见 [工程手册](docs/ENGINEERING.md)。服务启动后可用 `GET /api/health` 检查健康，并在 FastAPI 的 `/docs` 查看实时 OpenAPI。已接入的端点和调用方见 [架构文档](docs/ARCHITECTURE.md)。

## 测试与交接

- 前端目录内可运行 `npm test`、`npm run type-check`、`npm run build`。
- Playwright 使用独立 SQLite、固定数据和 Chromium。浏览器安装、E2E 命令及候选审核见 [E2E 测试手册](frontend/docs/E2E_TESTING.md)。
- 新 Codex 对话先遵守 [AGENTS.md](AGENTS.md)，从[上下文入口](docs/context/README.md)按任务加载。正式接手读[交接记录](docs/context/CODEX_HANDOFF.md)与[路线图](docs/context/DEVELOPMENT_ROADMAP.md)。
