[CmdletBinding(SupportsShouldProcess)]
param(
    [Parameter(Mandatory)][string]$DatabasePath,
    [switch]$Register
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'daily_brief_task_common.ps1')

Assert-BriefTimeZone
$identity = Get-BriefIdentity
$config = Get-BriefConfig $DatabasePath
Assert-BriefDatabase $config.Python $config.Database
$xml = New-BriefTaskXml $identity $config

if (-not $Register) {
    $xml
    return
}
if (-not $PSCmdlet.ShouldProcess($identity.TaskName, 'Register or update disabled S4U task')) { return }

try {
    Register-BriefDisabledTask (Get-BriefTaskFolder) $identity $xml
} catch {
    throw 'Disabled S4U registration did not complete. Check status, Task Scheduler permissions and batch logon policy. No password fallback was attempted.'
}
[pscustomobject]@{ TaskName = $identity.TaskName; Enabled = $false; LogonType = 'S4U' }
