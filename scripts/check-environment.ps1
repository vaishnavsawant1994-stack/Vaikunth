$ErrorActionPreference = 'Continue'
$env:PATH = [Environment]::GetEnvironmentVariable('PATH','Machine') + ';' + [Environment]::GetEnvironmentVariable('PATH','User')
Write-Host 'Vaikunth local environment' -ForegroundColor Cyan
Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version, BuildNumber, OSArchitecture | Format-List
Get-CimInstance Win32_Processor | Select-Object -First 1 Name, NumberOfCores, NumberOfLogicalProcessors | Format-List
Get-CimInstance Win32_ComputerSystem | ForEach-Object { 'RAM: {0:N1} GiB' -f ($_.TotalPhysicalMemory / 1GB) }
Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion, @{n='ReportedVRAMGiB';e={[math]::Round($_.AdapterRAM / 1GB, 1)}} | Format-Table -AutoSize
Get-PSDrive C, F -ErrorAction SilentlyContinue | Select-Object Name, @{n='FreeGiB';e={[math]::Round($_.Free / 1GB, 1)}} | Format-Table -AutoSize
foreach ($name in 'git','py','node','npm','code','ollama','ffmpeg','ffprobe','tesseract','pdftoppm','pdfinfo','espeak-ng','rustc','cargo','cl') {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if ($cmd) {
        $version = try { (& $name --version 2>&1 | Select-Object -First 1).ToString() } catch { 'installed; version check unavailable' }
        '{0}: {1}' -f $name, $version
    } else { '{0}: missing' -f $name }
}
if (Get-Command py -ErrorAction SilentlyContinue) { py --list }
foreach ($port in 8000,5173,11434) {
    $listener = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($listener) { 'Port {0}: listening on {1}, PID {2}' -f $port,$listener.LocalAddress,$listener.OwningProcess } else { 'Port {0}: free' -f $port }
}
