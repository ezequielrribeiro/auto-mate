Set-ExecutionPolicy Bypass -Scope Process

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = Join-Path $root ".venv\Scripts\python.exe"

$env:PYTHONPATH = (Join-Path $root "src")

& $py (Join-Path $root "api_server.py") @args
exit $LASTEXITCODE
