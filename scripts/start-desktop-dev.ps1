param(
    [string]$DataDir = ''
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$env:PATH = [Environment]::GetEnvironmentVariable('PATH','Machine') + ';' + [Environment]::GetEnvironmentVariable('PATH','User') + ';C:\Users\omgaj\.cargo\bin;C:\Program Files\Tesseract-OCR;C:\Program Files\eSpeak NG'
$env:VAIKUNTH_PROJECT_ROOT = $root
$env:VAIKUNTH_PYTHON = Join-Path $root '.venv\Scripts\python.exe'
$env:VAIKUNTH_MODEL = 'llama3.2:latest'
$desktopData = if ([string]::IsNullOrWhiteSpace($DataDir)) { Join-Path $root '.local\dev\desktop-data' } else { [System.IO.Path]::GetFullPath($DataDir) }
foreach ($name in 'setup','ai','voice','vision') { New-Item -ItemType Directory -Force -Path (Join-Path $desktopData $name) | Out-Null }
$env:VAIKUNTH_SETUP_DIR = Join-Path $desktopData 'setup'
$env:VAIKUNTH_AI_DIR = Join-Path $desktopData 'ai'
$env:VAIKUNTH_VOICE_DIR = Join-Path $desktopData 'voice'
$env:VAIKUNTH_VISION_DIR = Join-Path $desktopData 'vision'
$env:TESSDATA_PREFIX = Join-Path $desktopData 'vision\tessdata'
$env:VAIKUNTH_RUNTIME_LOG_DIR = Join-Path $desktopData 'logs'
if (-not (Test-Path $env:VAIKUNTH_PYTHON)) { throw 'Run scripts/setup-dev.ps1 first.' }
Push-Location (Join-Path $root 'web')
try { npm run desktop:dev; if ($LASTEXITCODE) { throw 'Vaikunth Desktop development session failed.' } }
finally { Pop-Location; & (Join-Path $PSScriptRoot 'stop-desktop-dev.ps1') }
