$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path .env)) { throw 'Configure .env using README.md first.' }
if (-not (Test-Path .venv\Scripts\python.exe)) {
    python -m venv .venv
    if ($LASTEXITCODE) { throw 'Virtual environment creation failed.' }
}
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if ($LASTEXITCODE) { throw 'Backend installation failed.' }
if (-not (Test-Path frontend\node_modules)) {
    npm.cmd --prefix frontend ci
    if ($LASTEXITCODE) { throw 'Frontend installation failed.' }
}
npm.cmd --prefix frontend run build
if ($LASTEXITCODE) { throw 'Frontend build failed.' }
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --workers 1 --no-access-log
