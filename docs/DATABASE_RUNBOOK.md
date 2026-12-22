# SQLite 备份、校验和恢复

当前应用目标为 SQLite v17。结构字典及联合约束见 [目标 Schema](DATABASE_SCHEMA.md)。固定人工验收、通用隔离开发、后端专用开发和自动化库各自隔离，见 [README](../README.md#隔离开发环境)。真实开发库的上次记录见 [项目状态](context/PROJECT_STATUS.md)，文档核对无需连接该文件。现有库版本不符时启动器拒绝启动，迁移、恢复或预置真实数据须按本手册分别获批。

适用于 LifeOS V1.0。当前源码目标是 SQLite **v17**。用 `python -m scripts.migrate --target-version` 查询；结果必须是 `17`。下面的隔离演练把带数据的 v5 样本升到 v17。历史 B-FIX-03 记录过当时目标为 v15 的演练，现行永久回归以 v17 为准。真实库的检查、迁移、恢复、换库和定期清理须按对应范围另行授权。本手册不授权对真实库执行这些命令。

## 隔离演练

在仓库 `backend/` 下运行。测试运行器只允许打开自己的临时根目录或内存库，拒绝外部路径、硬链接和附加数据库。测试生成带 `0x4C4F4532` 标记的 v5 数据库，不使用开发库副本。

```powershell
$env:PYTHON_DOTENV_DISABLED = '1'
$env:PYTHONUTF8 = '1'
$env:LIFEOS_ENV = 'test'
& './.venv/Scripts/python.exe' -B tests/run_isolated.py test_database_safety test_migrations test_isolated_sqlite
```

专项生成九张有数据的 v5 表，包括双账号、习惯、打卡、日程、任务、会话、快照及偏好。升级后使用原列逐行对账，包括 ID、归属、原 Task 状态投影及快照正文。专项在 v17 DDL 后注入中断，验证回滚至 v5 及备份可用，再从备份恢复到新路径并独立升级到 v17，用当前应用执行启动检查和业务读取。`migrate --check` 与带隔离标记的 `database_safety check` 均须通过。WAL 专项验证备份包含尚在 WAL 中的已提交记录。

现行演练对账包含 9 张表、11 条原始记录。原 ID、归属、字段及 v1 快照正文一致；旧 done Task 仍可按旧状态投影读出，完成时间保持未知。v17 DDL 后注入中断时，原文件字节与 v5 行记录均保持一致，升级前备份可读；目标严格校验失败同样回滚。恢复到新路径先通过 v5 检查，独立升级至 v17 后真实应用 lifespan、健康检查、Task 与 D1 API 读取通过。关键调用和断言见 [永久回归](../backend/tests/test_database_safety.py) 的 `test_v5_to_v17_rehearsal_accounting_restore_and_start` 与 `test_v17_interrupt_restores_pre_upgrade_schema_rows_and_bytes`。

## 操作命令与校验

下例只接受**明确选定并已存在的隔离 v5 样本**。先将样本路径放入当前终端的 `LIFEOS_ISOLATED_V5`。`--version` 指预期版本；省略时预期当前源码版本。目录应为当前用户控制，输出不可指向正在使用的目录或已有文件。

```powershell
if (-not $env:LIFEOS_ISOLATED_V5) { throw '请先指定已标记的隔离 v5 样本。' }
$lifeosSample = (Resolve-Path -LiteralPath $env:LIFEOS_ISOLATED_V5).Path
if ($lifeosSample -eq (Join-Path (Get-Location).Path 'lifeos.db')) { throw '演练不能使用开发库。' }
$lifeosDir = Join-Path ([IO.Path]::GetTempPath()) ("lifeos-rehearsal-" + [guid]::NewGuid())
$null = New-Item -ItemType Directory -Path $lifeosDir
$lifeosCopy = Join-Path $lifeosDir 'rehearsal-v5.sqlite'
$lifeosBefore = Join-Path $lifeosDir 'before-upgrade.sqlite'
$lifeosRestored = Join-Path $lifeosDir 'restored-v5.sqlite'
# 将 <python> 换成解释器的绝对路径，例如该仓库 backend 虚拟环境里的 python.exe。
# 不要把某一台电脑的用户目录写进命令或文档。
$lifeosPython = '<python>'
$env:PYTHON_DOTENV_DISABLED = '1'
$env:LIFEOS_ENV = 'test'
$lifeosTarget = & $lifeosPython -B -m scripts.migrate --target-version
if ($LASTEXITCODE -or $lifeosTarget -notmatch '^\d+$') { throw '无法确定目标版本。' }

& $lifeosPython -B -m scripts.database_safety check --database $lifeosSample --version 5
if ($LASTEXITCODE) { throw '样本版本、标记或完整性不符合演练要求。' }
& $lifeosPython -B -m scripts.database_safety backup --database $lifeosSample --output $lifeosCopy --version 5
if ($LASTEXITCODE) { throw '隔离备份失败。' }
& $lifeosPython -B -m scripts.database_safety check --database $lifeosCopy --version 5
if ($LASTEXITCODE) { throw '隔离源检查失败。' }
& $lifeosPython -B -m scripts.migrate --database $lifeosCopy --backup $lifeosBefore
if ($LASTEXITCODE) { throw '迁移失败，保留现场，勿自动重试。' }
& $lifeosPython -B -m scripts.migrate --database $lifeosCopy --check
if ($LASTEXITCODE) { throw '应用启动版本门禁未通过。' }
& $lifeosPython -B -m scripts.database_safety check --database $lifeosCopy --version $lifeosTarget
if ($LASTEXITCODE) { throw '迁移后验证失败，保留两个文件。' }
& $lifeosPython -B -m scripts.database_safety restore --database $lifeosBefore --output $lifeosRestored --version 5
if ($LASTEXITCODE) { throw '隔离恢复失败。' }
Get-FileHash -LiteralPath $lifeosBefore -Algorithm SHA256
```

两道检查不要混用。

- `python -m scripts.migrate --check` 等于应用启动门禁。它只核对当前版本和结构（ADR 0001）。启动、`check_db`、lifespan 和 `require_current_schema` **故意不**执行数据级 `PRAGMA foreign_key_check`，也不全表扫描外键违规。
- `python -m scripts.database_safety check` 是离线严格验收。它在同一只读快照中执行 `integrity_check` 和 `foreign_key_check`，并核对版本、标记、表、列、主键和非空、外键定义、必需 UNIQUE、CHECK、关键索引和触发器，再用该版本的迁移定义核验已存记录的 CHECK。数据级外键只出现在两处：迁移写事务提交之前，以及这条离线检查。

`database_safety check` 不写入数据库内容。它是 LifeOS 的严格验收：可拒绝核对不通过的手工改表。数据库标记表示环境归属约定，不是访问控制；默认要求测试标记，`--marker unmarked` 只接受值 0，限另行授权并确认未标记的库，不会修改标记。

成功返回 0；校验或文件错误返回 1，参数错误返回 2。常见原因：`version_mismatch`、`marker_mismatch`、`schema_mismatch`、`constraint_mismatch`、`index_mismatch`、`foreign_key_violation`、`integrity_failed`、`unreadable_database`、`destination_exists`、`backup_busy`、`file_error`。不会输出 SQL 参数、业务记录或驱动错误原文。

`scripts.database_safety backup` 复制提交后的数据并严格校验输出。`scripts.database_safety restore` 先严格核验输入备份，再校验新路径上的恢复文件。两者都使用独占创建。迁移 CLI 自动备份会按备份实际捕获的源版本验证，标记须为 0、测试隔离标记 `0x4C4F4532` 或 `dev_isolated` 隔离开发标记 `0x4C4F4445`；`database_safety` 检查后者时显式指定 `--marker dev-isolated`。历史未登记版本的 v0 备份检查完整性和外键，由 v1 迁移在写事务内检查允许的早期表布局。升级目标在写事务提交前完成严格验收，失败回滚并保留已验证的备份。升级过程要求停写，避免源库在备份完成与迁移开始之间继续接受业务写入。

恢复 v5 备份只得到 v5 文件。若验证当前应用，须在隔离目录把该恢复副本独立迁移至当前目标并运行读取烟测。若实际回退至 v5，须先准备和验收 v5 配套应用。

## 正式迁移前检查清单

1. 单独批准数据库绝对路径、迁移链、停写窗口和版本配套的回退应用。确认 Uvicorn（包括 reload 子进程）、Seed、任务和其他数据库写入者已停止。
2. 确认源库预期版本和标记，运行严格检查。备份到仓库外的受控目录，使用新名字和 SQLite Backup API；遇到 WAL 不要仅复制主文件，不要清除日志文件。备份含密码哈希、会话摘要和业务数据，禁止提交 Git 或对外共享。
3. 校验备份，记录版本、表数、关键表记录数、主键及归属对比和 SHA-256。在独立目录恢复并用匹配版本的应用验证可用性。标记为 0 的正式库仅在获批后显式使用 `--marker unmarked`；禁止把正式库改成隔离标记。
4. 使用现有迁移 CLI，指定**另一**个尚不存在的备份路径。保留第一份已验证备份。迁移后运行严格检查，并对比旧表结构、行及归属。全部成功后才按批准范围启动应用。

## 失败恢复

- **迁移未提交**：保留库、备份、日志和退出码，不重试，不手改 `user_version`。用原预期版本执行离线检查并与迁移前备份核对；原版本配套应用须另外验证才能恢复服务。
- **已提交但新应用不可用**：先停写并备份升级后的现场（含升级后的新增数据）。用 `restore` 把旧备份恢复到**全新路径**，再次检查，然后用旧版本配套应用核对。整理升级后的新增写入，再经授权切换配置。恢复命令不降级、不覆盖现有文件。
- **备份或恢复失败**：保留源和已有文件。工具只清理其本次新建、未通过验证的目标文件；异常终止留下的输出不视为有效备份。若已存在目标或 SQLite 日志文件，不接管它们。

## 定期清理

两条命令彼此独立，不要合成一个清理器。都要先通过 `require_current_schema`（当前为 v17）。版本或结构不符就拒绝，不改行。每次最多 500 条，可重复运行到删除数为 0。日志只含条数和异常类型名，不含摘要、令牌、密码或行内容。没有 HTTP 管理接口。不要在请求路径上做大批量清理。对真实库执行前须单独授权；下面的命令本身不会选择 `backend/lifeos.db`。

### 创建幂等

`python -m scripts.prune_idempotency --database <sqlite-绝对路径> [--batch-size 1..500]`

只把已过期行的请求摘要和响应正文置空，保留账号、操作、键和截止时间。至少每天运行一次。

### 认证会话

`python -m scripts.prune_auth_sessions --database <sqlite-绝对路径> [--batch-size 1..500]`

只删除 `auth_sessions.expires_at < 现在 - 7 天` 的会话。绝对期限未到的会话不删，即使已经撤销，以便退出后仍能识别该会话。到期未满 7 天的会话同样保留。`auth_refresh_uses` 随会话删除级联；会话已经不在、且自身 `expires_at` 也早于同一截止点的孤立行可以另删。不修改 `users` 或密码列。

### Windows 计划任务

脚本在 `backend/scripts/windows/`：`install_prune_task.ps1`、`run_prune_task.ps1`、`status_prune_task.ps1`、`uninstall_prune_task.ps1`。默认不注册。加上 `-Register` 也只注册为禁用的 S4U、`LeastPrivilege` 任务，名称是 `LifeOS-Prune-Maintenance-<当前用户 SID>`，每天 03:15（注册时的本地偏移）。启用任务是另一次操作，不在安装脚本里完成。

一次触发按顺序运行 `prune_auth_sessions`，然后 `prune_idempotency`。`-DatabasePath` 必须是绝对路径。包装器先在进程内调用 `require_current_schema`，不会因为文件名是某个固定库名而拒绝，也不会在省略路径时改用仓库里的相对数据库。日志目录是 `%LOCALAPPDATA%\LifeOS\Logs\Prune`，展开后写入任务定义。把下面的占位符换成实际绝对路径，不要写死某一台电脑的用户目录。

```powershell
$DatabasePath = '<sqlite-绝对路径>'
& '<仓库>\backend\scripts\windows\install_prune_task.ps1' -DatabasePath $DatabasePath
& '<仓库>\backend\scripts\windows\status_prune_task.ps1'
& '<仓库>\backend\scripts\windows\uninstall_prune_task.ps1' -WhatIf
```

实现见[离线工具](../backend/scripts/database_safety.py)、[迁移 CLI](../backend/scripts/migrate.py)、[幂等清理](../backend/scripts/prune_idempotency.py)、[会话清理](../backend/scripts/prune_auth_sessions.py)、[隔离验收测试](../backend/tests/test_database_safety.py)。迁移历史见 [ADR 0001](adr/0001-sqlite-versioned-migrations.md)。
