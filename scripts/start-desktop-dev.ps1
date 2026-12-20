param(
    [string]$DataDir = '',
    [string]$TauriConfig = '',
    [switch]$PrepareOnly
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$env:PATH = [Environment]::GetEnvironmentVariable('PATH','Machine') + ';' + [Environment]::GetEnvironmentVariable('PATH','User') + ';C:\Users\omgaj\.cargo\bin;C:\Program Files\Tesseract-OCR;C:\Program Files\eSpeak NG'
$env:VAIKUNTH_PROJECT_ROOT = $root
$env:VAIKUNTH_PYTHON = Join-Path $root '.venv\Scripts\python.exe'
$env:VAIKUNTH_MODEL = 'llama3.2:latest'
$desktopData = if ([string]::IsNullOrWhiteSpace($DataDir)) { Join-Path $root '.local\dev\desktop-data' } else { [System.IO.Path]::GetFullPath($DataDir) }
$localDataRoot = [System.IO.Path]::GetFullPath((Join-Path $root '.local'))
$localDataPrefix = $localDataRoot.TrimEnd([System.IO.Path]::DirectorySeparatorChar) + [System.IO.Path]::DirectorySeparatorChar
if ($desktopData -ne $localDataRoot -and -not $desktopData.StartsWith($localDataPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw 'Desktop development data must remain inside the repository .local directory.'
}
$env:CARGO_TARGET_DIR = Join-Path $desktopData 'target'
$tauriConfigPath = ''
if (-not [string]::IsNullOrWhiteSpace($TauriConfig)) {
    $tauriConfigPath = (Resolve-Path -LiteralPath $TauriConfig -ErrorAction Stop).Path
    $localRoot = [System.IO.Path]::GetFullPath((Join-Path $root '.local')) + [System.IO.Path]::DirectorySeparatorChar
    if (-not $tauriConfigPath.StartsWith($localRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw 'A custom Tauri config must be stored inside the repository .local directory.'
    }
}
foreach ($name in 'appdata','localappdata','setup','ai','voice','vision','logs') { New-Item -ItemType Directory -Force -Path (Join-Path $desktopData $name) | Out-Null }
# Redirect child processes that consult Windows environment variables.
$env:APPDATA = Join-Path $desktopData 'appdata'
$env:LOCALAPPDATA = Join-Path $desktopData 'localappdata'
$env:VAIKUNTH_WINDOW_STATE_DIR = Join-Path $desktopData 'window-state'
$appDirectories = [ordered]@{
    config = Join-Path $desktopData 'tauri-config'
    data = Join-Path $desktopData 'tauri-data'
    localData = Join-Path $desktopData 'tauri-localdata'
    cache = Join-Path $desktopData 'tauri-cache'
    log = Join-Path $desktopData 'logs'
}
$tauriProfileConfig = Join-Path $desktopData 'tauri-profile.conf.json'
@{ app = @{ appDirectoriesOverride = $appDirectories } } | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $tauriProfileConfig -Encoding UTF8
foreach ($path in $appDirectories.Values) { New-Item -ItemType Directory -Force -Path $path | Out-Null }
$env:VAIKUNTH_SETUP_DIR = Join-Path $desktopData 'setup'
$env:VAIKUNTH_AI_DIR = Join-Path $desktopData 'ai'
$env:VAIKUNTH_VOICE_DIR = Join-Path $desktopData 'voice'
$env:VAIKUNTH_VISION_DIR = Join-Path $desktopData 'vision'
$env:TESSDATA_PREFIX = Join-Path $desktopData 'vision\tessdata'
$env:VAIKUNTH_RUNTIME_LOG_DIR = Join-Path $desktopData 'logs'
if (-not (Test-Path $env:VAIKUNTH_PYTHON)) { throw 'Run scripts/setup-dev.ps1 first.' }
if ($PrepareOnly) {
    [ordered]@{
        appdata = $env:APPDATA
        localappdata = $env:LOCALAPPDATA
        window_state = $env:VAIKUNTH_WINDOW_STATE_DIR
        tauri_directories = $appDirectories
        tauri_profile_config = $tauriProfileConfig
        setup = $env:VAIKUNTH_SETUP_DIR
        ai = $env:VAIKUNTH_AI_DIR
        voice = $env:VAIKUNTH_VOICE_DIR
        vision = $env:VAIKUNTH_VISION_DIR
        logs = $env:VAIKUNTH_RUNTIME_LOG_DIR
        cargo_target = $env:CARGO_TARGET_DIR
        tauri_config = $tauriConfigPath
    } | ConvertTo-Json -Compress
    return
}
Push-Location (Join-Path $root 'web')
$tauriArgs = @('run','desktop:dev')
if ($tauriConfigPath) {
    $tauriArgs += @('--','--config',$tauriConfigPath,'--config',$tauriProfileConfig)
} else {
    $tauriArgs += @('--','--config',$tauriProfileConfig)
}
try { npm @tauriArgs; if ($LASTEXITCODE) { throw 'Vaikunth Desktop development session failed.' } }
finally { Pop-Location; & (Join-Path $PSScriptRoot 'stop-desktop-dev.ps1') }
