Set-ExecutionPolicy Bypass -Scope Process

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = Join-Path $root ".venv\Scripts\python.exe"

if (-not (Test-Path $py)) {
    Write-Error "Venv nao encontrado: $py. Rode o instalador primeiro."
    exit 1
}

$env:PYTHONPATH = (Join-Path $root "src")
$packs = Join-Path $root "packs"
if (Test-Path $packs) { $env:AUTOMATE_PACKS = $packs }

& $py -m auto-mate migrate --quiet
& $py -m automate @args
exit $LASTEXITCODE
