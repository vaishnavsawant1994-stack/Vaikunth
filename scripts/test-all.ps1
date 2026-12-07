$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$env:PATH = [Environment]::GetEnvironmentVariable('PATH','Machine') + ';' + [Environment]::GetEnvironmentVariable('PATH','User')
$env:TESSDATA_PREFIX = Join-Path $root '.local\dev\vision\tessdata'
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw 'Run scripts/setup-dev.ps1 first.' }
& $python -m pip check
if ($LASTEXITCODE) { throw 'pip check failed.' }
& $python -m pytest backend/tests -q
if ($LASTEXITCODE) { throw 'Backend regression tests failed.' }
& (Join-Path $PSScriptRoot 'build-web.ps1')
