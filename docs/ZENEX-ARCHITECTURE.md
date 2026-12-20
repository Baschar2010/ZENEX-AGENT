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
| Lokales Ollama / GGUF (z. B. `qwen2.5-coder-3b-instruct-q4_k_m`) | \$0 (lokal, offline nach Download) | Begrenzt durch System-RAM, freien Speicherplatz und CPU/GPU |

---

## v1.1.0 Erweiterung: Lokales Multi-Modell-System (Hugging Face) & universelle Einrichtung

Ohne das originale OpenUltron-Design zu verändern, ergänzt `v1.1.0` vier schlanke Module in `src/zenex/` sowie ein standardmäßig einklappbares Panel (`ZenexMultiModelPanel.tsx`) im bestehenden `jv-right`-Layout:

| Modul | Verantwortung |
|---|---|
| `src/zenex/hardware_detect.py` | Universelle Erkennung von Windows-Version, CPU, `x64`/`ARM64`, Kernen, Gesamt-/freiem RAM, GPU/VRAM, freiem Speicherplatz und Beschleunigung (`cpu`, `cuda`, `vulkan`, `directml`) + Tiering (`ultra_low`, `low`, `mid`, `high`). |
| `src/zenex/hf_manager.py` | Live-Suche über die offizielle Hugging Face Hub API (`https://huggingface.co/api/models`), kuratierter kostenloser GGUF-Katalog, Lizenzprüfung (`apache-2.0`, `mit`, `qwen-research`, `llama3.2`, etc.), Download mit Resume/SHA256, RAM- und Speicherplatz-Vorprüfung **vor** dem Download sowie Wiederverwendung installierter Dateien. |
| `src/zenex/shared_memory.py` | Persistentes, atomar gespeichertes Aufgabengedächtnis (`zenex_memory/<task_id>.json`) mit Auftrag, Schritten, analysierten/geänderten/erstellten Dateien, Projektstruktur, Fehlern, Tests, offenen Aufgaben, nächsten Schritten, Entscheidungen und Handoff-Historie + `build_handoff_prompt()`. |
| `src/zenex/multi_model.py` | Rollenbasierte Modellauswahl (`planning`, `coding`, `testing`, `review`, `fast_chat`, `android`, `web`), Vermeidung unnötiger Wechsel, sequenzielles Entladen vor Modellwechsel (RAM-Ziel ≤ 8 GB), Fehler-/Absturzerkennung mit Cooldown und automatischem Failover ohne Fortschrittsverlust. |

### Neue API-Endpunkte (`/v1/zenex/*`)
- `GET /v1/zenex/hardware` — Hardwareprofil + empfohlene Rollen-Modelle
- `GET /v1/zenex/runtime` — Erkannte GGUF-Laufzeiten (`ollama`, `llama.cpp`)
- `GET /v1/zenex/hf/catalog`, `GET /v1/zenex/hf/search?q=...`, `GET /v1/zenex/hf/models`, `POST /v1/zenex/hf/download`, `DELETE /v1/zenex/hf/models/{model_id}`
- `GET/POST /v1/zenex/memory`, `GET/PATCH /v1/zenex/memory/{task_id}` (inkl. `handoff_prompt`)
- `GET /v1/zenex/orchestrator/state`, `POST /v1/zenex/orchestrator/select`, `POST /v1/zenex/orchestrator/handoff`, `POST /v1/zenex/orchestrator/failure`, `POST /v1/zenex/orchestrator/resume/{task_id}`

### Universeller Windows-Installer
- `Install ZENEX.cmd` + `scripts/zenex-setup.ps1` (`install` / `update` / `repair` / `uninstall`): erkennt Architektur (`x64`/`ARM64`), prüft/installiert Python über `winget`, erstellt `.venv`, wählt das passende kostenlose Hugging-Face-GGUF-Modell anhand der Hardware aus und prüft die Installation.
- `installer/ZENEX-AGENT.iss`: Inno-Setup-Skript für ein klassisches Windows-Setup (`iscc installer\ZENEX-AGENT.iss`). Hinweis: Auf Systemen ohne vorinstallierten Inno-Setup-Compiler kann das sofort nutzbare ZIP-Paket mit `Install ZENEX.cmd` verwendet werden.
