# Run every automated check: backend pytest, frontend vitest, frontend type-check + build.
# Usage (from the repo root):  powershell -ExecutionPolicy Bypass -File scripts\test.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$failed = @()

Write-Host "== Backend: pytest ==" -ForegroundColor Cyan
Push-Location "$root\backend"
& .\.venv\Scripts\python.exe -m pytest -q
if ($LASTEXITCODE -ne 0) { $failed += "backend tests" }
Pop-Location

Push-Location "$root\frontend"
Write-Host "== Frontend: vitest ==" -ForegroundColor Cyan
npm test
if ($LASTEXITCODE -ne 0) { $failed += "frontend tests" }
Write-Host "== Frontend: type-check + build ==" -ForegroundColor Cyan
npm run build
if ($LASTEXITCODE -ne 0) { $failed += "frontend build" }
Pop-Location

if ($failed.Count) { Write-Host "FAILED: $($failed -join ', ')" -ForegroundColor Red; exit 1 }
Write-Host "All checks passed." -ForegroundColor Green
