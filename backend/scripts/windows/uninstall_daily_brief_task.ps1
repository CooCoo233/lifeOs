[CmdletBinding(SupportsShouldProcess, ConfirmImpact = 'High')]
param()

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'daily_brief_task_common.ps1')

$identity = Get-BriefIdentity
$folder = Get-BriefTaskFolder
$task = Get-OwnedBriefTask $folder $identity
if (-not $task) {
    [pscustomobject]@{ TaskName = $identity.TaskName; Removed = $false }
    return
}
Assert-BriefTaskInactive $task
if ($PSCmdlet.ShouldProcess($identity.TaskName, 'Delete only this disabled isolated task')) {
    $folder.DeleteTask($identity.TaskName, 0)
    [pscustomobject]@{ TaskName = $identity.TaskName; Removed = $true }
}
