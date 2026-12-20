<div align="center">

<img src="assets/ultron-banner.png" alt="ZENEX AGENT — OpenJarvis + OpenUltron" width="760">

# ZENEX AGENT (v1.1.0)

**Ein vereinigter, autonomer KI-Agent für Windows — entstanden durch die direkte Integration von [OpenJarvis](https://github.com/open-jarvis/OpenJarvis) und [OpenUltron](https://github.com/codeWithNitish01/OpenUltron).**

[![License](https://img.shields.io/badge/license-Apache%202.0-green)](LICENSE)
[![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6)](#installation-windows-1011)
[![RAM Target](https://img.shields.io/badge/RAM%20Ziel-%E2%89%A4%208%20GB-orange)](docs/ZENEX-ARCHITECTURE.md#ram-optimierung)
[![Cost](https://img.shields.io/badge/Kosten-%240%20Pflichtkosten-brightgreen)](#kostenlose-ki-modelle--limits)

</div>

---

## Überblick

ZENEX AGENT führt **OpenJarvis** (`fc8b114`, Apache-2.0) und **OpenUltron** (`3fd7ad9`, Apache-2.0) in **einer einzigen Windows-Anwendung** zusammen — mit dem originalen **OpenUltron-HUD-Design** (WebGL Neural Orb, Sentinel-3D-Hologramm, dunkles Sci-Fi-Interface, Themen-Auswahl, System-/Aktivitäts-Panels).

- **Ein gemeinsamer Agent, ein Start (`Start ZENEX.cmd`):** Keine zwei getrennten Programme nötig; beim ersten Start richtet `scripts/zenex-setup.ps1` fehlende Komponenten automatisch ein.
- **Lokales Multi-Modell-System (Hugging Face, v1.1.0):** Automatische Suche, Lizenzprüfung, Download und Verwaltung kostenloser **GGUF-Modelle** — mit Hardwareerkennung (`ultra_low` / `low` / `mid` / `high`), RAM-Sperre für ungeeignete Modelle und Wiederverwendung installierter Dateien.
- **Gemeinsames persistentes Aufgabengedächtnis & Übergabe:** Wenn Modell A (Planung) an Modell B (Coding/Android/Web) und Modell C (Tests/Review) übergibt oder ein Modell abstürzt, bleibt der gesamte Arbeitsstand erhalten (`src/zenex/shared_memory.py` & `src/zenex/multi_model.py`).
- **Übernehmen statt neu erfinden:** Original-Implementierungen beider Projekte bleiben erhalten; gezielte Erweiterungen liegen sauber getrennt in `src/zenex/`.
- **Deutsch & mehrsprachig:** Standardmäßig auf Deutsch (`de-DE`) konfiguriert — inkl. deutscher Sprachausgabe (`de-DE-ConradNeural`), deutscher Bestätigungs-/Stoppwörter (`ja`, `klar`, `nein`, `abbrechen`, `stopp`) und englischer/hindi Unterstützung.
- **Sprache UND Text parallel:** Direkt neben dem Mikrofon liegt das Texteingabefeld. Während der Sprachausgabe stehen **Pausieren / Fortsetzen** und **Stopp** bereit.
- **RAM-Ziel ≤ 8 GB:** Echtzeit-Überwachung des gesamten Prozessbaums (`src/zenex/ram_guard.py`) schützt 16-GB-PCs ohne NVIDIA-GPU (z. B. AMD Ryzen 5 7530U mit Radeon iGPU). Zu große lokale Modelle werden nicht automatisch geladen.
- **Autonome Softwareentwicklung:** Projektanalyse, Lesen/Schreiben/Bearbeiten, PowerShell/CMD-Befehle, Test-/Build-Ausführung und persistente Aufgabenverwaltung — nur auf explizit autorisierten Ordnern und mit Freigabe-Schutz für destruktive Aktionen.
- **Datenschutz:** Bindet lokal an `127.0.0.1`, maskiert API-Keys/Tokens/OTP/Kreditkartennummern über `ultron_safety.redact`. Keine Drittanbieter-Spenden-Popups.

---

## Funktionsübersicht

| Bereich | Enthalten | Herkunft |
|---|---|---|
| Benutzeroberfläche | Holografisches OpenUltron-HUD, Neural Orb, Sentinel 3D, Chat, Dashboard, Agents, Data Sources, Logs, Settings | OpenUltron + ZENEX Branding/Steuerung |
| Agenten-Framework | `orchestrator`, `native_react`, `native_openhands`, `deep_research`, `operative`, `monitor_operative`, `morning_digest`, `simple` | OpenJarvis |
| Spracheingabe | Browser-Spracherkennung (`de-DE`, `en-GB`, `en-US`, `en-IN`, `hi-IN`) + lokales Whisper + Wake Word + Voice ID | OpenUltron + ZENEX Deutsch |
| Sprachausgabe | Edge-TTS (`de-DE-ConradNeural` / `en-US-ChristopherNeural` / `hi-IN-MadhurNeural`), Browser-TTS, Kokoro + **Pause/Resume/Stop** | OpenUltron + ZENEX |
| Texteingabe | Paralleles Eingabefeld in der Voice-Bar + klassische Chat-Seite (`/`) | OpenUltron + ZENEX |
| PC- & Browser-Steuerung | Pilot Mode (Windows UI Automation + Playwright), Desktop Control, App Tracker, Vision Mode | OpenUltron |
| Autonome Dev-Tools | `/v1/zenex/dev/*` (autorisierte Ordner, Analyse, Lesen/Schreiben, Löschen mit Freigabe, PowerShell/CMD, persistente Tasks) | ZENEX (`src/zenex/dev_tools.py`) |
| RAM-Schutz | Prozessbaum-RSS, 8-GB-Budget, `gc.collect()`, Sperre für zu große lokale Modelle, `ULTRON_NUM_GPU=0`, `ULTRON_NUM_CTX=4096` | ZENEX (`src/zenex/ram_guard.py`) |
| Windows-Toolchain | Erkennt PowerShell, CMD, Python, Git, Node.js, npm, Java, Gradle, ADB, Ollama, Android SDK, Android Studio | ZENEX (`src/zenex/windows_env.py`) |

---

## Installation (Windows 10/11)

**Voraussetzungen (kein Docker, kein WSL, keine Cloud-VM, keine Kreditkarte nötig):**
- Windows 10 oder Windows 11
- Python 3.11 – 3.13
- Node.js 22+ & npm (für das HUD-Frontend)
- Mikrofon (optional, für Spracheingabe)

```powershell
git clone https://github.com/Baschar2010/ZENEX-AGENT.git
cd ZENEX-AGENT
.\Install ZENEX.cmd
```

Der automatische Einrichtungs-Assistent ([`scripts/zenex-setup.ps1`](scripts/zenex-setup.ps1)) erkennt Hardware (`x64`/`ARM64`, RAM, GPU, Speicherplatz), prüft/installiert Python über `winget`, baut `.venv` auf und lädt automatisch ein passendes kostenloses Hugging-Face-GGUF-Modell herunter. Unterstützt außerdem `-Mode update`, `-Mode repair` und `-Mode uninstall`.

Für eine kompakte Offline-Steuerung ohne Modell-Download:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\zenex-setup.ps1 -Mode install -SkipModelDownload
```

Ein klassisches Windows-Setup-Skript liegt unter [`installer/ZENEX-AGENT.iss`](installer/ZENEX-AGENT.iss) (kompilierbar mit Inno Setup: `iscc installer\ZENEX-AGENT.iss`).

### Starten

Doppelklick auf **`Start ZENEX.cmd`** oder im Terminal:

```powershell
.\Start ZENEX.cmd
```

RAM-Verbrauch und lokale Windows-Werkzeuge messen:

```powershell
python scripts\measure-ram.py
```

---

## Konfiguration

1. Kopiere [`config/cloud-keys.env.example`](config/cloud-keys.env.example) nach `%USERPROFILE%\.openjarvis\cloud-keys.env`.
2. Trage optional einen kostenlosen API-Key ein (z. B. NVIDIA NIM, OpenRouter oder Google Gemini).
3. Passe bei Bedarf [`config/zenex.toml`](config/zenex.toml) an.

> **Sicherheitshinweis:** Speichere niemals echte API-Keys, Passwörter oder Tokens in Git oder öffentlichen Dateien.

---

## Kostenlose KI-Modelle & Limits

Für die normale Nutzung sind **keine kostenpflichtigen Abonnements, keine Kreditkarte und keine kostenpflichtigen API-Keys** erforderlich. Wichtig: Kostenlose Cloud-Anbieter haben echte Limits — ZENEX AGENT behauptet nicht, dass sie unbegrenzt seien:

- **NVIDIA NIM (Free Tier, `build.nvidia.com`):** Kostenloses Konto, Raten-/Credit-Limits des Anbieters.
- **OpenRouter (`:free` Modelle):** Kostenlos für `:free`-IDs, mit täglichen/minütlichen Ratenlimits.
- **Google Gemini API (Free Tier):** RPM-/TPM-/Tageslimits gemäß Google AI Studio.
- **Lokales Ollama (z. B. `qwen3.5:2b`):** \$0 lokal, aber begrenzt durch 16 GB RAM und AMD-CPU ohne NVIDIA-GPU.

Die Live-Verfügbarkeit prüft `GET /v1/zenex/models/health`.

---

## Verzeichnisstruktur

```text
ZENEX-AGENT/
├── src/
│   ├── zenex/               # Integrationsschicht (RAM-Guard, Deutsch, Windows, Dev-Tools, Router)
│   └── ultron/              # OpenUltron inkl. OpenJarvis-Kern & minimalen Integrations-Patches
├── frontend/                # Originales OpenUltron-HUD (mit de-DE, Pause/Resume, ZENEX-Branding)
├── config/                  # zenex.toml & cloud-keys.env.example
├── scripts/                 # install-windows.ps1 & measure-ram.py
├── tests/                   # Integrations- & Sicherheitstests (test_zenex_integration.py)
├── docs/                    # ZENEX-ARCHITECTURE.md + Upstream-Dokumentation
├── Start ZENEX.cmd          # Einheitlicher Windows-Starter
├── LICENSE                  # Apache-2.0
└── NOTICE                   # Vollständige Copyright- & Attribution-Hinweise
```

---

## Tests

```powershell
python -m unittest discover -s tests -p "test_zenex_*.py" -v
cd frontend
npm run build
```

---

## Bekannte Einschränkungen

- **Keine dedizierte NVIDIA-GPU:** Lokale Modelle > ~3B Parameter (z. B. 8B Q4 ~6 GB) überschreiten auf einem 16-GB-System mit laufendem Windows häufig das freie RAM-Budget und werden vom RAM-Guard automatisch blockiert.
- **Browser-Spracherkennung:** Die Live-Erkennung im Browser (`ears: browser`) nutzt die Engine von Chrome/Edge (Internetverbindung); für vollständige Offline-Erkennung `ears: whisper` wählen.
- **Edge-TTS:** Die neuronale Stimme (`de-DE-ConradNeural`) benötigt Internetzugang; offline steht die Browser-/Windows-Sprachausgabe zur Verfügung.
- **Pilot Mode / UI Automation:** Zuverlässigkeit hängt von der Zielanwendung und dem verwendeten Modell ab; Abbruch jederzeit mit **Esc zweimal**.

---

## Lizenzen & Namensnennung

Veröffentlicht unter der **Apache License 2.0** ([`LICENSE`](LICENSE)). Vollständige Urheberrechts- und Drittanbieterhinweise (OpenJarvis / Stanford University, OpenUltron / Nitish, Lee Perry-Smith CC-BY-3.0, WeSpeaker CC-BY-4.0) stehen in [`NOTICE`](NOTICE).

ZENEX AGENT ist ein unabhängiges Projekt und steht in keiner offiziellen Verbindung zu den Autoren von OpenJarvis, der Stanford University oder dem Autor von OpenUltron.
