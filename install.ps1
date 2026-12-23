# Auto-Mate installer/updater for Windows (PowerShell 5.1+).
#
# Fresh install:
#   irm https://github.com/ezequielrribeiro/auto-mate/releases/latest/download/install.ps1 | iex
#
# Local bundle:
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
#
# Update:
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -Update

[CmdletBinding()]
param(
    [switch]$Update,
    [switch]$Rollback,
    [string]$Version = "",
    [string]$From = "",
    [string]$StatusFile = "",
    [string]$Agents = "auto",
    # MCP é opcional. O padrão integra apenas a skill + CLI.
    [string]$Mcp = "off",
    [switch]$NoSkill,
    [switch]$NoCore,
    [switch]$NoPacks,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$Repo = "ezequielrribeiro/auto-mate"
$PacksRepo = "ezequielrribeiro/auto-mate-packs"
$LatestManifest = "https://github.com/$Repo/releases/latest/download/release.json"
$LatestPacksManifest = "https://github.com/$PacksRepo/releases/latest/download/release.json"
$StateDir = if ($env:AUTOMATE_HOME) { $env:AUTOMATE_HOME } else { Join-Path $env:LOCALAPPDATA "automate" }
$UpdatesDir = Join-Path $StateDir "updates"
$StatusFile = if ($StatusFile) { $StatusFile } else { Join-Path $UpdatesDir "last-status.json" }
$PreviousDir = Join-Path $UpdatesDir "previous"
$PythonPin = "3.12"

function Write-Step([string]$Message) {
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Invoke-Checked {
    param([string[]]$Command, [string]$What)
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $Command[0] @($Command[1..($Command.Count - 1)]) 2>&1 | ForEach-Object { Write-Host "    $_" }
        $exit = $LASTEXITCODE
        if ($null -eq $exit) { $exit = 0 }
    }
    finally {
        $ErrorActionPreference = $previous
    }
    if ($exit -ne 0) {
        throw "$What failed (exit $exit)"
    }
}

function Refresh-Path {
    $machine = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $user = [Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = "$machine;$user"
}

function Add-ToUserPath([string]$Directory) {
    if (-not $Directory) { return }
    $current = [Environment]::GetEnvironmentVariable("Path", "User")
    $parts = @($current -split ";" | Where-Object { $_ })
    if ($parts -notcontains $Directory) {
        $next = (@($parts) + $Directory) -join ";"
        [Environment]::SetEnvironmentVariable("Path", $next, "User")
    }
    if (($env:Path -split ";") -notcontains $Directory) {
        $env:Path = "$Directory;$env:Path"
    }
}

function Ensure-Uv {
    $existing = Get-Command uv -ErrorAction SilentlyContinue
    if ($existing -and $existing.Source -notmatch '\\\.venv\\') {
        Write-Host "    uv: $($existing.Source)"
        return
    }
    if ($existing) {
        Write-Warning "uv encontrado apenas no checkout ($($existing.Source)); instalando uma copia persistente"
    }
    Write-Step "Installing uv"
    $installed = $false
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        try {
            Invoke-Checked @("winget", "install", "--id", "astral-sh.uv", "-e", "--silent", "--accept-package-agreements", "--accept-source-agreements") "winget install uv"
            $installed = $true
        }
        catch {
            Write-Warning "winget failed: $($_.Exception.Message)"
        }
    }
    if (-not $installed) {
        Invoke-Checked @("powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", "irm https://astral.sh/uv/install.ps1 | iex") "uv installer"
    }
    Refresh-Path
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw "uv was installed but is not on PATH. Open a new terminal and run this installer again."
    }
}

function Ensure-Python {
    Write-Step "Provisioning Python $PythonPin"
    Invoke-Checked @("uv", "python", "install", $PythonPin) "uv python install"
}

function Read-Manifest([string]$PathOrUrl) {
    if ($PathOrUrl -match "^https?://") {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        return Invoke-RestMethod -Uri $PathOrUrl -UseBasicParsing
    }
    $path = $PathOrUrl
    if (Test-Path -LiteralPath $path -PathType Container) {
        $path = Join-Path $path "release.json"
    }
    return Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json
}

