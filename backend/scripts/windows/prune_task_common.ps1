$script:PruneWindowsDir = $PSScriptRoot
$script:PruneBackend = [IO.Path]::GetFullPath((Join-Path $script:PruneWindowsDir '..\..'))
$script:PruneOwnerTag = 'LifeOS periodic prune v1'
$script:PruneTaskNamespace = 'http://schemas.microsoft.com/windows/2004/02/mit/task'

function Get-PruneIdentity {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    try {
        [pscustomobject]@{
            Sid = $identity.User.Value
            Name = $identity.Name
            TaskName = 'LifeOS-Prune-Maintenance-' + $identity.User.Value
        }
    } finally {
        $identity.Dispose()
    }
}

function Get-PruneLocalPath {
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

function Assert-PruneLocalAttributes {
    param([string]$Path)
    for ($entry = $Path; $entry; $entry = [IO.Path]::GetDirectoryName($entry)) {
        if ([IO.File]::Exists($entry) -or [IO.Directory]::Exists($entry)) {
            $blocked = [IO.FileAttributes]::ReparsePoint -bor [IO.FileAttributes]::Encrypted
            if ([IO.File]::GetAttributes($entry) -band $blocked) {
                throw 'Encrypted paths and reparse points are not supported by this scheduled task.'
            }
        }
    }
}

function ConvertTo-PruneArguments {
    param([string[]]$Argument)
    ($Argument | ForEach-Object {
        '"' + (($_ -replace '(\\*)"', '$1$1\"') -replace '(\\+)$', '$1$1') + '"'
    }) -join ' '
}

function Invoke-PrunePython {
    param([string]$PythonPath, [string[]]$Argument)
    $info = [Diagnostics.ProcessStartInfo]::new()
    $info.FileName = $PythonPath
    $info.Arguments = ConvertTo-PruneArguments $Argument
    $info.WorkingDirectory = $script:PruneBackend
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    foreach ($name in 'DASHSCOPE_API_KEY', 'GLM_API_KEY', 'DATABASE_URL') {
        $info.EnvironmentVariables.Remove($name)
    }
    # The unused import-time engine must not open a repo-relative database file.
    $info.EnvironmentVariables['DATABASE_URL'] = 'sqlite:///:memory:'
    $info.EnvironmentVariables['PYTHON_DOTENV_DISABLED'] = '1'
    $process = [Diagnostics.Process]::Start($info)
    try {
        $stdout = $process.StandardOutput.ReadToEndAsync()
        $stderr = $process.StandardError.ReadToEndAsync()
        $process.WaitForExit()
        [pscustomobject]@{
            ExitCode = $process.ExitCode
            Stdout = $stdout.GetAwaiter().GetResult()
            Stderr = $stderr.GetAwaiter().GetResult()
        }
    } finally {
        $process.Dispose()
    }
}

function Assert-PruneSchema {
    param([string]$PythonPath, [string]$DatabasePath)
    # In-process schema gate only. Filename and isolation marker are not consulted.
    $probe = @'
import os
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
import sys
from pathlib import Path
from sqlalchemy.engine import URL
from app.db.database import create_db_engine
from app.db.migrations import require_current_schema

try:
    path = Path(sys.argv[1])
    if not path.is_absolute():
        raise ValueError
    target = path.resolve(strict=True)
    if not target.is_file():
        raise ValueError
    url = URL.create("sqlite", database=target.as_uri(), query={"mode": "ro", "uri": "true"})
    engine = create_db_engine(url)
    try:
        require_current_schema(engine)
    finally:
        engine.dispose()
except Exception:
    sys.exit(1)
'@
    Assert-PruneLocalAttributes $DatabasePath
    $result = Invoke-PrunePython $PythonPath @('-B', '-E', '-s', '-c', $probe, $DatabasePath)
    if ($result.ExitCode -ne 0) { throw 'Database rejected: require_current_schema did not accept this file.' }
}

function Get-PruneConfig {
    param([string]$DatabasePath)
    $database = Get-PruneLocalPath $DatabasePath
    $python = Get-PruneLocalPath (Join-Path $script:PruneBackend '.venv\Scripts\python.exe')
    if (-not $env:LOCALAPPDATA) { throw 'LOCALAPPDATA is unavailable.' }
    $logs = Get-PruneLocalPath (Join-Path $env:LOCALAPPDATA 'LifeOS\Logs\Prune')
    Assert-PruneLocalAttributes $python
    if (-not [IO.File]::Exists($python)) { throw 'Project virtual environment is missing.' }
    Assert-PruneLocalAttributes $logs
    Assert-PruneSchema $python $database
    [pscustomobject]@{ Database = $database; Python = $python; Logs = $logs }
}

function New-PruneTaskXml {
    param($Identity, $Config, [DateTimeOffset]$Now = [DateTimeOffset]::Now)
    $local = $Now.ToOffset($Now.Offset)
    $at = $local.Date.AddHours(3).AddMinutes(15)
    if ($local.DateTime -ge $at) { $at = $at.AddDays(1) }
    $start = ([DateTimeOffset]::new($at, $local.Offset)).ToString("yyyy-MM-dd'T'HH:mm:sszzz", [Globalization.CultureInfo]::InvariantCulture)
    $shell = Join-Path ([Environment]::SystemDirectory) 'WindowsPowerShell\v1.0\powershell.exe'
    $wrapper = Join-Path $script:PruneWindowsDir 'run_prune_task.ps1'
    $arguments = '-NoLogo -NoProfile -NonInteractive -File ' +
        (ConvertTo-PruneArguments @($wrapper)) + ' -PythonPath ' +
        (ConvertTo-PruneArguments @($Config.Python)) + ' -DatabasePath ' +
        (ConvertTo-PruneArguments @($Config.Database)) + ' -LogDirectory ' +
        (ConvertTo-PruneArguments @($Config.Logs))
    $escape = { param([string]$value) [Security.SecurityElement]::Escape($value) }
    @"
<Task version="1.3" xmlns="$script:PruneTaskNamespace">
  <RegistrationInfo><Description>$script:PruneOwnerTag</Description></RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>$start</StartBoundary><Enabled>true</Enabled>
      <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>
    </CalendarTrigger>
  </Triggers>
  <Principals><Principal id="PruneMaintenance">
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
  <Actions Context="PruneMaintenance"><Exec>
    <Command>$(& $escape $shell)</Command>
    <Arguments>$(& $escape $arguments)</Arguments>
    <WorkingDirectory>$(& $escape $script:PruneBackend)</WorkingDirectory>
  </Exec></Actions>
</Task>
"@
}

function Get-PruneTaskFolder {
    $scheduler = New-Object -ComObject 'Schedule.Service'
    $scheduler.Connect()
    return $scheduler.GetFolder('\')
}

function Get-OwnedPruneTask {
    param($Folder, $Identity)
    foreach ($task in $Folder.GetTasks(1)) {
        if ($task.Name -ine $Identity.TaskName) { continue }
        $definition = $task.Definition
        $user = $definition.Principal.UserId
        if ($user -notmatch '^S-1-') {
            $user = ([Security.Principal.NTAccount]::new($user)).Translate([Security.Principal.SecurityIdentifier]).Value
        }
        if ($definition.RegistrationInfo.Description -cne $script:PruneOwnerTag -or
            $user -ne $Identity.Sid -or $definition.Principal.LogonType -ne 2) {
            throw 'An unrelated task occupies the expected name. It was not modified.'
        }
        return $task
    }
}

function Assert-PruneTaskInactive {
    param($Task)
    if ($Task.Enabled -or $Task.State -in 2, 4) {
        throw 'Refusing to replace or remove an enabled, queued or running task.'
    }
}

function Register-PruneDisabledTask {
    param($Folder, $Identity, [string]$Xml)
    $existing = Get-OwnedPruneTask $Folder $Identity
    if ($existing) { Assert-PruneTaskInactive $existing }
    $null = $Folder.RegisterTask($Identity.TaskName, $Xml, 1, $Identity.Sid, $null, 2, $null)
    $flags = if ($existing) { 4 -bor 32 } else { 2 -bor 32 }
    $null = $Folder.RegisterTask($Identity.TaskName, $Xml, $flags, $Identity.Sid, $null, 2, $null)
}

function Get-PruneSafeLines {
    param([string]$Text)
    $allowed = '^(已删除 \d+ 个过期认证会话，并清除 \d+ 条轮换记录。|已清理 \d+ 条过期载荷，保留键标记。|认证会话清理失败（[A-Za-z][A-Za-z0-9_]*）|幂等记录清理失败（[A-Za-z][A-Za-z0-9_]*）)$'
    $lines = New-Object System.Collections.Generic.List[string]
    foreach ($line in ($Text -split '\r?\n')) {
        if (-not $line) { continue }
        if ($line -notmatch $allowed) { return $null }
        $lines.Add($line)
    }
    return ,$lines
}

function Write-PruneResultFile {
    param([string]$Directory, [string]$Line, [datetime]$Now = [datetime]::UtcNow)
    Assert-PruneLocalAttributes $Directory
    $null = [IO.Directory]::CreateDirectory($Directory)
    $stamp = $Now.ToUniversalTime().ToString("yyyyMMdd'T'HHmmss'Z'", [Globalization.CultureInfo]::InvariantCulture)
    $path = Join-Path $Directory ('prune-' + $stamp + '-' + [guid]::NewGuid().ToString('N') + '.log')
    $file = [IO.File]::Open($path, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::Read)
    try {
        $bytes = [Text.Encoding]::UTF8.GetBytes($Line + "`n")
        $file.Write($bytes, 0, $bytes.Length)
    } finally {
        $file.Dispose()
    }
    $cutoff = $Now.ToUniversalTime().AddDays(-30)
    foreach ($old in [IO.Directory]::EnumerateFiles($Directory, 'prune-*.log')) {
        $entry = [IO.FileInfo]::new($old)
        if ($entry.Name -cmatch '^prune-\d{8}T\d{6}Z-[0-9a-f]{32}\.log$' -and
            $entry.Exists -and -not ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint) -and
            $entry.LastWriteTimeUtc -lt $cutoff) {
            $entry.Delete()
        }
    }
}
