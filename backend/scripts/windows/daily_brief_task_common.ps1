$script:BriefWindowsDir = $PSScriptRoot
$script:BriefBackend = [IO.Path]::GetFullPath((Join-Path $script:BriefWindowsDir '..\..'))
$script:BriefOwnerTag = 'LifeOS Daily Brief isolated scheduler v1'
$script:BriefTaskNamespace = 'http://schemas.microsoft.com/windows/2004/02/mit/task'

function Get-BriefIdentity {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    try {
        [pscustomobject]@{
            Sid = $identity.User.Value
            Name = $identity.Name
            TaskName = 'LifeOS-DailyBrief-Isolated-' + $identity.User.Value
        }
    } finally {
        $identity.Dispose()
    }
}

function Assert-BriefTimeZone {
    param([string]$Id = [TimeZoneInfo]::Local.Id)
    if ($Id -ne 'China Standard Time') {
        throw "Found Windows time zone '$Id'; China Standard Time is required. No system settings were changed."
    }
}

function Get-BriefLocalPath {
    param([string]$Path)
    if ($Path -notmatch '^[A-Za-z]:[\\/][^:"\x00-\x1f]*$' -or $Path -match '%[^%]+%') {
        throw 'Use an absolute local drive path without environment placeholders.'
    }
    $full = [IO.Path]::GetFullPath($Path)
    $drive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($full))
    if ($drive.DriveType -ne [IO.DriveType]::Fixed) {
        throw 'Paths must be on a fixed local drive accessible to S4U.'
    }
    return $full
}

function Assert-BriefLocalAttributes {
    param([string]$Path)
    for ($entry = $Path; $entry; $entry = [IO.Path]::GetDirectoryName($entry)) {
        if ([IO.File]::Exists($entry) -or [IO.Directory]::Exists($entry)) {
            $blocked = [IO.FileAttributes]::ReparsePoint -bor [IO.FileAttributes]::Encrypted
            if ([IO.File]::GetAttributes($entry) -band $blocked) {
                throw 'Encrypted paths and reparse points are not supported by this isolated task.'
            }
        }
    }
}

function ConvertTo-BriefArguments {
    param([string[]]$Argument)
    # All dynamic arguments are local file paths or one Python source string. Windows
    # quoting must preserve literal quotes and backslashes preceding a quote.
    ($Argument | ForEach-Object {
        '"' + (($_ -replace '(\\*)"', '$1$1\"') -replace '(\\+)$', '$1$1') + '"'
    }) -join ' '
}

function Invoke-BriefPython {
    param([string]$PythonPath, [string[]]$Argument, [string]$KnowledgePath)
    $info = [Diagnostics.ProcessStartInfo]::new()
    $info.FileName = $PythonPath
    $info.Arguments = ConvertTo-BriefArguments $Argument
    $info.WorkingDirectory = $script:BriefBackend
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    foreach ($name in 'DASHSCOPE_API_KEY', 'GLM_API_KEY', 'DATABASE_URL') {
        $info.EnvironmentVariables.Remove($name)
    }
    if ($KnowledgePath) { $info.EnvironmentVariables['DAILY_BRIEF_KNOWLEDGE_PATH'] = $KnowledgePath }
    $process = [Diagnostics.Process]::Start($info)
    try {
        $stdout = $process.StandardOutput.ReadToEndAsync()
        # Drain stderr without printing or persisting raw tracebacks.
        $stderr = $process.StandardError.ReadToEndAsync()
        $process.WaitForExit()
        $null = $stderr.GetAwaiter().GetResult()
        [pscustomobject]@{ ExitCode = $process.ExitCode; Stdout = $stdout.GetAwaiter().GetResult() }
    } finally {
        $process.Dispose()
    }
}

function Assert-BriefDatabase {
    param([string]$PythonPath, [string]$DatabasePath)
    # Use the stdlib only. Neither import nor execute the application or Runner.
    $probe = @'
from pathlib import Path
from contextlib import closing
import sqlite3
import sys

try:
    candidate = Path(sys.argv[1])
    target = candidate.resolve(strict=True)
    if (target.name.casefold() == "lifeos.db" or candidate != target
            or not target.is_file() or target.stat().st_nlink != 1):
        raise ValueError
    with closing(sqlite3.connect(target.as_uri() + "?mode=ro", uri=True, timeout=3)) as db:
        expected = (8, 0x4C4F4532)
        actual = tuple(db.execute("PRAGMA " + name).fetchone()[0]
                       for name in ("user_version", "application_id"))
        main = [Path(path).resolve() for _, name, path in db.execute("PRAGMA database_list") if name == "main"]
        if actual != expected or main != [target]:
            raise ValueError
except (OSError, RuntimeError, ValueError, sqlite3.Error):
    sys.exit(1)
'@
    if ([IO.Path]::GetFileName($DatabasePath) -ieq 'lifeos.db') {
        throw 'The protected lifeos.db filename is not accepted for the isolated task.'
    }
    Assert-BriefLocalAttributes $DatabasePath
    $result = Invoke-BriefPython $PythonPath @('-I', '-B', '-c', $probe, $DatabasePath)
    if ($result.ExitCode -ne 0) { throw 'Database rejected: expected a regular isolated v8 file marked 0x4C4F4532.' }
}

