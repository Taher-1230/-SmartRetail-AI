param(
    [Parameter(Mandatory = $true)]
    [string] $Application,

    [string] $Workspace
)

$ErrorActionPreference = 'Stop'
$Executable = Get-Item -LiteralPath $Application
if ($Executable.PSIsContainer -or $Executable.Name -ne 'SmartRetail.exe') {
    throw 'Select the SmartRetail application executable.'
}

$Labs = Join-Path ([IO.Path]::GetTempPath()) 'SmartRetail-Acceptance'
$Marker = 'SmartRetail Day 7 fictional acceptance workspace'
New-Item -ItemType Directory -Path $Labs -Force | Out-Null
$LabsItem = Get-Item -LiteralPath $Labs -Force
if ($LabsItem.Attributes.HasFlag([IO.FileAttributes]::ReparsePoint)) {
    throw 'Select a temporary location without directory redirection.'
}

if ($Workspace) {
    $Lab = Get-Item -LiteralPath $Workspace -Force
    if (!$Lab.PSIsContainer -or $Lab.Parent.FullName -ne $LabsItem.FullName -or
        $Lab.Name -notmatch '^lab-[0-9a-f]{32}$' -or $Lab.Attributes.HasFlag([IO.FileAttributes]::ReparsePoint)) {
        throw 'Use a workspace path printed by this acceptance launcher.'
    }
    $MarkerFile = Get-Item -LiteralPath (Join-Path $Lab.FullName 'acceptance-workspace.txt') -Force
    if ($MarkerFile.Attributes.HasFlag([IO.FileAttributes]::ReparsePoint) -or
        (Get-Content -LiteralPath $MarkerFile.FullName -Raw).Trim() -ne $Marker) {
        throw 'The selected workspace is missing its acceptance marker.'
    }
} else {
    $Lab = New-Item -ItemType Directory -Path (Join-Path $LabsItem.FullName ('lab-' + [guid]::NewGuid().ToString('N')))
    Set-Content -LiteralPath (Join-Path $Lab.FullName 'acceptance-workspace.txt') -Value $Marker -Encoding ascii
}

$Ledger = Join-Path $Lab.FullName 'ledger'
$Profile = Join-Path $Lab.FullName 'chromium'
foreach ($Child in @($Ledger, $Profile)) {
    if (Test-Path -LiteralPath $Child) {
        $Existing = Get-Item -LiteralPath $Child -Force
        if (!$Existing.PSIsContainer -or $Existing.Attributes.HasFlag([IO.FileAttributes]::ReparsePoint)) {
            throw 'The acceptance workspace must use ordinary local directories.'
        }
    }
}

$Launch = New-Object System.Diagnostics.ProcessStartInfo
$Launch.FileName = $Executable.FullName
$Launch.WorkingDirectory = $Executable.DirectoryName
$Launch.UseShellExecute = $false
$Launch.Arguments = '--user-data-dir="' + $Profile + '"'
foreach ($Override in @('DATABASE_URL', 'SMARTRETAIL_DATABASE_URL', 'SMARTRETAIL_RESTORE_GRANT', 'ELECTRON_RUN_AS_NODE')) {
    $Launch.EnvironmentVariables.Remove($Override)
}
$Launch.EnvironmentVariables['SMARTRETAIL_IGNORE_DOTENV'] = '1'
$Launch.EnvironmentVariables['SMARTRETAIL_DATA_DIR'] = $Ledger
$Process = [System.Diagnostics.Process]::Start($Launch)
Write-Output "Acceptance workspace $($Lab.FullName)"
Write-Output "Expected desktop data root $Ledger"
Write-Output "SmartRetail process $($Process.Id)"
