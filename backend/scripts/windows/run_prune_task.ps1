[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$PythonPath,
    [Parameter(Mandatory)][string]$DatabasePath,
    [Parameter(Mandatory)][string]$LogDirectory
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'prune_task_common.ps1')

$exitCode = 30
$summary = 'outcome=configuration_rejected'
try {
    if (-not $DatabasePath) { throw 'Database path is required.' }
    $log = Get-PruneLocalPath $LogDirectory
    if ($log -notmatch '\\LifeOS\\Logs\\Prune$') { throw 'Invalid log directory.' }
    Assert-PruneLocalAttributes $log
    $null = [IO.Directory]::CreateDirectory($log)
    $python = Get-PruneLocalPath $PythonPath
    if ($python -ine (Join-Path $script:PruneBackend '.venv\Scripts\python.exe')) { throw 'Invalid Python path.' }
    $database = Get-PruneLocalPath $DatabasePath
    Assert-PruneLocalAttributes $python
    Assert-PruneSchema $python $database
    $exitCode = 31
    $summary = 'outcome=prune_failed'
    $steps = @(
        @{ Name = 'auth_sessions'; Module = 'scripts.prune_auth_sessions' },
        @{ Name = 'idempotency'; Module = 'scripts.prune_idempotency' }
    )
    $recorded = New-Object System.Collections.Generic.List[string]
    $failed = $false
    foreach ($step in $steps) {
        $result = Invoke-PrunePython $python @(
            '-B', '-E', '-s', '-m', $step.Module, '--database', $database, '--batch-size', '500'
        )
        if ($result.ExitCode -ne 0) { $failed = $true }
        $safe = Get-PruneSafeLines ($result.Stdout + "`n" + $result.Stderr)
        if ($null -eq $safe) {
            $recorded.Add($step.Name + ' outcome=unrecognized_output exit=' + $result.ExitCode)
        } else {
            foreach ($line in $safe) { $recorded.Add($step.Name + ' ' + $line) }
            if ($safe.Count -eq 0) {
                $recorded.Add($step.Name + ' outcome=empty_output exit=' + $result.ExitCode)
            }
        }
    }
    if (-not $failed) { $exitCode = 0 }
    $summary = ($recorded -join ' | ')
} catch {
    # Omit exception text, command lines, and child output.
}
try {
    if (-not $log -or $log -notmatch '\\LifeOS\\Logs\\Prune$') { throw 'Invalid log directory.' }
    Write-PruneResultFile $log $summary
} catch {
    [Console]::Error.WriteLine('Prune wrapper: result log write or retention failed.')
    if ($exitCode -eq 0) { $exitCode = 32 }
}
$summary
exit $exitCode
