$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$stateFile = Join-Path $root '.local\dev\processes.json'
if (-not (Test-Path $stateFile)) { Write-Host 'No Vaikunth process record found.'; exit 0 }
$state = Get-Content -Raw $stateFile | ConvertFrom-Json
$known = Get-CimInstance Win32_Process
$toStop = [System.Collections.Generic.List[int]]::new()
$rootChecks = @(
    @{ pid=$state.backend_pid; start=$state.backend_start_utc; match={param($p) $p.CommandLine -and $p.CommandLine.IndexOf((Join-Path $root 'backend.main:app'),[StringComparison]::OrdinalIgnoreCase) -ge 0} },
    @{ pid=$state.frontend_pid; start=$state.frontend_start_utc; match={param($p) $p.CommandLine -and $p.CommandLine.IndexOf((Join-Path $root 'web\node_modules\vite\bin\vite.js'),[StringComparison]::OrdinalIgnoreCase) -ge 0} }
)
if ($state.ollama_pid) { $rootChecks += @{ pid=$state.ollama_pid; start=$state.ollama_start_utc; match={param($p) $p.CommandLine -and $p.CommandLine -match '(^|\s)serve(\s|$)'} } }
foreach ($check in $rootChecks) {
    $proc = $known | Where-Object { [int]$_.ProcessId -eq [int]$check.pid } | Select-Object -First 1
    if (-not $proc -or -not (& $check.match $proc)) { continue }
    $created = if ($proc.CreationDate) { ([datetime]$proc.CreationDate).ToUniversalTime() } else { $null }
    $expected = if ($check.start) { [datetime]::Parse($check.start).ToUniversalTime() } else { $null }
    if ($created -and $expected -and [math]::Abs(($created-$expected).TotalSeconds) -le 5 -and $toStop -notcontains [int]$proc.ProcessId) { $toStop.Add([int]$proc.ProcessId) }
}
$changed = $true
while ($changed) {
    $changed = $false
    foreach ($proc in $known) {
        if (($toStop -contains [int]$proc.ParentProcessId) -and ($toStop -notcontains [int]$proc.ProcessId)) {
            $toStop.Add([int]$proc.ProcessId); $changed = $true
        }
    }
}
if ($toStop.Count -eq 0) { Write-Warning 'No live Vaikunth processes matched the recorded process IDs and start times; leaving the state record for review.'; exit 1 }
foreach ($processId in @($toStop)) { Stop-Process -Id $processId -Force -ErrorAction SilentlyContinue }
Remove-Item -LiteralPath $stateFile -Force
Write-Host 'Stopped Vaikunth processes recorded by this workspace.'
