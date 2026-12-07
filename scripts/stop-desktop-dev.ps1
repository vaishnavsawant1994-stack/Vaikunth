$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$file = Join-Path $root '.local\dev\desktop\vite-process.json'
if (-not (Test-Path $file)) { Write-Host 'No Vaikunth desktop-owned Vite process was recorded.'; exit 0 }
$s = Get-Content -Raw $file | ConvertFrom-Json
$p = Get-CimInstance Win32_Process -Filter "ProcessId=$([int]$s.pid)" -ErrorAction SilentlyContinue
if (-not $p -or -not $p.CommandLine -or $p.CommandLine.IndexOf((Join-Path $root 'web\node_modules\vite\bin\vite.js'),[StringComparison]::OrdinalIgnoreCase) -lt 0) { Write-Warning 'The recorded process is gone or no longer identifies this Vaikunth workspace; leaving it alone.'; Remove-Item -LiteralPath $file -Force; exit 0 }
$created=([datetime]$p.CreationDate).ToUniversalTime();$expected=[datetime]::Parse($s.started).ToUniversalTime()
if ([math]::Abs(($created-$expected).TotalSeconds) -gt 5) { throw 'Recorded Vite PID was reused; refusing to stop it.' }
Stop-Process -Id ([int]$s.pid) -Force
Remove-Item -LiteralPath $file -Force
Write-Host 'Stopped the Vite process owned by Vaikunth desktop development.'
