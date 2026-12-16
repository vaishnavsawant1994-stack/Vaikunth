$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$venvPython = Join-Path $root '.venv\Scripts\python.exe'
$python = if (Test-Path $venvPython) { $venvPython } else { (Get-Command python -ErrorAction Stop).Source }
& $python -m pip install -r backend/requirements-desktop.txt
if ($LASTEXITCODE) { throw 'Desktop Python dependencies failed.' }
$base = Join-Path $root '.local\desktop-python'
$dist = Join-Path $base 'dist'; $work = Join-Path $base 'build'; $spec = Join-Path $base 'spec'
New-Item -ItemType Directory -Force -Path $dist,$work,$spec | Out-Null
& $python -m PyInstaller --noconfirm --clean --onedir --name VaikunthBackend --distpath $dist --workpath $work --specpath $spec --collect-all faster_whisper --collect-all ctranslate2 --collect-all piper --collect-all onnxruntime --collect-all tzdata --hidden-import keyring.backends.Windows --hidden-import boto3 --hidden-import google.genai backend/desktop_runtime.py
if ($LASTEXITCODE) { throw 'PyInstaller backend build failed.' }
$resource = Join-Path $root 'web\src-tauri\resources\backend'
New-Item -ItemType Directory -Force -Path $resource | Out-Null
Copy-Item -Path (Join-Path $dist 'VaikunthBackend\*') -Destination $resource -Recurse -Force
Write-Host "Desktop FastAPI runtime staged under $resource"