function Get-BriefConfig {
    param([string]$DatabasePath)
    $database = Get-BriefLocalPath $DatabasePath
    $python = Get-BriefLocalPath (Join-Path $script:BriefBackend '.venv\Scripts\python.exe')
    $knowledge = Get-BriefLocalPath (Join-Path $script:BriefBackend 'data\daily_brief\knowledge.zh-CN.json')
    if (-not $env:LOCALAPPDATA) { throw 'LOCALAPPDATA is unavailable.' }
    $logs = Get-BriefLocalPath (Join-Path $env:LOCALAPPDATA 'LifeOS\Logs\DailyBrief')
    foreach ($file in @($python, $knowledge)) {
        Assert-BriefLocalAttributes $file
        if (-not [IO.File]::Exists($file)) { throw 'Project virtual environment or approved knowledge pool is missing.' }
    }
    Assert-BriefLocalAttributes $logs
    [pscustomobject]@{ Database = $database; Python = $python; Knowledge = $knowledge; Logs = $logs }
}

function New-BriefTaskXml {
    param($Identity, $Config, [DateTimeOffset]$Now = [DateTimeOffset]::Now)
    $shanghai = $Now.ToOffset([TimeSpan]::FromHours(8))
    $at = $shanghai.Date.AddHours(6)
    if ($shanghai.DateTime -ge $at) { $at = $at.AddDays(1) }
    $start = ([DateTimeOffset]::new($at, $shanghai.Offset)).ToString("yyyy-MM-dd'T'HH:mm:sszzz", [Globalization.CultureInfo]::InvariantCulture)
    $shell = Join-Path ([Environment]::SystemDirectory) 'WindowsPowerShell\v1.0\powershell.exe'
    $wrapper = Join-Path $script:BriefWindowsDir 'run_daily_brief_task.ps1'
    # Quote the path values, not PowerShell's own switches.
    $arguments = '-NoLogo -NoProfile -NonInteractive -File ' +
        (ConvertTo-BriefArguments @($wrapper)) + ' -PythonPath ' +
        (ConvertTo-BriefArguments @($Config.Python)) + ' -DatabasePath ' +
        (ConvertTo-BriefArguments @($Config.Database)) + ' -LogDirectory ' +
        (ConvertTo-BriefArguments @($Config.Logs))
    $escape = { param([string]$value) [Security.SecurityElement]::Escape($value) }
    @"
<Task version="1.3" xmlns="$script:BriefTaskNamespace">
  <RegistrationInfo><Description>$script:BriefOwnerTag</Description></RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>$start</StartBoundary><Enabled>true</Enabled>
      <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>
    </CalendarTrigger>
  </Triggers>
  <Principals><Principal id="DailyBrief">
    <UserId>$($Identity.Sid)</UserId><LogonType>S4U</LogonType><RunLevel>LeastPrivilege</RunLevel>
  </Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <Enabled>false</Enabled><WakeToRun>false</WakeToRun><ExecutionTimeLimit>PT15M</ExecutionTimeLimit>
  </Settings>
  <Actions Context="DailyBrief"><Exec>
    <Command>$(& $escape $shell)</Command>
    <Arguments>$(& $escape $arguments)</Arguments>
    <WorkingDirectory>$(& $escape $script:BriefBackend)</WorkingDirectory>
  </Exec></Actions>
</Task>
"@
}

