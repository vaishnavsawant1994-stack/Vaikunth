$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location (Join-Path $root 'web')
try {
    npm run build
    if ($LASTEXITCODE) { throw 'Vite production build failed.' }
} finally { Pop-Location }
