$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$env:PATH = [Environment]::GetEnvironmentVariable('PATH','Machine') + ';' + [Environment]::GetEnvironmentVariable('PATH','User') + ';C:\Users\omgaj\.cargo\bin;C:\Program Files\Tesseract-OCR;C:\Program Files\eSpeak NG'
$env:TESSDATA_PREFIX = Join-Path $root '.local\dev\vision\tessdata'
Set-Location (Join-Path $root 'web')
cargo fmt --manifest-path src-tauri/Cargo.toml --check
if ($LASTEXITCODE) { throw 'Rust formatting check failed.' }
cargo test --manifest-path src-tauri/Cargo.toml
if ($LASTEXITCODE) { throw 'Rust tests failed.' }
cargo check --manifest-path src-tauri/Cargo.toml
if ($LASTEXITCODE) { throw 'Tauri cargo check failed.' }
Set-Location $root
& (Join-Path $root '.venv\Scripts\python.exe') -m pytest backend/tests/test_desktop_runtime.py -q
if ($LASTEXITCODE) { throw 'Desktop API security tests failed.' }
