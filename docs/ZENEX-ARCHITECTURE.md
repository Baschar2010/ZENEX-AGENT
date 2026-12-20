# ZENEX AGENT v1.0 — Architektur & Ursprungsmatrix

## Zentrale Erkenntnis aus der Quellcode-Analyse

Bei der Prüfung beider offiziellen Repositorys wurde festgestellt:

| Projekt | Repository | Basis-Commit | Lizenz | Rolle in ZENEX AGENT |
|---|---|---|---|---|
| **OpenJarvis** | https://github.com/open-jarvis/OpenJarvis | `fc8b114` | Apache-2.0 | Ursprungs-Framework (959 Python-Module in `src/openjarvis/`) |
| **OpenUltron** | https://github.com/codeWithNitish01/OpenUltron | `3fd7ad9` | Apache-2.0 | Direkter Apache-2.0-Fork von OpenJarvis mit 956/959 Backend-Modulen + 28 Ultron-Modulen + Neural-Orb-HUD |
| **ZENEX AGENT** | https://github.com/Baschar2010/ZENEX-AGENT | `v1.0.0` | Apache-2.0 | Einheitliche Integration, RAM-Guard, Deutsch, TTS-Steuerung, Windows-Dev-Tools |

Statt zwei getrennte Programme nebeneinander zu starten, vereint ZENEX AGENT beide Implementierungen in **einem einzigen Server, einer gemeinsamen Benutzeroberfläche und einer zentralen Steuerung**.

## Herkunft der Komponenten

### Aus OpenJarvis (`open-jarvis/OpenJarvis`, `fc8b114`)
- Agenten-Architektur (`orchestrator`, `native_react`, `native_openhands`, `deep_research`, `operative`, `monitor_operative`, `morning_digest`, `simple`)
- Engine- & Inferenz-Abstraktion (`src/ultron/engine/`)
- Speicher- & Retrieval-System (`src/ultron/memory/`)
- Tool-, MCP-, Skill-, Channel-, Scheduler-, Trace- und Eval-Subsysteme
- Sicherheits- & Policy-Schicht (`src/ultron/security/`)
- Nachgezogene Hilfsfunktion `src/ultron/core/ollama_host.py` (normalisiert `OLLAMA_HOST` auch ohne `http://`)
- Aktuelle Sicherheits-Untergrenzen aus `pyproject.toml` (`pyarrow>=26.0.1`, `filelock>=4.3.3`, `lxml>=6.2.1`)

### Aus OpenUltron (`codeWithNitish01/OpenUltron`, `3fd7ad9`)
- Originales **OpenUltron-Design** (`frontend/src/pages/UltronPage.tsx`, WebGL Neural Orb, Classic Web, Sentinel-3D-Hologramm, Farben, Animationen, Sidebar, Chat, Dashboard, Data Sources, Agents, Logs, Settings)
- Sprachpipeline (`ultron_voice.py`, `voice_id.py`, `owner_lock.py`, `ultron_desktop.py`)
- Windows-Desktop- & Pilot-Steuerung (`pilot_mode.py`, `pc_control.py`, `desktop_control.py`, `browser_control.py`, `pilot_cursor.py`, `pilot_pill.py`, `cursor_render.py`)
- Sicherheits- & Redaction-Filter (`ultron_safety.py`)
- Assistenten-Tools, Vision-Mode, Sentinel-Mode, Self-Dev, App-Tracker & Phone-Link