function Get-BriefTaskFolder {
    $scheduler = New-Object -ComObject 'Schedule.Service'
    $scheduler.Connect()
    return $scheduler.GetFolder('\')
}

function Get-OwnedBriefTask {
    param($Folder, $Identity)
    # Enumerate the root to distinguish absence from a failed Task Scheduler query.
    foreach ($task in $Folder.GetTasks(1)) {
        if ($task.Name -ine $Identity.TaskName) { continue }
        $definition = $task.Definition
        $user = $definition.Principal.UserId
        if ($user -notmatch '^S-1-') {
            $user = ([Security.Principal.NTAccount]::new($user)).Translate([Security.Principal.SecurityIdentifier]).Value
        }
        if ($definition.RegistrationInfo.Description -cne $script:BriefOwnerTag -or
            $user -ne $Identity.Sid -or $definition.Principal.LogonType -ne 2) {
            throw 'An unrelated task occupies the expected name. It was not modified.'
        }
        return $task
    }
}

function Assert-BriefTaskInactive {
    param($Task)
    # TASK_STATE_QUEUED = 2; TASK_STATE_RUNNING = 4.
    if ($Task.Enabled -or $Task.State -in 2, 4) {
        throw 'Refusing to replace or remove an enabled, queued or running task.'
    }
}

function Register-BriefDisabledTask {
    param($Folder, $Identity, [string]$Xml)
    $existing = Get-OwnedBriefTask $Folder $Identity
    if ($existing) { Assert-BriefTaskInactive $existing }
    # Validate without writing; explicit S4U, no password and no registration trigger.
    $null = $Folder.RegisterTask($Identity.TaskName, $Xml, 1, $Identity.Sid, $null, 2, $null)
    $flags = if ($existing) { 4 -bor 32 } else { 2 -bor 32 }
    $null = $Folder.RegisterTask($Identity.TaskName, $Xml, $flags, $Identity.Sid, $null, 2, $null)
}

function Get-ValidatedBriefResult {
    param([string]$Stdout)
    $line = $Stdout.Trim()
    if (-not $line.StartsWith('{') -or -not $line.EndsWith('}') -or $line -match '[\r\n]') { return }
    try { $data = ConvertFrom-Json -InputObject $line -ErrorAction Stop } catch { return }
    $fields = @('schema_version', 'event_id', 'brief_date', 'timezone', 'action', 'trigger_source',
        'started_at', 'finished_at', 'outcome', 'sorting_mode', 'published_item_count', 'duration_ms', 'failure_category')
    $properties = @($data.PSObject.Properties.Name)
    if ($properties.Count -ne $fields.Count -or @($fields | Where-Object { $properties -cnotcontains $_ }).Count) { return }
    $uuid = [guid]::Empty
    if ($data.schema_version -ne 1 -or $data.action -cne 'collect' -or $data.trigger_source -cne 'scheduled' -or
        $data.timezone -cne 'Asia/Shanghai' -or -not [guid]::TryParseExact($data.event_id, 'D', [ref]$uuid) -or
        $data.brief_date -notmatch '^\d{4}-\d{2}-\d{2}$' -or $data.sorting_mode -cnotin 'local', 'none') { return }
    foreach ($stamp in @($data.started_at, $data.finished_at)) {
        if ($stamp -isnot [datetime] -and $stamp -isnot [DateTimeOffset] -and
            $stamp -notmatch '^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?\+00:00$') { return }
    }
    if (($data.published_item_count -isnot [int] -and $data.published_item_count -isnot [long]) -or
        $data.published_item_count -lt 0 -or $data.published_item_count -gt 4 -or
        ($data.duration_ms -isnot [int] -and $data.duration_ms -isnot [long]) -or $data.duration_ms -lt 0) { return }
    if ($data.outcome -cnotin 'published', 'already_published', 'lease_busy', 'before_window', 'slot_used', 'cooldown',
        'unavailable', 'attempt_expired', 'date_changed', 'attempt_superseded', 'configuration_error',
        'database_error', 'unexpected_error') { return }
    if ($null -ne $data.failure_category -and $data.failure_category -cnotin 'no_material', 'knowledge_pool',
        'knowledge_duplicate_material', 'knowledge_unavailable', 'attempt_expired', 'date_changed', 'attempt_superseded',
        'database_path', 'knowledge_not_configured', 'knowledge_unreadable', 'database_schema', 'database_operation',
        'unexpected') { return }
    return $line
}

function Resolve-BriefRunnerOutput {
    param($Result)
    $line = Get-ValidatedBriefResult $Result.Stdout
    $exitCode = if ($line -or $Result.ExitCode -ne 0) { $Result.ExitCode } else { 31 }
    [pscustomobject]@{ Line = $line; ExitCode = $exitCode }
}

function Write-BriefResultFile {
    param([string]$Directory, [string]$Line, [datetime]$Now = [datetime]::UtcNow)
    Assert-BriefLocalAttributes $Directory
    $null = [IO.Directory]::CreateDirectory($Directory)
    $stamp = $Now.ToUniversalTime().ToString("yyyyMMdd'T'HHmmss'Z'", [Globalization.CultureInfo]::InvariantCulture)
    $path = Join-Path $Directory ('brief-' + $stamp + '-' + [guid]::NewGuid().ToString('N') + '.jsonl')
    $file = [IO.File]::Open($path, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::Read)
    try {
        $bytes = [Text.Encoding]::UTF8.GetBytes($Line + "`n")
        $file.Write($bytes, 0, $bytes.Length)
    } finally {
        $file.Dispose()
    }
    $cutoff = $Now.ToUniversalTime().AddDays(-30)
    foreach ($old in [IO.Directory]::EnumerateFiles($Directory, 'brief-*.jsonl')) {
        $entry = [IO.FileInfo]::new($old)
        if ($entry.Name -cmatch '^brief-\d{8}T\d{6}Z-[0-9a-f]{32}\.jsonl$' -and
            $entry.Exists -and -not ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint) -and
            $entry.LastWriteTimeUtc -lt $cutoff) {
            $entry.Delete()
        }
    }
}
