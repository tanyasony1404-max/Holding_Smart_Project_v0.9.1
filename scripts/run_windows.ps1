$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    throw "Python launcher (py) is not installed. Install Python 3.11 or newer first."
}

if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
    py -3.11 -m venv .venv
}

& ".\.venv\Scripts\python.exe" -m pip install --upgrade pip
& ".\.venv\Scripts\python.exe" -m pip install -e ".[dev]"
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }

if (-not $env:HOLDING_SMART_DB) {
    $env:HOLDING_SMART_DB = Join-Path $Root "holding_smart_dev.sqlite3"
}

Write-Host "Starting Holding Smart in development mode."
Write-Host "Dashboard: http://127.0.0.1:8000/"
Write-Host "API docs:  http://127.0.0.1:8000/docs"
& ".\.venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