function Get-ManifestBase([string]$PathOrUrl) {
    if ($PathOrUrl -match "^https?://") {
        return $PathOrUrl.Substring(0, $PathOrUrl.LastIndexOf("/"))
    }
    if (Test-Path -LiteralPath $PathOrUrl -PathType Container) { return (Resolve-Path $PathOrUrl).Path }
    return (Split-Path -Parent (Resolve-Path $PathOrUrl).Path)
}

function Resolve-ManifestSource {
    if ($From) { return $From }
    return $LatestManifest
}

function Get-Artifact {
    param([string]$Name, [string]$Base, [string]$Dest)
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Dest) | Out-Null
    if ($Base -match "^https?://") {
        $url = "$Base/$Name"
        Invoke-WebRequest -Uri $url -OutFile $Dest -UseBasicParsing
    }
    else {
        $source = Join-Path $Base $Name
        if (-not (Test-Path -LiteralPath $source)) { throw "artifact not found: $source" }
        $sourceFull = [IO.Path]::GetFullPath($source)
        $destFull = [IO.Path]::GetFullPath($Dest)
        if ($sourceFull -ne $destFull) {
            Copy-Item -LiteralPath $source -Destination $Dest -Force
        }
    }
    return $Dest
}

function Assert-Hash([string]$Path, [string]$Expected) {
    if (-not $Expected) { return }
    $actual = (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLower()
    if ($actual -ne $Expected.ToLower()) {
        throw "SHA256 mismatch for $Path`: $actual"
    }
}

function Get-ToolBin {
    try {
        $bin = (& uv tool dir --bin 2>$null | Select-Object -First 1)
        if ($bin) { return $bin.Trim() }
    }
    catch { }
    return (Join-Path $env:USERPROFILE ".local\bin")
}

function Get-ToolPython {
    $toolDir = (& uv tool dir 2>$null | Select-Object -First 1)
    if (-not $toolDir) { return $null }
    $candidate = Join-Path $toolDir.Trim() "automate\Scripts\python.exe"
    if (Test-Path -LiteralPath $candidate) { return $candidate }
    return $null
}

function Get-PacksSource {
    param($Manifest)
    if ($env:AUTOMATE_PACKS_RELEASE) { return $env:AUTOMATE_PACKS_RELEASE }
    if ($Manifest.packs_release) { return [string]$Manifest.packs_release }
    return $LatestPacksManifest
}

function Save-Previous {
    param($Manifest, [string]$Base, [string]$VersionName)
    if (Test-Path -LiteralPath $PreviousDir) {
        Remove-Item -LiteralPath $PreviousDir -Recurse -Force
    }
    New-Item -ItemType Directory -Force -Path $PreviousDir | Out-Null
    $wheel = Join-Path $PreviousDir "automate-$VersionName-py3-none-any.whl"
    $saved = $false
    try {
        $tag = "v$VersionName"
        $url = "https://github.com/$Repo/releases/download/$tag/automate-$VersionName-py3-none-any.whl"
        Invoke-WebRequest -Uri $url -OutFile $wheel -UseBasicParsing
        $saved = $true
    }
    catch {
        $cached = Join-Path (Join-Path $UpdatesDir $VersionName) "automate-$VersionName-py3-none-any.whl"
        if (Test-Path -LiteralPath $cached) {
            Copy-Item -LiteralPath $cached -Destination $wheel -Force
            $saved = $true
        }
    }
    $installerSha = ""
    if ($PSCommandPath -and (Test-Path -LiteralPath $PSCommandPath)) {
        $savedInstaller = Join-Path $PreviousDir "install.ps1"
        Copy-Item -LiteralPath $PSCommandPath -Destination $savedInstaller -Force
        $installerSha = (Get-FileHash -LiteralPath $savedInstaller -Algorithm SHA256).Hash.ToLower()
    }
    if ($saved) {
        $sha = (Get-FileHash -LiteralPath $wheel -Algorithm SHA256).Hash.ToLower()
        $previous = [ordered]@{
            schema            = $Manifest.schema
            version           = $VersionName
            python            = $Manifest.python
            installer         = $Manifest.installer
            installer_sha256  = $installerSha
            core              = [ordered]@{ wheel = (Split-Path -Leaf $wheel); sha256 = $sha }
            packs_release     = (Get-PacksSource $Manifest)
            notes             = ""
        }
        $previous | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $PreviousDir "release.json") -Encoding UTF8
        Write-Host "    previous version saved in $PreviousDir"
    }
    else {
        Write-Warning "could not save the previous wheel for rollback"
    }
    $oldDir = Join-Path $UpdatesDir $VersionName
    $oldPacks = Join-Path $oldDir "packs-release.json"
    if (Test-Path -LiteralPath $oldPacks) {
        Copy-Item -LiteralPath $oldPacks -Destination (Join-Path $PreviousDir "packs-release.json") -Force -ErrorAction SilentlyContinue
        try {
            $pm = Get-Content -LiteralPath $oldPacks -Raw -Encoding UTF8 | ConvertFrom-Json
            foreach ($name in $pm.packs.PSObject.Properties.Name) {
                $file = Join-Path $oldDir $pm.packs.$name.file
                if (Test-Path -LiteralPath $file) {
                    Copy-Item -LiteralPath $file -Destination (Join-Path $PreviousDir $pm.packs.$name.file) -Force
                }
            }
        }
        catch { }
    }
}

