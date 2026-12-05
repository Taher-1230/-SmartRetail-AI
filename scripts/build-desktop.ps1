param([string] $OutputDirectory)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$FrontendDir = Join-Path $RepoRoot "frontend"
$DesktopDir = Join-Path $RepoRoot "desktop"

Write-Host "[1/4] Building React frontend production bundle..."
& npm.cmd --prefix $FrontendDir run build
if ($LASTEXITCODE -ne 0) { throw "Frontend build failed." }

Write-Host "[2/4] Freezing Python FastAPI backend with PyInstaller..."
& powershell -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "build-backend.ps1")
if ($LASTEXITCODE -ne 0) { throw "Backend packaging failed." }

Write-Host "[3/4] Compiling Electron desktop TypeScript..."
& npm.cmd --prefix $DesktopDir run build
if ($LASTEXITCODE -ne 0) { throw "Desktop TypeScript build failed." }

Write-Host "[4/4] Packaging Windows NSIS x64 installer..."
$InstallerDir = Join-Path $DesktopDir "dist-installer"
$PackageArgs = @()
if ($OutputDirectory) {
    $InstallerDir = [IO.Path]::GetFullPath($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory))
    $PackageArgs = @("--", "--config.directories.output=$InstallerDir")
}
# Electron Builder refreshes its unpacked output and retains previous versioned installers.

& npm.cmd --prefix $DesktopDir run package:win @PackageArgs
if ($LASTEXITCODE -ne 0) { throw "electron-builder packaging failed." }

$PkgJson = Get-Content (Join-Path $DesktopDir "package.json") -Raw | ConvertFrom-Json
$Version = $PkgJson.version
$InstallerName = "SmartRetail-Setup-$Version.exe"
$InstallerExe = Join-Path $InstallerDir $InstallerName
if (-not (Test-Path $InstallerExe)) {
    throw "Expected installer not found at $InstallerExe"
}

$Hash = (Get-FileHash -Algorithm SHA256 -Path $InstallerExe).Hash.ToLowerInvariant()
$ChecksumFile = "$InstallerExe.sha256"
"$Hash  $InstallerName" | Out-File -FilePath $ChecksumFile -Encoding ascii

$SizeBytes = (Get-Item $InstallerExe).Length
Write-Host "Installer created: $InstallerExe ($SizeBytes bytes)"
Write-Host "SHA-256: $Hash"
