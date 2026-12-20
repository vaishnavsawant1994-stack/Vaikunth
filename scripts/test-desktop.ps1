$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$env:PATH = [Environment]::GetEnvironmentVariable('PATH','Machine') + ';' + [Environment]::GetEnvironmentVariable('PATH','User') + ';C:\Users\omgaj\.cargo\bin;C:\Program Files\Tesseract-OCR;C:\Program Files\eSpeak NG'
$env:TESSDATA_PREFIX = Join-Path $root '.local\dev\vision\tessdata'
$profileScript = Join-Path $PSScriptRoot 'start-desktop-dev.ps1'
$profileVariables = @('APPDATA','LOCALAPPDATA','CARGO_TARGET_DIR','VAIKUNTH_PROJECT_ROOT','VAIKUNTH_PYTHON','VAIKUNTH_MODEL','VAIKUNTH_WINDOW_STATE_DIR','VAIKUNTH_SETUP_DIR','VAIKUNTH_AI_DIR','VAIKUNTH_VOICE_DIR','VAIKUNTH_VISION_DIR','VAIKUNTH_RUNTIME_LOG_DIR')
$originalProfileEnvironment = @{}
foreach ($name in $profileVariables) { $originalProfileEnvironment[$name] = [Environment]::GetEnvironmentVariable($name, 'Process') }
try {
    $qaProfile = Join-Path $root '.local\qa-desktop-profile-check'
    $prepared = & $profileScript -DataDir $qaProfile -PrepareOnly | ConvertFrom-Json
    $tauriConfig = Get-Content -LiteralPath $prepared.tauri_profile_config -Raw | ConvertFrom-Json
    $expectedLocalData = Join-Path $qaProfile 'tauri-localdata'
    if ($prepared.localappdata -ne (Join-Path $qaProfile 'localappdata') -or
        $prepared.window_state -ne (Join-Path $qaProfile 'window-state') -or
        $prepared.cargo_target -ne (Join-Path $qaProfile 'target') -or
        $tauriConfig.app.appDirectoriesOverride.localData -ne $expectedLocalData) {
        throw 'Desktop QA profile does not isolate Tauri, WebView, and Cargo state.'
    }
    $ownerPathRejected = $false
    try { & $profileScript -DataDir $originalProfileEnvironment.APPDATA -PrepareOnly | Out-Null }
    catch { if ($_.Exception.Message -like '*must remain inside the repository .local directory*') { $ownerPathRejected = $true } else { throw } }
    if (-not $ownerPathRejected) { throw 'Desktop QA accepted a path outside the repository .local directory.' }
    Write-Host 'Desktop QA profile isolation checks passed.'
}
finally {
    foreach ($name in $profileVariables) { [Environment]::SetEnvironmentVariable($name, $originalProfileEnvironment[$name], 'Process') }
}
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
