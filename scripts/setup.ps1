# One-time setup: Python venv + backend deps, frontend deps, Ollama check.
# Usage (from the repo root):  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$model = if ($env:OLLAMA_MODEL) { $env:OLLAMA_MODEL } else { "qwen2.5:7b-instruct" }

Write-Host "== Backend (Python) ==" -ForegroundColor Cyan
Push-Location "$root\backend"
if (-not (Test-Path ".venv\Scripts\python.exe")) { python -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install --disable-pip-version-check -q -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
Pop-Location

Write-Host "== Frontend (Node) ==" -ForegroundColor Cyan
Push-Location "$root\frontend"
npm install --no-fund --no-audit
if ($LASTEXITCODE -ne 0) { throw "npm install failed" }
Pop-Location

Write-Host "== Ollama ==" -ForegroundColor Cyan
try {
    $tags = Invoke-RestMethod -Uri "http://localhost:11434/api/tags" -TimeoutSec 5
    if ($tags.models.name -contains $model) {
        Write-Host "Ollama is running and '$model' is installed." -ForegroundColor Green
    } else {
        Write-Host "Ollama is running but '$model' is missing. Run:  ollama pull $model" -ForegroundColor Yellow
    }
} catch {
    Write-Host "Ollama is not reachable on :11434. Install from https://ollama.com, start it, then: ollama pull $model" -ForegroundColor Yellow
    Write-Host "(The app still starts; AI extraction will fail safely until Ollama is available.)"
}
Write-Host "`nSetup complete. Start the app with:  powershell -ExecutionPolicy Bypass -File scripts\start.ps1" -ForegroundColor Green
