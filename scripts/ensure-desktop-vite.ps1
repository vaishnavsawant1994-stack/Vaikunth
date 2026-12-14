$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$stateDir = Join-Path $root '.local\dev\desktop'
New-Item -ItemType Directory -Force -Path $stateDir | Out-Null
$listener = Get-NetTCPConnection -State Listen -LocalPort 5173 -ErrorAction SilentlyContinue | Select-Object -First 1
if ($listener) {
    try {
        $html = (Invoke-WebRequest 'http://127.0.0.1:5173' -UseBasicParsing -TimeoutSec 3).Content
        if ($html -match '/@vite/client' -and $html -match 'Vaikunth') { Write-Host 'Reusing the already running local Vaikunth Vite server.'; exit 0 }
    } catch {}
    throw "Port 5173 is occupied by PID $($listener.OwningProcess), which is not a Vaikunth Vite server."
}
$node = (Get-Command node.exe -ErrorAction Stop).Source
$vite = Join-Path $root 'web\node_modules\vite\bin\vite.js'
if (-not (Test-Path $vite)) { throw 'Run scripts/setup-dev.ps1 first.' }
$out = Join-Path $stateDir 'vite.log'; $err = Join-Path $stateDir 'vite-error.log'
$proc = Start-Process -FilePath $node -ArgumentList @($vite,'--host','127.0.0.1','--port','5173','--strictPort') -WorkingDirectory (Join-Path $root 'web') -WindowStyle Hidden -PassThru -RedirectStandardOutput $out -RedirectStandardError $err
$proc.Refresh()
@{pid=$proc.Id; started=$proc.StartTime.ToUniversalTime().ToString('o'); workspace=$root} | ConvertTo-Json | Set-Content -Encoding UTF8 (Join-Path $stateDir 'vite-process.json')
$ready = $false
for ($i=0; $i -lt 30; $i++) { Start-Sleep -Milliseconds 500; try { $html=(Invoke-WebRequest 'http://127.0.0.1:5173' -UseBasicParsing -TimeoutSec 2).Content; if($html -match '/@vite/client' -and $html -match 'Vaikunth'){$ready=$true;break} } catch {} }
if (-not $ready) { throw "Vite did not become ready. Inspect $err." }
