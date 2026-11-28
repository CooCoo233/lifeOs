[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$scripts = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\scripts\windows'))
. (Join-Path $scripts 'daily_brief_task_common.ps1')

function Check($condition, [string]$message) {
    if (-not $condition) { throw $message }
}

function Check-Throws([scriptblock]$Code, [string]$Name) {
    $threw = $false
    try { $null = & $Code } catch { $threw = $true }
    Check $threw "Expected rejection: $Name"
}

$entrypoints = @(Get-ChildItem -LiteralPath $scripts -Filter '*.ps1' -File)
foreach ($file in $entrypoints) {
    $tokens = $null
    $errors = $null
    $null = [Management.Automation.Language.Parser]::ParseFile($file.FullName, [ref]$tokens, [ref]$errors)
    Check ($errors.Count -eq 0) "Syntax failed: $($file.Name): $errors"
}
Write-Output "PASS syntax ($($entrypoints.Count) scripts)"

$root = [IO.Path]::GetFullPath((Join-Path ([IO.Path]::GetTempPath()) ('LifeOS-C-test-' + [guid]::NewGuid().ToString('N'))))
$null = [IO.Directory]::CreateDirectory($root)
try {
    $identity = Get-BriefIdentity
    Assert-BriefTimeZone
    Check-Throws { Assert-BriefTimeZone 'Pacific Standard Time' } 'foreign time zone'
    Check-Throws { Get-BriefLocalPath 'relative.sqlite' } 'relative path'
    Check-Throws { Get-BriefLocalPath '\\example\share\data.sqlite' } 'network share'
    $fixture = Join-Path $root 'isolated & sample # data.sqlite'
    $config = Get-BriefConfig $fixture

    # A disposable PRAGMA probe, not a LifeOS schema, registered task or collection target.
    $code = 'import sqlite3,sys; db=sqlite3.connect(sys.argv[1]); db.execute("PRAGMA user_version=8"); db.execute("PRAGMA application_id=1"); db.close()'
    $result = Invoke-BriefPython $config.Python @('-I', '-B', '-c', $code, $fixture)
    Check ($result.ExitCode -eq 0) 'Could not create temporary SQLite probe'
    Check-Throws { Assert-BriefDatabase $config.Python $fixture } 'wrong marker'
    $code = $code.Replace('application_id=1', 'application_id=' + [string]0x4C4F4532)
    $result = Invoke-BriefPython $config.Python @('-I', '-B', '-c', $code, $fixture)
    Check ($result.ExitCode -eq 0) 'Could not set correct marker on probe'
    Assert-BriefDatabase $config.Python $fixture
    $wrong = Join-Path $root 'older.sqlite'
    $result = Invoke-BriefPython $config.Python @('-I', '-B', '-c', $code.Replace('version=8', 'version=5'), $wrong)
    Check ($result.ExitCode -eq 0) 'Could not create isolated wrong-version probe'
    Check-Throws { Assert-BriefDatabase $config.Python $wrong } 'wrong database version'
    # Never inspect or open the actual repository database in this check.
    Check-Throws { Assert-BriefDatabase $config.Python (Join-Path $root 'lifeos.db') } 'protected basename'
    Check-Throws { Assert-BriefDatabase $config.Python (Join-Path $root 'missing.sqlite') } 'missing database'
    Check (-not [IO.File]::Exists((Join-Path $root 'missing.sqlite'))) 'Guard created a missing database'
    Write-Output 'PASS read-only guard, venv, path quoting and Shanghai time-zone gate'

    $installer = Join-Path $scripts 'install_daily_brief_task.ps1'
    $before = Get-FileHash -LiteralPath $fixture
    $xml = & $installer -DatabasePath $fixture
    Check ((Get-FileHash -LiteralPath $fixture).Hash -eq $before.Hash) 'Preview changed its database'
    $static = New-BriefTaskXml $identity $config ([DateTimeOffset]::Parse('2026-11-17T00:00:00+00:00'))
    [xml]$document = $static
    Check ($document.Task.Triggers.CalendarTrigger.StartBoundary -eq '2026-11-18T06:00:00+08:00') 'Wrong daily start'
    Check ($document.Task.Triggers.CalendarTrigger.ScheduleByDay.DaysInterval -eq '1') 'Wrong daily interval'
    Check ($document.Task.Principals.Principal.UserId -eq $identity.Sid) 'Wrong current account'
    Check ($document.Task.Principals.Principal.LogonType -eq 'S4U' -and $document.Task.Principals.Principal.RunLevel -eq 'LeastPrivilege') 'Wrong logon/privilege'
    Check ($document.Task.Settings.Enabled -eq 'false' -and $document.Task.Settings.AllowStartOnDemand -ne 'true') 'Task enabled'
    Check ($document.Task.Settings.StartWhenAvailable -eq 'true' -and $document.Task.Settings.MultipleInstancesPolicy -eq 'IgnoreNew') 'Wrong scheduling policy'
    Check ($document.Task.Settings.ExecutionTimeLimit -eq 'PT15M' -and -not $document.Task.Settings.RestartOnFailure) 'Wrong timeout or restart'
    Check ($document.Task.Settings.WakeToRun -eq 'false' -and $document.Task.Settings.RunOnlyIfNetworkAvailable -eq 'false') 'Wrong wake/network policy'
    Check ($document.Task.Actions.Exec.WorkingDirectory -eq $script:BriefBackend -and
        $document.Task.Actions.Exec.Arguments.Contains('"' + $config.Database + '"')) 'Wrong action or database quoting'
    # Native XML parser on a detached definition; no Connect, RegisterTask or Run.
    $service = New-Object -ComObject 'Schedule.Service'
    $definition = $service.NewTask(0)
    $definition.XmlText = $xml
    Check ($definition.Principal.LogonType -eq 2 -and -not $definition.Settings.Enabled) 'Native definition differs'
    Write-Output 'PASS default preview and detached native task XML validation'

    $fake = [pscustomobject]@{ Tasks = @(); Writes = [Collections.Generic.List[int]]::new(); Xml = '' }
    $fake | Add-Member ScriptMethod GetTasks { param($flags) $this.Tasks }
    $fake | Add-Member ScriptMethod RegisterTask {
        param($name, $body, $flags, $sid, $password, $logon, $sddl)
        Check ($null -eq $password -and $logon -eq 2) 'Password fallback or wrong logon'
        $this.Writes.Add($flags)
        if ($flags -ne 1) {
            $this.Xml = $body
            $this.Tasks = @([pscustomobject]@{
                Name = $name; Enabled = $false; State = 1
                Definition = [pscustomobject]@{
                    Principal = [pscustomobject]@{ UserId = $sid; LogonType = 2 }
                    RegistrationInfo = [pscustomobject]@{ Description = $script:BriefOwnerTag }
                }
            })
        }
    }
    Register-BriefDisabledTask $fake $identity $static
    Register-BriefDisabledTask $fake $identity $static
    Check (($fake.Writes -join ',') -eq '1,34,1,36' -and $fake.Tasks.Count -eq 1) 'Duplicate or unvalidated task'
    $fake.Tasks[0].Enabled = $true
    Check-Throws { Register-BriefDisabledTask $fake $identity $static } 'replace enabled task'
    Check-Throws { Assert-BriefTaskInactive (Get-OwnedBriefTask $fake $identity) } 'uninstall enabled task'
    $fake.Tasks[0].Definition.RegistrationInfo.Description = 'unrelated'
    Check-Throws { Get-OwnedBriefTask $fake $identity } 'uninstall unrelated task'
    Write-Output 'PASS mocked repeat registration and uninstall ownership guards'

    $safe = '{"schema_version":1,"event_id":"20c40938-185d-4268-af61-10495c28683c","brief_date":"2026-11-17","timezone":"Asia/Shanghai","action":"collect","trigger_source":"scheduled","started_at":"2026-11-16T22:00:00+00:00","outcome":"published","sorting_mode":"local","published_item_count":2,"failure_category":null,"finished_at":"2026-11-16T22:00:01+00:00","duration_ms":1000}'
    Check ((Get-ValidatedBriefResult $safe) -ceq $safe) 'Valid JSON was not preserved'
    Check (-not (Get-ValidatedBriefResult ($safe.Replace('null', '"synthetic-secret"')))) 'Unsafe string accepted'
    Check (-not (Get-ValidatedBriefResult ($safe + "`nraw traceback"))) 'Multiline output accepted'
    $resolved = Resolve-BriefRunnerOutput ([pscustomobject]@{ Stdout = $safe; ExitCode = 5 })
    Check ($resolved.Line -ceq $safe -and $resolved.ExitCode -eq 5) 'Runner exit code lost'
    $resolved = Resolve-BriefRunnerOutput ([pscustomobject]@{ Stdout = 'raw error'; ExitCode = 0 })
    Check (-not $resolved.Line -and $resolved.ExitCode -eq 31) 'Invalid success output passed'
    $log = Join-Path $root 'LifeOS\Logs\DailyBrief'
    $now = [datetime]::UtcNow
    Write-BriefResultFile $log $safe $now.AddDays(-31)
    $old = Get-ChildItem -LiteralPath $log -File | Select-Object -First 1
    $old.LastWriteTimeUtc = $now.AddDays(-31)
    $unrelated = Join-Path $log 'keep.jsonl'
    [IO.File]::WriteAllText($unrelated, 'keep')
    [IO.File]::SetLastWriteTimeUtc($unrelated, $now.AddDays(-31))
    Write-BriefResultFile $log $safe $now
    Check (-not [IO.File]::Exists($old.FullName) -and [IO.File]::Exists($unrelated)) 'Retention scope mismatch'
    $fresh = @(Get-ChildItem -LiteralPath $log -Filter 'brief-*.jsonl' -File)
    Check ($fresh.Count -eq 1 -and [IO.File]::ReadAllText($fresh[0].FullName).Trim() -ceq $safe) 'Fresh log missing'
    Write-Output 'PASS safe JSON preservation and scoped 30-day retention'

    $shell = Join-Path ([Environment]::SystemDirectory) 'WindowsPowerShell\v1.0\powershell.exe'
    $wrapper = Join-Path $scripts 'run_daily_brief_task.ps1'
    $rejected = & $shell -NoProfile -NonInteractive -File $wrapper -PythonPath $config.Python -DatabasePath (Join-Path $root 'lifeos.db') -LogDirectory $log
    Check ($LASTEXITCODE -eq 30 -and ($rejected | ConvertFrom-Json).wrapper_failure -eq 'isolated_configuration_rejected') 'Wrapper did not abort before Runner'
    Check (-not [IO.File]::Exists((Join-Path $root 'lifeos.db'))) 'Protected target was created'
    Write-Output 'PASS wrapper refuses protected name before Runner and emits controlled failure'
} finally {
    $parent = [IO.Path]::GetDirectoryName($root)
    if ($parent -ieq ([IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\')) -and
        [IO.Path]::GetFileName($root) -match '^LifeOS-C-test-[0-9a-f]{32}$') {
        [IO.Directory]::Delete($root, $true)
    }
}
