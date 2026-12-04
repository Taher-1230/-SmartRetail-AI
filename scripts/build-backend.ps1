$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$BackendDir = Join-Path $RepoRoot "backend"
$PackPython = Join-Path $BackendDir ".venv-pack\Scripts\python.exe"
$PyInstallerExe = Join-Path $BackendDir ".venv-pack\Scripts\pyinstaller.exe"
$SpecFile = Join-Path $BackendDir "smartretail-backend.spec"

if (-not (Test-Path $PackPython) -or -not (Test-Path $PyInstallerExe)) {
    Write-Error "Packaging venv missing. Create backend\.venv-pack and run: pip install -r backend\requirements-pack.txt"
    exit 1
}

$DistTarget = Join-Path $BackendDir "dist\smartretail-backend"
$WorkTarget = Join-Path $BackendDir "build\smartretail-backend"

foreach ($BuildTarget in @($DistTarget, $WorkTarget)) {
    if (-not (Test-Path -LiteralPath $BuildTarget)) { continue }
    $BuiltDirectory = Get-Item -LiteralPath $BuildTarget -Force
    $BuildParent = Get-Item -LiteralPath $BuiltDirectory.Parent.FullName -Force
    if ($BuiltDirectory.FullName -ne $BuildTarget -or !$BuiltDirectory.PSIsContainer -or
        $BuiltDirectory.Attributes.HasFlag([IO.FileAttributes]::ReparsePoint) -or
        $BuildParent.Attributes.HasFlag([IO.FileAttributes]::ReparsePoint) -or
        !$BuiltDirectory.FullName.StartsWith("$BackendDir\", [StringComparison]::OrdinalIgnoreCase)) {
        throw "Unsafe backend build output path."
    }
    Remove-Item -LiteralPath $BuiltDirectory.FullName -Recurse -Force
}

Push-Location $BackendDir
try {
    & $PyInstallerExe --noconfirm --clean $SpecFile
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller build failed with exit code $LASTEXITCODE"
    }
} finally {
    Pop-Location
}

$ExePath = Join-Path $DistTarget "smartretail-backend.exe"
if (-not (Test-Path $ExePath)) {
    throw "Expected compiled executable missing at $ExePath"
}

# Defensive verification: ensure no .env, private db, or test directory leaked into bundle
$SensitiveLeaks = Get-ChildItem -Path $DistTarget -Recurse -Force | Where-Object {
    $_.Name -like ".env*" -or $_.Name -like "*.sqlite*" -or $_.Name -eq "tests"
}
if ($SensitiveLeaks) {
    throw "Security violation: sensitive files found inside backend bundle: $($SensitiveLeaks.FullName -join ', ')"
}

Write-Host "Compiled backend ready at: $ExePath"
