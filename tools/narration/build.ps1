# Rebuild the narrated WorkflowPilot videos from docs/media/demo.webm.
# Usage (from the repo root):
#   powershell -ExecutionPolicy Bypass -File tools\narration\build.ps1 [-Setup] [-ModelDir <dir>] [-WhisperModel <dir>]
# -Setup creates the isolated environment tools\narration\.venv (Python 3.14) from requirements-lock.txt.
# Model files are never downloaded by this script; see tools\narration\README.md.
param(
    [switch]$Setup,
    [string]$ModelDir = $env:WP_KOKORO_MODEL_DIR,
    [string]$WhisperModel = $env:WP_WHISPER_MODEL
)
$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$root = Split-Path -Parent (Split-Path -Parent $here)
$python = Join-Path $here ".venv\Scripts\python.exe"

if ($Setup -or -not (Test-Path $python)) {
    Write-Host "== Creating isolated narration environment (tools\narration\.venv) ==" -ForegroundColor Cyan
    py -3.14 -m venv (Join-Path $here ".venv")
    if ($LASTEXITCODE -ne 0) { throw "Python 3.14 is required (py -3.14)." }
    & $python -m pip install --disable-pip-version-check -q -r (Join-Path $here "requirements-lock.txt")
    if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
}
if ($ModelDir) { $env:WP_KOKORO_MODEL_DIR = $ModelDir }
if ($WhisperModel) { $env:WP_WHISPER_MODEL = $WhisperModel }
$env:PYTHONIOENCODING = "utf-8"

Push-Location $root
try {
    foreach ($step in "synthesize", "align", "assemble", "export", "voice_check", "verify") {
        Write-Host "== $step ==" -ForegroundColor Cyan
        & $python (Join-Path $here "$step.py")
        if ($LASTEXITCODE -ne 0) { throw "$step failed" }
    }
} finally {
    Pop-Location
}
Write-Host "Done: docs\media\demo-narrated.mp4, demo-narrated-subtitled.mp4, demo-captions.srt/.vtt, narration-evidence.json" -ForegroundColor Green
