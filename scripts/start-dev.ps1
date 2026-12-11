param(
    [string]$Model = 'llama3.2:latest',
    [ValidateRange(1024,65535)][int]$ApiPort = 8000,
    [ValidateRange(1024,65535)][int]$WebPort = 5173,
    [string]$StateRoot = '.local\dev'
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$env:PATH = [Environment]::GetEnvironmentVariable('PATH','Machine') + ';' + [Environment]::GetEnvironmentVariable('PATH','User')
$env:PATH += ';C:\Program Files\Tesseract-OCR;C:\Program Files\eSpeak NG'
$stateRoot = [System.IO.Path]::GetFullPath((Join-Path $root $StateRoot))
$localRoot = [System.IO.Path]::GetFullPath((Join-Path $root '.local')) + [System.IO.Path]::DirectorySeparatorChar
if (-not $stateRoot.StartsWith($localRoot,[System.StringComparison]::OrdinalIgnoreCase)) { throw 'StateRoot must remain inside the repository .local directory.' }
$logRoot = Join-Path $stateRoot 'logs'
New-Item -ItemType Directory -Force -Path $logRoot,(Join-Path $stateRoot 'setup'),(Join-Path $stateRoot 'ai'),(Join-Path $stateRoot 'voice'),(Join-Path $stateRoot 'vision') | Out-Null
if ($ApiPort -eq $WebPort) { throw 'API and web ports must be different.' }
foreach ($port in $ApiPort,$WebPort) {
    $listener = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($listener) { throw "Port $port is already in use by PID $($listener.OwningProcess). Stop that service or configure an alternate port." }
}
$ollamaStarted = $false
try { Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3 | Out-Null } catch {
    $ollama = Get-Command ollama.exe -ErrorAction SilentlyContinue
    if (-not $ollama) { throw 'Ollama is not reachable and ollama.exe is not on PATH.' }
    $ollamaProcess = Start-Process -FilePath $ollama.Source -ArgumentList 'serve' -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logRoot 'ollama.log') -RedirectStandardError (Join-Path $logRoot 'ollama-error.log')
    $ollamaStarted = $true
    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 1
        try { Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' -TimeoutSec 2 | Out-Null; $ready = $true; break } catch {}
    }
    if (-not $ready) { throw 'Ollama did not become ready; see .local/dev/logs/ollama-error.log.' }
}
$tags = Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3
if (-not (($tags.models | ForEach-Object { $_.name }) -contains $Model)) { throw "Ollama model '$Model' is not installed. Select an installed model in Settings > Setup AI." }
$env:VAIKUNTH_MODEL = $Model
$env:VAIKUNTH_API_TARGET = "http://127.0.0.1:$ApiPort"
$env:VAIKUNTH_ALLOWED_ORIGIN = "http://127.0.0.1:$WebPort"
$env:VAIKUNTH_SETUP_DIR = Join-Path $stateRoot 'setup'
$env:VAIKUNTH_AI_DIR = Join-Path $stateRoot 'ai'
$env:VAIKUNTH_VOICE_DIR = Join-Path $stateRoot 'voice'
$env:VAIKUNTH_VISION_DIR = Join-Path $stateRoot 'vision'
$env:TESSDATA_PREFIX = Join-Path $stateRoot 'vision\tessdata'
$python = Join-Path $root '.venv\Scripts\python.exe'
$node = (Get-Command node.exe -ErrorAction Stop).Source
$vite = Join-Path $root 'web\node_modules\vite\bin\vite.js'
if (-not (Test-Path $python) -or -not (Test-Path $vite)) { throw 'Run scripts/setup-dev.ps1 first.' }
$backend = Start-Process -FilePath $python -ArgumentList @('-m','uvicorn','backend.main:app','--host','127.0.0.1','--port',"$ApiPort",'--reload') -WorkingDirectory $root -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logRoot 'backend.log') -RedirectStandardError (Join-Path $logRoot 'backend-error.log')
$frontend = Start-Process -FilePath $node -ArgumentList @($vite,'--host','127.0.0.1','--port',"$WebPort",'--strictPort') -WorkingDirectory (Join-Path $root 'web') -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logRoot 'frontend.log') -RedirectStandardError (Join-Path $logRoot 'frontend-error.log')
$state = [ordered]@{ backend_pid=$backend.Id; backend_start_utc=$backend.StartTime.ToUniversalTime().ToString('o'); frontend_pid=$frontend.Id; frontend_start_utc=$frontend.StartTime.ToUniversalTime().ToString('o'); api_port=$ApiPort; web_port=$WebPort; ollama_pid=if($ollamaStarted){$ollamaProcess.Id}else{$null}; ollama_start_utc=if($ollamaStarted){$ollamaProcess.StartTime.ToUniversalTime().ToString('o')}else{$null}; model=$Model; started=(Get-Date).ToUniversalTime().ToString('o') }
$state | ConvertTo-Json | Set-Content -Encoding UTF8 (Join-Path $stateRoot 'processes.json')
$healthy = $false
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 1
    try { Invoke-RestMethod "http://127.0.0.1:$ApiPort/api/health" -TimeoutSec 2 | Out-Null; $healthy = $true; break } catch {}
}
if (-not $healthy) { throw 'Backend did not become ready; inspect .local/dev/logs.' }
Write-Host "Vaikunth backend: http://127.0.0.1:$ApiPort (model $Model)"
Write-Host "Vaikunth frontend: http://127.0.0.1:$WebPort"
Write-Host "Development state and logs: $stateRoot"
