[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'daily_brief_task_common.ps1')

$identity = Get-BriefIdentity
$task = Get-OwnedBriefTask (Get-BriefTaskFolder) $identity
if (-not $task) {
    [pscustomobject]@{ TaskName = $identity.TaskName; Exists = $false }
    return
}
$definition = $task.Definition
if ($definition.Actions.Count -ne 1) { throw 'Unexpected task action layout.' }
$action = $definition.Actions.Item(1)
$arguments = $action.Arguments
# These are read from the registered action, not recomputed from this checkout.
$format = '^-NoLogo -NoProfile -NonInteractive -File "[^"]+" -PythonPath "(?<python>[^"]+)" -DatabasePath "(?<db>[^"]+)" -LogDirectory "(?<logs>[^"]+)"$'
if ($arguments -notmatch $format) { throw 'Unexpected task action arguments; inspect the definition before use.' }
$last = $task.LastRunTime
$next = $task.NextRunTime
[pscustomobject]@{
    TaskName = $task.Name
    Exists = $true
    Enabled = [bool]$task.Enabled
    NextRunTime = if ($next.Year -gt 1900) { $next } else { $null }
    LastRunTime = if ($last.Year -gt 1900) { $last } else { $null }
    LastTaskResult = $task.LastTaskResult
    RunAs = $identity.Name
    LogonType = 'S4U'
    PythonPath = $Matches.python
    DatabasePath = $Matches.db
    LogDirectory = $Matches.logs
}