function Stop-McpServers {
    $procs = @()
    try {
        $procs = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
            $_.Name -ieq "automate-mcp.exe" -or
            ($_.Name -ieq "python.exe" -and $_.CommandLine -match "(-m\s+automate\.mcp)")
        } | Where-Object { $_.ProcessId -ne $PID })
    }
    catch { }
    if ($procs.Count -eq 0) { return }
    Write-Host ""
    Write-Host "Aviso: o(s) servidor(es) MCP do Auto-Mate em execucao serao encerrados para atualizar o nucleo:" -ForegroundColor Yellow
    foreach ($p in $procs) {
        Write-Host "    - $($p.Name) (PID $($p.ProcessId))"
        & taskkill /F /T /PID $p.ProcessId 2>&1 | Out-Null
    }
    Write-Host "    Os agentes reconectam o MCP na proxima chamada; se necessario, reinicie o agente."
    Start-Sleep -Milliseconds 700
}

function Get-CliPath {
    $candidate = Join-Path (Get-ToolBin) "auto-mate.exe"
    if (Test-Path -LiteralPath $candidate) { return $candidate }
    return "auto-mate"
}

function Install-Core {
    param($Manifest, [string]$Base, [string]$WorkDir)
    Write-Step "Installing Auto-Mate $($Manifest.version)"
    $core = $Manifest.core
    $wheel = Get-Artifact -Name $core.wheel -Base $Base -Dest (Join-Path $WorkDir $core.wheel)
    Assert-Hash $wheel $core.sha256
    $args = @("tool", "install", "--python", $PythonPin, "--force")
    $args += $wheel
    $attempt = 0
    while ($true) {
        Stop-McpServers
        try {
            Invoke-Checked (@("uv") + $args) "uv tool install"
            break
        }
        catch {
            $attempt++
            if ($attempt -ge 3) { throw }
            Write-Warning "uv tool install falhou; aguardando liberacao de arquivos e tentando de novo ($attempt/3)"
            Start-Sleep -Seconds 1
        }
    }
    $bin = Get-ToolBin
    Add-ToUserPath $bin
    if (-not (Get-Command auto-mate -ErrorAction SilentlyContinue)) {
        $env:Path = "$bin;$env:Path"
    }
}

function Install-Packs {
    param($Manifest, [string]$WorkDir)
    if ($NoPacks) {
        Write-Step "Skipping packs (-NoPacks)"
        return
    }
    Write-Step "Installing packs"
    $source = Get-PacksSource $Manifest
    $base = Get-ManifestBase $source
    $packsManifest = Read-Manifest $source
    foreach ($name in $packsManifest.packs.PSObject.Properties.Name) {
        $pack = $packsManifest.packs.$name
        $file = Get-Artifact -Name $pack.file -Base $base -Dest (Join-Path $WorkDir $pack.file)
        Assert-Hash $file $pack.sha256
        Invoke-Checked @((Get-CliPath), "/pack", "install", "--ref", $file, "--force") "install pack $name"
    }
}

function Prepare-Config {
    Write-Step "Preparing config"
    Invoke-Checked @((Get-CliPath), "migrate", "--quiet") "auto-mate migrate"
}

