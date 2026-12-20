<#
.SYNOPSIS
  Universeller automatischer Windows-Setup-, Update-, Reparatur- und Deinstallations-Assistent fuer ZENEX AGENT.
.DESCRIPTION
  Erkennt Hardware (x64/ARM64, CPU, RAM, GPU, freier Speicher), prueft/installiert
  Python (falls fehlend via winget), erstellt .venv, installiert Laufzeiten,
  waehlt automatisch ein passendes kostenloses Hugging-Face-GGUF-Modell und
  ueberprueft die Installation.
#>
param(
    [ValidateSet("install", "update", "repair", "uninstall", "auto-model")]
    [string]$Mode = "install",
    [switch]$SkipModelDownload,
    [switch]$WithVoice,
    [switch]$WithDesktop
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$VenvDir = Join-Path $Root ".venv"
$PyExe = Join-Path $VenvDir "Scripts\python.exe"
$StateDir = Join-Path $env:USERPROFILE ".openjarvis"

function Write-Step([string]$Msg) {
    Write-Host "[ZENEX] $Msg" -ForegroundColor Cyan
}

if ($Mode -eq "uninstall") {
    Write-Step "Deinstalliere lokale ZENEX-AGENT-Umgebung (.venv)..."
    if (Test-Path $VenvDir) {
        Remove-Item -Recurse -Force $VenvDir
        Write-Host "Entfernt: $VenvDir"
    }
    $keep = Read-Host "Benutzerdaten & heruntergeladene Modelle unter $StateDir behalten? (J/n)"
    if ($keep -eq "n" -or $keep -eq "N") {
        if (Test-Path $StateDir) {
            Remove-Item -Recurse -Force $StateDir
            Write-Host "Entfernt: $StateDir"
        }
    }
    Write-Host "Saubere Deinstallation abgeschlossen." -ForegroundColor Green
    exit 0
}

# 1. Architektur & Python automatisch pruefen / installieren
$Arch = $env:PROCESSOR_ARCHITECTURE
Write-Step "System erkannt: Windows ($Arch), Modus: $Mode"

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Step "Python nicht gefunden - versuche automatische Installation via winget..."
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        $pkgId = if ($Arch -eq "ARM64") { "Python.Python.3.12" } else { "Python.Python.3.12" }
        winget install --id $pkgId --accept-source-agreements --accept-package-agreements -e
        $env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")
    } else {
        Write-Error "Python 3.11-3.13 und winget wurden nicht gefunden. Bitte installiere Python von python.org."
    }
}

# 2. Bei update: Git-Repo aktualisieren, sofern vorhanden
if ($Mode -eq "update" -and (Test-Path (Join-Path $Root ".git")) -and (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Step "Pruefe Repository-Updates..."
    git pull --ff-only
}

# 3. Virtuelle Umgebung erstellen oder bei repair neu aufbauen
if ($Mode -eq "repair" -and (Test-Path $VenvDir)) {
    Write-Step "Repariere .venv (erstelle neu)..."
    Remove-Item -Recurse -Force $VenvDir
}
if (-not (Test-Path $PyExe)) {
    Write-Step "Erstelle isolierte Python-Umgebung (.venv)..."
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        uv venv $VenvDir
    } else {
        python -m venv $VenvDir
    }
}

# 4. Pakete installieren (schlank, RAM-bewusst)
$Extras = @("server")
if ($WithVoice) { $Extras += "voice" }
if ($WithDesktop) { $Extras += "desktop", "ultron-desktop", "browser" }
$ExtraSpec = $Extras -join ","

Write-Step "Installiere ZENEX-Abhaengigkeiten ($ExtraSpec)..."
if (Get-Command uv -ErrorAction SilentlyContinue) {
    uv pip install --python $PyExe -e ".[$ExtraSpec]"
} else {
    & $PyExe -m pip install --upgrade pip --quiet
    & $PyExe -m pip install -e ".[$ExtraSpec]"
}

# 5. Beispiel-Konfiguration (optional, keine Pflicht-API-Keys!)
if (-not (Test-Path $StateDir)) {
    New-Item -ItemType Directory -Path $StateDir | Out-Null
}
$KeyTarget = Join-Path $StateDir "cloud-keys.env"
$KeyExample = Join-Path $Root "config\cloud-keys.env.example"
if (-not (Test-Path $KeyTarget) -and (Test-Path $KeyExample)) {
    Copy-Item $KeyExample $KeyTarget
}

# 6. Hardwareerkennung & automatische Modellauswahl/-installation via Hugging Face
$env:PYTHONPATH = "$(Join-Path $Root 'src');$env:PYTHONPATH"
Write-Step "Analysiere Hardware und empfehle passendes kostenloses GGUF-Modell..."
$HwJson = & $PyExe -c "import json; from zenex.hf_manager import recommend_models_for_hardware; print(json.dumps(recommend_models_for_hardware(), ensure_ascii=False))"
$Hw = $HwJson | ConvertFrom-Json
Write-Host ("  Stufe: {0} | RAM: {1:N1} GB | Frei: {2:N1} GB | Beschleunigung: {3}" -f `
    $Hw.hardware.tier, ($Hw.hardware.ram_total_mb / 1024), $Hw.hardware.disk_free_gb, ($Hw.hardware.acceleration -join ", "))
Write-Host ("  Hinweis: {0}" -f $Hw.hardware.tier_reason)

if (-not $SkipModelDownload -and -not $Hw.fallback_to_free_cloud) {
    $CodingModel = $Hw.recommended_by_role.coding
    if ($CodingModel) {
        Write-Step ("Lade passendes kostenloses Hugging-Face-Modell herunter (wiederverwendet vorhandene Dateien): {0}" -f $CodingModel.display_name)
        & $PyExe -c "from zenex.hf_manager import download_catalog_model; r = download_catalog_model('$($CodingModel.id)', background=False); print('Modell-Status:', r['state'])"
    }
} elseif ($Hw.fallback_to_free_cloud) {
    Write-Warning "Hardware zu schwach fuer lokale GGUF-Modelle. ZENEX wechselt auf kostenlose Cloud-Alternativen mit transparenten Limits."
}

# 7. Selbstpruefung
Write-Step "Fuehre abschliessende Selbstpruefung durch..."
& $PyExe -c "from zenex import __version__; from zenex.hf_manager import detect_local_runtimes; print('ZENEX AGENT v' + __version__, detect_local_runtimes())"

Write-Host ""
Write-Host "ZENEX AGENT Setup ($Mode) abgeschlossen! Starte mit: Start ZENEX.cmd" -ForegroundColor Green
