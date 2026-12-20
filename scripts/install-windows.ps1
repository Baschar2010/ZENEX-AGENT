<#
.SYNOPSIS
  Installiert ZENEX AGENT auf Windows 10/11 ohne Docker, WSL oder Pflicht-Cloud-VM.
.DESCRIPTION
  Richtet eine lokale Python-.venv (3.11-3.13) ein, installiert Abhaengigkeiten
  und baut optional das OpenUltron-HUD-Frontend mit Node.js 22+.
#>
param(
    [switch]$SkipFrontend,
    [switch]$WithVoice,
    [switch]$WithDesktop
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "== ZENEX AGENT Windows Setup ==" -ForegroundColor Cyan

# 1. Python pruefen
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Error "Python 3.11-3.13 wurde nicht gefunden. Bitte installiere Python von python.org."
}
$pyVer = python --version
Write-Host "Python gefunden: $pyVer"

# 2. Virtuelle Umgebung erstellen / wiederverwenden
$venvDir = Join-Path $Root ".venv"
if (-not (Test-Path $venvDir)) {
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        Write-Host "Erstelle .venv mit uv..."
        uv venv $venvDir
    } else {
        Write-Host "Erstelle .venv mit python -m venv..."
        python -m venv $venvDir
    }
}

$py = Join-Path $venvDir "Scripts\python.exe"

# 3. Paket installieren (minimal / RAM-bewusst)
$extras = @("server")
if ($WithVoice) { $extras += "voice" }
if ($WithDesktop) { $extras += "desktop", "ultron-desktop", "browser" }
$extraSpec = $extras -join ","

Write-Host "Installiere ZENEX AGENT (Extras: $extraSpec)..."
if (Get-Command uv -ErrorAction SilentlyContinue) {
    uv pip install --python $py -e ".[$extraSpec]"
} else {
    & $py -m pip install --upgrade pip
    & $py -m pip install -e ".[$extraSpec]"
}

# 4. Beispiel-Konfiguration vorbereiten (ohne bestehende Keys zu ueberschreiben)
$cfgDir = Join-Path $env:USERPROFILE ".openjarvis"
if (-not (Test-Path $cfgDir)) {
    New-Item -ItemType Directory -Path $cfgDir | Out-Null
}
$keyTarget = Join-Path $cfgDir "cloud-keys.env"
$keyExample = Join-Path $Root "config\cloud-keys.env.example"
if (-not (Test-Path $keyTarget) -and (Test-Path $keyExample)) {
    Copy-Item $keyExample $keyTarget
    Write-Host "Beispiel-Key-Datei angelegt: $keyTarget (optional ausfuellen)"
}

# 5. Frontend bauen
if (-not $SkipFrontend) {
    if (Get-Command npm -ErrorAction SilentlyContinue) {
        Write-Host "Installiere Frontend-Abhaengigkeiten und baue HUD..."
        Push-Location (Join-Path $Root "frontend")
        try {
            npm install --no-audit --no-fund
            npm run build
        } finally {
            Pop-Location
        }
    } else {
        Write-Warning "Node.js/npm nicht gefunden - Frontend-Build uebersprungen."
    }
}

Write-Host ""
Write-Host "Fertig! Starte ZENEX AGENT mit: Start ZENEX.cmd" -ForegroundColor Green