function Integrate {
    Write-Step "Integrating agents"
    $args = @("setup", "--agents", $Agents, "--mcp", $Mcp, "--force")
    if ($NoSkill) { $args += "--no-skill" }
    Invoke-Checked (@((Get-CliPath)) + $args) "auto-mate setup"
    Invoke-Checked @((Get-CliPath), "doctor") "auto-mate doctor"
}

function Install-FromManifest {
    param($Manifest, [string]$Base, [string]$WorkDir)
    if ($DryRun) {
        Write-Host "dry-run: would install $($Manifest.version) from $Base"
        return
    }
    $current = ""
    try { $current = ((& (Get-CliPath) --version) -replace "^auto-mate\s+", "").Trim() } catch { }
    if ($Update -and $current -and $current -ne $Manifest.version) {
        Save-Previous -Manifest $Manifest -Base $Base -VersionName $current
    }
    if (-not $NoCore) {
        Install-Core -Manifest $Manifest -Base $Base -WorkDir $WorkDir
    }
    Prepare-Config
    Install-Packs -Manifest $Manifest -WorkDir $WorkDir
    Integrate
}

function Invoke-Rollback {
    Write-Step "Rolling back"
    $manifestPath = Join-Path $PreviousDir "release.json"
    if (-not (Test-Path -LiteralPath $manifestPath)) {
        throw "no previous version saved in $PreviousDir"
    }
    $manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $wheel = Get-ChildItem -LiteralPath $PreviousDir -Filter "*.whl" | Select-Object -First 1
    if (-not $wheel) { throw "previous wheel not found" }
    if ($DryRun) {
        Write-Host "dry-run: would rollback to $($manifest.version)"
        return
    }
    Stop-McpServers
    Invoke-Checked @("uv", "tool", "install", "--python", $PythonPin, "--force", $wheel.FullName) "uv tool install (rollback)"
    $packsManifestPath = Join-Path $PreviousDir "packs-release.json"
    if (-not $NoPacks -and (Test-Path -LiteralPath $packsManifestPath)) {
        $packsManifest = Get-Content -LiteralPath $packsManifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($name in $packsManifest.packs.PSObject.Properties.Name) {
            $pack = $packsManifest.packs.$name
            $file = Join-Path $PreviousDir $pack.file
            if (Test-Path -LiteralPath $file) {
                Invoke-Checked @((Get-CliPath), "/pack", "install", "--ref", $file, "--force") "rollback pack $name"
            }
        }
    }
    Prepare-Config
    Integrate
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
$statusVersion = ""
$statusExit = 0
$statusError = ""

try {
    Write-Step "Auto-Mate installer"
    Write-Host "    state: $StateDir"

    if ($Rollback) {
        Ensure-Uv
        Invoke-Rollback
        Write-Step "Rollback complete"
    }
    else {
        Ensure-Uv
        Ensure-Python

        $source = Resolve-ManifestSource
        $manifest = Read-Manifest $source
        $statusVersion = [string]$manifest.version
        $base = Get-ManifestBase $source
        if ($Version -and $Version -ne $manifest.version) {
            throw "manifest version $($manifest.version) does not match -Version $Version"
        }

        $work = Join-Path $UpdatesDir $manifest.version
        New-Item -ItemType Directory -Force -Path $work | Out-Null

        Install-FromManifest -Manifest $manifest -Base $base -WorkDir $work

        Write-Step "Done"
        $bin = Get-ToolBin
        Write-Host "    auto-mate: $(Join-Path $bin 'auto-mate.exe')"
        Write-Host "    Open a new terminal if the command is not found."
        Write-Host "    Update later with: auto-mate update"
    }
}
catch {
    $statusExit = 1
    $statusError = $_.Exception.Message
    Write-Host ""
    Write-Host "ERRO: $statusError" -ForegroundColor Red
}
finally {
    try {
        [ordered]@{
            version  = $statusVersion
            exit     = $statusExit
            finished = ($statusExit -eq 0)
            error    = $statusError
            at       = (Get-Date).ToString("o")
        } | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath $StatusFile -Encoding UTF8
    }
    catch { }
}

if ($statusExit -ne 0) { exit $statusExit }
