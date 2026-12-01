# Start backend (FastAPI :8089) and frontend (Vite :5189) in this console. Ctrl+C stops both.
# Usage (from the repo root):  powershell -ExecutionPolicy Bypass -File scripts\start.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = "$root\backend\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) { throw "Backend venv not found. Run scripts\setup.ps1 first." }
if (-not (Test-Path "$root\frontend\node_modules")) { throw "Frontend deps not found. Run scripts\setup.ps1 first." }

foreach ($port in 8089, 5189) {
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
        throw "Port $port is already in use. Stop the other process (or a previous WorkflowPilot run) first."
    }
}

Write-Host "Starting backend on http://127.0.0.1:8089 ..." -ForegroundColor Cyan
$backend = Start-Process -FilePath $python -NoNewWindow -PassThru -ArgumentList @(
    "-m", "uvicorn", "app.main:create_app", "--factory", "--app-dir", "$root\backend",
    "--host", "127.0.0.1", "--port", "8089"
)
try {
    Write-Host "Starting frontend on http://localhost:5189 ..." -ForegroundColor Cyan
    Write-Host "Open http://localhost:5189 in your browser. Press Ctrl+C to stop." -ForegroundColor Green
    npm --prefix "$root\frontend" run dev
} finally {
    if ($backend -and -not $backend.HasExited) {
        Stop-Process -Id $backend.Id -Force
        Write-Host "Backend stopped."
    }
}