### Neu in `src/zenex/` (Integrationsschicht)
- `src/zenex/ram_guard.py` — Echtzeit-RSS-Messung des gesamten Prozessbaums (`psutil`), 8-GB-Zielbudget, Warn-/Sperrschwellen (`6.5 GB` / `7.5 GB`), Schutz vor automatischem Laden zu großer lokaler Modelle, `ZENEX_MAX_CONCURRENT_INFERENCE=1`, `gc.collect()`
- `src/zenex/de_locale.py` — Deutsche Spracherkennung (Heuristik ohne Zusatz-RAM), deutsche Edge-TTS-Stimme (`de-DE-ConradNeural`), DE/EN/HI-Bestätigungs- und Stopp-Regexes
- `src/zenex/windows_env.py` — Erkennung lokaler Windows-Entwicklungswerkzeuge (PowerShell, CMD, Python, Git, Node.js, npm, Java, Gradle, ADB, Ollama, Android SDK, Android Studio)
- `src/zenex/model_health.py` — Prüfung kostenloser Cloud-Anbieter (NVIDIA NIM, OpenRouter `:free`, Gemini Free Tier, OmniRoute) + lokales Ollama + RAM-Vorprüfung + ehrliche Limit-Hinweise
- `src/zenex/dev_tools.py` — Autorisierte Projektordner, Projektanalyse, Lesen/Schreiben, Löschen/destruktive Befehle nur mit expliziter Freigabe (`confirmed=true`), Path-Traversal-Schutz, Secret-Redaction, persistenter Task-Store (`zenex_tasks.json`)
- `src/zenex/router.py` — FastAPI-Router unter `/v1/zenex/*`, eingebunden direkt in `ultron.server.app.create_app`

## API-Endpunkte der Integrationsschicht

| Methode | Pfad | Funktion |
|---|---|---|
| `GET` | `/v1/zenex/status` | Version, Upstream-Commits, Echtzeit-RAM (Prozessbaum), Windows-Tools, Aufgabenanzahl |
| `POST` | `/v1/zenex/gc` | Nicht benötigten Python-Speicher freigeben |
| `GET` | `/v1/zenex/models/health` | Status kostenloser Anbieter, lokales Ollama, RAM-Tauglichkeit |
| `GET/POST/PATCH/DELETE` | `/v1/zenex/tasks` | Persistente mehrstufige Aufgaben speichern und fortsetzen |
| `GET/POST` | `/v1/zenex/dev/authorized` / `authorize` | Projektordner explizit freigeben |
| `POST` | `/v1/zenex/dev/analyze` | Projektstruktur, Sprachen und Manifeste analysieren |
| `POST` | `/v1/zenex/dev/read` / `write` / `delete` | Dateien lesen/schreiben/freigabepflichtig löschen |
| `POST` | `/v1/zenex/dev/command` | PowerShell/CMD-Befehle im autorisierten Ordner (destruktive Muster gesperrt) |

## RAM-Optimierung (Zielhardware: Windows 11, Ryzen 5 7530U, 16 GB RAM, keine NVIDIA-GPU)

Standardwerte in `Start ZENEX.cmd` und `zenex.ram_guard.apply_low_ram_defaults()`:
- `ZENEX_RAM_BUDGET_MB=8192`
- `ZENEX_MAX_CONCURRENT_INFERENCE=1`
- `ULTRON_NUM_GPU=0` (kein NVIDIA CUDA vorausgesetzt)
- `ULTRON_NUM_CTX=4096` (halbiert KV-Cache-Speicher gegenüber `8192`)
- `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_NUM_PARALLEL=1`
- `OMP_NUM_THREADS=4`, `OPENBLAS_NUM_THREADS=4`

## Kostenlose KI-Modelle & tatsächliche Einschränkungen

ZENEX AGENT setzt **keine Kreditkarte, kein kostenpflichtiges Abo und keinen Pflicht-API-Key** voraus. Es gibt jedoch **keinen unbegrenzt kostenlosen Cloud-Anbieter**:

| Anbieter | Kosten | Tatsächliche Limits |
|---|---|---|
| NVIDIA NIM (`build.nvidia.com`) | \$0 im Free Tier | Raten- und Credit-Limits gemäß Anbieter |
| OpenRouter (`:free` Modelle) | \$0 für `:free` IDs | Tägliche/minütliche Ratenlimits; Modellliste ändert sich |
| Google Gemini API | \$0 im Free Tier | RPM/TPM/Tageslimits gemäß Google AI Studio |
| Lokales Ollama (z. B. `qwen3.5:2b`) | \$0 (lokal) | Begrenzt durch 16 GB System-RAM und AMD CPU/iGPU |
