# Daily Brief 调度运维手册

本手册交付 T006-C 的 Windows 隔离任务配置。T006-D 获批后再注册和运行验收任务；正式启用及真实库升级须独立批准。本批脚本始终拒绝真实库及未标记的 SQLite 文件。

## Windows 任务与权限

| 项目 | 实际配置 |
| --- | --- |
| 任务 | 计划程序根目录下 `LifeOS-DailyBrief-Isolated-<当前用户 SID>`，单个每日触发；注册时禁用 |
| 时间 | Windows 必须是 `China Standard Time`；XML 明确写下一次 `06:00:00+08:00`，之后每天一次。Runner 仍按北京时间日期判定，只能补当天 |
| 账户 | 当前 Windows 用户 SID，`S4U`，`LeastPrivilege`。不提权、不请求或保存密码、不自动切换登录方式 |
| 调度 | `StartWhenAvailable=true`、`IgnoreNew`、`WakeToRun=false`、无需网络、无失败自动重试、执行上限 `PT15M`；设备已运行时允许使用电池，不主动唤醒 |
| 执行 | Windows PowerShell 非交互包装器；固定 venv 解释器、`backend/` 工作目录、已审核本地素材池和显式的绝对数据库路径 |

安装和运行时均检查时区。时区不符就停止，不修改系统设置；请改用已经采用中国标准时间的验收主机，或另行评审跨时区部署配置。首轮使用 S4U 是因为不访问网络：该登录方式不保存密码，且不能访问网络或加密文件。项目、素材、日志和 SQLite 均应位于权限正确的本地固定盘，脚本拒绝 EFS 或重解析路径。实际批处理登录权和读写权限取决于本机策略，必须在 T006-D 以任务身份验证。注册报错时先查任务状态、Task Scheduler 的账户权限和批处理登录策略；不要自动改用密码登录、提高权限或修改组策略。[S4U 登录类型](https://learn.microsoft.com/en-us/windows/win32/taskschd/principal-logontype) · [触发偏移](https://learn.microsoft.com/en-us/windows/win32/taskschd/trigger-startboundary)

## 预览、检查和卸载

以下命令从仓库根目录调用。先将 `$isolatedDb` 设为另行批准的、**已存在**的隔离 v8 文件绝对路径。应使用受当前账户控制的持久本地目录，以便注销后仍可访问。

```powershell
& './backend/scripts/windows/install_daily_brief_task.ps1' -DatabasePath $isolatedDb
& './backend/scripts/windows/status_daily_brief_task.ps1'
```

第一条默认只输出禁用 XML：标准库用 SQLite URI `mode=ro` 校验实际路径、版本 8 和 `application_id=0x4C4F4532`，不创建或迁移数据库，不启动 Runner。第二条依当前 SID 查看是否存在、是否启用、下一次和上次运行、结果码、运行账户和已注册的 Python、数据库及日志路径；它不连接 SQLite。数据库 guard 拒绝 `lifeos.db` 文件名、软链接/重解析路径和多链接文件；包装器每次运行前再次验证。以运行账户限制目标目录的写入者，避免验证后的文件被并发替换。Runner 执行时另有完整 schema 校验。

给第一条追加 `-Register` 会以 T006-C 的当前用户隔离名称注册，**本轮 T006-D 不调用这个分支**，只允许专用名 `LifeOS-DailyBrief-T006D-TEST`。注册流程先请求 Windows 校验 XML，提交的定义初始禁用；不覆盖同名其他任务，也不创建正式任务。[任务定义注册接口](https://learn.microsoft.com/en-us/windows/win32/taskschd/taskfolder-registertask)

卸载也只作用于当前 SID 的、带归属标记的禁用且未运行任务。可以用 `-WhatIf` 先查看操作；实际执行会请求确认。它不会删除或更改数据库、日志、源码或其他任务。

```powershell
& './backend/scripts/windows/uninstall_daily_brief_task.ps1' -WhatIf
```

## 日志及诊断

- 安装时将当前用户的 `%LOCALAPPDATA%\LifeOS\Logs\DailyBrief\` 展开为绝对路径写入动作。每次运行写一个 UTF-8 JSONL 文件 `brief-<UTC 时间>-<随机 ID>.jsonl`。正常时原样保存通过校验的 Runner JSON。无合法结果时写受控故障记录；不保存原始 stdout、stderr、异常或认证信息。
- 每次写入结果后按 UTC 修改时间删除超过 30 天的包装器命名日志，不递归，不删除其他文件名和重解析文件。任务长期不运行时清理在下次运行发生，历史简报不受影响。
- 正常保留 [Runner 退出码](DESIGN.md#t006-b-统一-runner)。额外的包装器退出码为 `30` 配置或隔离预检被拒、`31` 无法启动或成功退出但结果无效、`32` Runner 成功但日志写入或清理失败；已有非零 Runner 退出码优先保留。先查状态脚本的 LastTaskResult，再查对应 JSON。没有文件时查任务是否真正启动、PowerShell 执行策略及日志目录权限；不要按原始错误输出开启不受控记录。

## T006-D 隔离验收

1. 核对独立持久 v8 库的真实路径、标记、完整性和外键。预览配置，注册后确认禁用、S4U、绝对路径、上海 06:00、补跑、不唤醒及无重试。验证重复安装仍是同一个任务。
2. 按 D 授权仅启用测试任务。分别在登录和注销条件下验证读素材、写日志、发布、进程退出以及任务结果码；检查任务的下次运行时间对应上海 06:00。缺少批处理权限或 S4U 无法访问本地路径时停止，不切换密码模式。
3. 在隔离环境复核未主动唤醒、开机或恢复后只补当天、重复启动不重复发布。Windows 错过触发后的启动可能有排队延迟；不要把即时补跑当成保证。[StartWhenAvailable](https://learn.microsoft.com/en-us/windows/win32/taskschd/tasksettings-startwhenavailable)
4. 从任务状态、JSON 日志和同一隔离库核对结果。确认禁用测试任务并按批准范围决定是否卸载；不运行针对真实开发库的任务。

### T006-D 实际验收记录

2026-11-17 已启动真实 Windows 验收。标准会话中的 Task Scheduler 服务运行正常，读取根任务和原生校验 XML 成功。非提权当前用户以 S4U、无密码创建禁用临时任务时，服务返回 `0x80070005 E_ACCESSDENIED`。这是实际注册失败，不是 XML 校验失败；错误不足以确认是任务文件夹权限还是账户策略。随后查询确认本轮任务未创建、未残留，也未创建已知的正式任务。状态与证据见[验收台账](TASKS.md#t006-d-验收证据)。

T006-D2 的清理已完成。用户在原账户的管理员 PowerShell 中核对 SID 和管理员权限，确认 `\LifeOS-DailyBrief-T006D-ADMIN-TEST` 为 `Disabled` 后精确删除；再次精确查询确认不存在，输出 `DELETE_VERIFIED`。[D2 清理证据](TASKS.md#t006-d2-管理员注册对照)

T006-D3 已通过一次真实 Scheduler 手动启动专项，验收关闭。专用任务通过 S4U、`LeastPrivilege`、无触发器和禁用唤醒核验；Runner 仅使用本地排序和隔离 v8 库。首次发布 4 条，第二次新增 0 条且数据库指纹不变；两次均退出 0。[D3 报告与日志位置](TASKS.md#t006-d3-实际运行验收)

`\LifeOS-DailyBrief-T006D3-RUN-TEST` 已确认禁用并保留，删除须另行授权。不要重跑本轮脚本。真实 06:00 触发、注销执行、关机补跑、生产启用和数据库迁移另行处理。

## 云端迁移

Linux 不复制这些 PowerShell 脚本。使用同一 [Python CLI](DESIGN.md#t006-b-统一-runner)，显式指定已批准的 v8 文件、本地素材路径和 `--trigger scheduled --format json --ranking local`。例如由 systemd timer 按 `OnCalendar=*-*-* 06:00:00 Asia/Shanghai` 触发，`Persistent=true` 允许补触发；日志交由 journald 或同类日志系统配置 30 天保留。共享 SQLite 的 API 与 Runner 使用同一受控本地文件，不能用不同副本代替。[systemd.timer](https://www.freedesktop.org/software/systemd/man/latest/systemd.timer.html)
