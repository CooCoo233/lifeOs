[CmdletBinding(SupportsShouldProcess)]
param(
    [Parameter(Mandatory)][string]$DatabasePath,
    [switch]$Register
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'prune_task_common.ps1')

$identity = Get-PruneIdentity
$config = Get-PruneConfig $DatabasePath
$xml = New-PruneTaskXml $identity $config

if (-not $Register) {
    $xml
    return
}
if (-not $PSCmdlet.ShouldProcess($identity.TaskName, 'Register or update disabled S4U task')) { return }

try {
    Register-PruneDisabledTask (Get-PruneTaskFolder) $identity $xml
} catch {
    throw 'Disabled S4U registration did not complete. Check status and Task Scheduler permissions. No password fallback was attempted.'
}
[pscustomobject]@{ TaskName = $identity.TaskName; Enabled = $false; LogonType = 'S4U' }
