[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$PythonPath,
    [Parameter(Mandatory)][string]$DatabasePath,
    [Parameter(Mandatory)][string]$LogDirectory
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'daily_brief_task_common.ps1')

$runnerExit = $null
$line = $null
$failure = 'isolated_configuration_rejected'
$exitCode = 30
try {
    $log = Get-BriefLocalPath $LogDirectory
    if ($log -notmatch '\\LifeOS\\Logs\\DailyBrief$') { throw 'Invalid log directory.' }
    Assert-BriefLocalAttributes $log
    # Verify that the directory can be created before spending a collection slot.
    $null = [IO.Directory]::CreateDirectory($log)
    Assert-BriefTimeZone
    $python = Get-BriefLocalPath $PythonPath
    if ($python -ine (Join-Path $script:BriefBackend '.venv\Scripts\python.exe')) { throw 'Invalid Python path.' }
    $database = Get-BriefLocalPath $DatabasePath
    $knowledge = Get-BriefLocalPath (Join-Path $script:BriefBackend 'data\daily_brief\knowledge.zh-CN.json')
    Assert-BriefLocalAttributes $python
    Assert-BriefLocalAttributes $knowledge
    Assert-BriefDatabase $python $database
    $failure = 'runner_launch_or_output_failed'
    $exitCode = 31
    $result = Invoke-BriefPython $python @(
        '-B', '-E', '-s', '-m', 'scripts.collect_daily_brief', '--trigger', 'scheduled',
        '--format', 'json', '--ranking', 'local', '--database', $database
    ) $knowledge
    $runnerExit = $result.ExitCode
    $output = Resolve-BriefRunnerOutput $result
    $line = $output.Line
    $exitCode = $output.ExitCode
} catch {
    # Deliberately omit exceptions, command lines, child stderr and raw output.
}
if (-not $line) {
    $line = [ordered]@{
        wrapper_failure = $failure
        timestamp = [DateTimeOffset]::UtcNow.ToString('o')
        runner_exit_code = $runnerExit
    } | ConvertTo-Json -Compress
}
try {
    if (-not $log -or $log -notmatch '\\LifeOS\\Logs\\DailyBrief$') { throw 'Invalid log directory.' }
    Write-BriefResultFile $log $line
} catch {
    [Console]::Error.WriteLine('Daily Brief wrapper: result log write or retention failed.')
    if ($exitCode -eq 0) { $exitCode = 32 }
}
$line
exit $exitCode
