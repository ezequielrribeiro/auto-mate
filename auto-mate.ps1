Set-ExecutionPolicy Bypass -Scope Process

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$env:PYTHONPATH = (Join-Path $root "src") + ";" + $env:PYTHONPATH
if (Test-Path (Join-Path $root "packs")) {
    $env:AUTOMATE_PACKS = (Join-Path $root "packs")
}

$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    $py = (Get-Command python -ErrorAction SilentlyContinue).Source
    if (-not $py) { $py = "py" }
}

& $py -m automate @args
exit $LASTEXITCODE
