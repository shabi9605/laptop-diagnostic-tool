# Windows: create the environment on first use, build the UI if missing, start the app.
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
$python = '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
  & python -c 'import sys; sys.exit(sys.version_info < (3, 12))'
  if ($LASTEXITCODE) { throw 'Python 3.12 or newer is required.' }
  & python -m venv .venv
  & $python -m pip install -q -r requirements\windows.txt
  if ($LASTEXITCODE) { throw 'Installing Python packages failed.' }
}
if (-not (Test-Path 'backend\app\static')) {
  Push-Location frontend
  try {
    & npm.cmd ci; if ($LASTEXITCODE) { throw 'npm ci failed.' }
    & npm.cmd run build; if ($LASTEXITCODE) { throw 'The UI build failed.' }
  } finally { Pop-Location }
}
$env:PYTHONPATH = 'backend'
& $python -m app @args
exit $LASTEXITCODE
