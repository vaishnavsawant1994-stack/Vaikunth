param([switch]$IncludeWake)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if (-not (Test-Path '.venv\Scripts\python.exe')) {
    if (Get-Command py -ErrorAction SilentlyContinue) { py -3.12 -m venv .venv } else { throw 'Python launcher is required. Install Python 3.12 first.' }
}
$python = Join-Path $root '.venv\Scripts\python.exe'
& $python -m pip install --upgrade pip
if ($LASTEXITCODE) { throw 'pip upgrade failed.' }
& $python -m pip install -r backend/requirements.txt -r backend/requirements-dev.txt -r backend/requirements-voice.txt
if ($LASTEXITCODE) { throw 'Python dependency installation failed.' }
if ($IncludeWake) {
    & $python -m pip install -r backend/requirements-wake.txt
    if ($LASTEXITCODE) { throw 'Optional wake-word dependencies failed to install.' }
}
& $python -m pip check
if ($LASTEXITCODE) { throw 'Python dependency check failed.' }
Push-Location web
try {
    npm ci
    if ($LASTEXITCODE) { throw 'npm ci failed.' }
} finally { Pop-Location }
Write-Host 'Vaikunth development dependencies are ready.' -ForegroundColor Green
