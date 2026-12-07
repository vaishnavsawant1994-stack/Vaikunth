$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$env:PATH = [Environment]::GetEnvironmentVariable('PATH','Machine') + ';' + [Environment]::GetEnvironmentVariable('PATH','User') + ';C:\Users\omgaj\.cargo\bin;C:\Program Files\Tesseract-OCR;C:\Program Files\eSpeak NG'
Set-Location (Join-Path $root 'web')
npm run desktop:build
if ($LASTEXITCODE) { throw 'Tauri Windows build failed.' }
