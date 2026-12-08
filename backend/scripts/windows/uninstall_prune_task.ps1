[CmdletBinding(SupportsShouldProcess, ConfirmImpact = 'High')]
param()

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'prune_task_common.ps1')

$identity = Get-PruneIdentity
$folder = Get-PruneTaskFolder
$task = Get-OwnedPruneTask $folder $identity
if (-not $task) {
    [pscustomobject]@{ TaskName = $identity.TaskName; Removed = $false }
    return
}
Assert-PruneTaskInactive $task
if ($PSCmdlet.ShouldProcess($identity.TaskName, 'Delete only this disabled prune task')) {
    $folder.DeleteTask($identity.TaskName, 0)
    [pscustomobject]@{ TaskName = $identity.TaskName; Removed = $true }
}
