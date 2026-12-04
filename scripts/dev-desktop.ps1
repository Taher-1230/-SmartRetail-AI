$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$FrontendDir = Join-Path $RepoRoot "frontend"
$DesktopDir = Join-Path $RepoRoot "desktop"
$BackendVenv = Join-Path $RepoRoot "backend\.venv\Scripts\python.exe"

if (-not (Test-Path $BackendVenv)) {
    Write-Error "Backend dev venv missing at $BackendVenv"
    exit 1
}
if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
    Write-Error "Frontend dependencies missing. Run: npm --prefix frontend install"
    exit 1
}
if (-not (Test-Path (Join-Path $DesktopDir "node_modules"))) {
    Write-Error "Desktop dependencies missing. Run: npm --prefix desktop install"
    exit 1
}

Write-Host "Starting Vite dev server on http://127.0.0.1:5173..."
$ViteProc = Start-Process -FilePath "npm.cmd" -ArgumentList @("--prefix", $FrontendDir, "run", "dev", "--", "--host", "127.0.0.1", "--port", "5173", "--strictPort") -PassThru -NoNewWindow

try {
    $Ready = $false
    for ($i = 0; $i -lt 40; $i++) {
        Start-Sleep -Milliseconds 500
        try {
            $Resp = Invoke-WebRequest -Uri "http://127.0.0.1:5173" -UseBasicParsing -TimeoutSec 2
            if ($Resp.StatusCode -eq 200) { $Ready = $true; break }
        } catch {
            # Waiting for Vite
        }
    }
    if (-not $Ready) {
        throw "Vite dev server did not become ready on http://127.0.0.1:5173"
    }

    & npm --prefix $DesktopDir run build
    if ($LASTEXITCODE -ne 0) { throw "Desktop TypeScript build failed." }

    Remove-Item Env:ELECTRON_RUN_AS_NODE -ErrorAction SilentlyContinue
    $env:SMARTRETAIL_DEV_UI_ORIGIN = "http://127.0.0.1:5173"
    $ElectronBin = Join-Path $DesktopDir "node_modules\.bin\electron.cmd"
    & $ElectronBin $DesktopDir
} finally {
    if ($ViteProc -and -not $ViteProc.HasExited) {
        Stop-Process -Id $ViteProc.Id -Force -ErrorAction SilentlyContinue
    }
}
