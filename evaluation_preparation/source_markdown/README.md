# Evaluation Preparation Documents

**Project:** AI-Based Digital Twin for Sustainable Crop Growth (Buckwheat Digital Twin)
**Team:** Muhammad Haseeb, Muhammad Areel Ashfaq · **Supervisor:** Ms. Rabia Khan · Lahore Garrison University
**Prepared:** 25 October 2026, from an inspection of `D:\haseeb-fyp`, `D:\Greenhouse_DigitalTwin` (ESP32 firmware) and `D:\Raspberry Pi code\GreenhouseDigitalTwin` (Pi logger). No project file was changed; these documents are new files only.

## The documents

Each topic has an English version and a Roman Urdu version with the same facts.

| # | English | Roman Urdu | What it is for |
|---|---|---|---|
| 1 | `01_Tools_Technologies_English` | `01_Tools_Technologies_Roman_Urdu` | Every technology, library, protocol and API actually used; why chosen; alternatives |
| 2 | `02_Machine_Learning_Models_English` | `02_Machine_Learning_Models_Roman_Urdu` | The seven forecasting models, the data split, metrics, saved files, and the rule-based 3D twin |
| 3 | `03_Project_Overview_English` | `03_Project_Overview_Roman_Urdu` | Domain, problem, solution, novelty, objectives, scope; 30 s / 1 min / 3 min explanations |
| 4 | `04_Software_Walkthrough_English` | `04_Software_Walkthrough_Roman_Urdu` | Every page and chart, recorded vs optimum values, and a live demonstration script |
| 5 | `05_Diagrams_Requirements_Testing_English` | `05_Diagrams_Requirements_Testing_Roman_Urdu` | Every diagram, all FRQ/NFRQ requirements with status, test cases, traceability, gaps |
| – | `Things_To_Confirm_Before_Evaluation` | (Roman Urdu summary at the end) | Only the items that could not be verified or need action |

Every document ends with its own question bank (basic, understanding, why-chosen, implementation, challenging).

## Suggested study order
1. **Document 3 (Overview):** learn the 30-second and 3-minute explanations first.
2. **Document 4 (Walkthrough):** practise the demonstration script with the app open.
3. **Document 2 (Models and twin):** the most technical; read sections A, D, E and F carefully.
4. **Document 1 (Tools):** for "why this technology?" questions.
5. **Document 5 (Diagrams, requirements, testing):** keep the report open beside it.
6. **Things to Confirm:** do items 1–6 on your laptop before the evaluation day.

Read the version that is easier for you first, then use the other to practise answering in English.

## Inventory of the important project files

| Area | Path | Purpose |
|---|---|---|
| Entry points | `src/buckwheat_twin/__main__.py`, `ui/app.py` | Commands `app`, `train`, `summary`, `photos`, `check3d`; starts the window |
| Settings | `src/buckwheat_twin/config.py`, `config.example.toml`, `.env.example` | Dataset paths, live URL and interval, thresholds; dashboard sign-in (values never shown here) |
| Data | `src/buckwheat_twin/data/` (`schema.py`, `importer.py`, `quality.py`, `integrity.py`, `photos.py`, `store.py`) | Sensor definitions, read-only import, issues and gaps, plain-language integrity, photo links, SQLite |
| Live | `src/buckwheat_twin/live/` (`client.py`, `credentials.py`), `ui/live_feed.py` | Sign-in and `/api/sensors` polling with back-off |
| Analysis | `src/buckwheat_twin/analysis/` (`camera.py`, `photo_pipeline.py`) | Camera positions, photo measurement |
| Machine learning | `src/buckwheat_twin/ml/` (`dataset.py`, `models.py`, `evaluate.py`, `forward.py`) | Features and split, 7 models, evaluation, forecast past the recording |
| Simulation | `src/buckwheat_twin/simulation/` (`rules.py`, `recorded.py`, `scenario.py`, `matching.py`, `frames.py`, `blender_build.py`) | Rule-based plant model, recorded conditions, what-if, 3D state choice, Blender builds |
| 3D viewer | `src/buckwheat_twin/viewer/` (`scheme.py`, `bridge.py`, `library.py`, `web/viewer.js`, `web/vendor/three`) | `twin://` scheme, Qt WebEngine bridge, plant libraries, Three.js page |
| Interface | `src/buckwheat_twin/ui/` | Six pages, main window, theme, widgets |
| 3D assets | `assets/buckwheat_model.blend`, `assets/buckwheat_generator.py`, `assets/exported/` | Blender model and generator; exported GLB libraries |
| Scripts | `scripts/` | Dataset audit, photo overview, Blender export, Windows build, icon |
| Tests | `tests/` (16 files, 129 tests) | Automated unit, integration and interface tests |
| Dataset | `dataset/data/data/2026/09/<day>/sensor_data.csv`, `dataset/images/` | 16 daily CSV files (3,116 readings), photographs |
| App database | `app_data/twin.sqlite3` | Photo analysis, camera positions, sowing date, forecast results (run of 16 Oct 2026) |
| Saved models (evidence) | `models/` | 48 model files created on 24 Oct 2026, with manifest and loading script |
| Documentation | `README.md`, `docs/user_guide.md`, `docs/requirements_and_architecture.md`, `docs/*.pdf` | Setup, user guide, design notes, proposal, old SRS |
| ESP32 firmware | `D:\Greenhouse_DigitalTwin\platformio.ini`, `include/config.h`, `src/*.cpp` | Sensor reading, JSON output, fan relay |
| Pi logger | `D:\Raspberry Pi code\GreenhouseDigitalTwin\` (`main.py`, `logger_worker.py`, `communication/`, `camera/`, `storage/`, `dashboard/`) | Serial reception, 5-minute CSV and photo, dashboard |

## What was verified, and how
- **Code read:** all files in the table above, including firmware and Pi code. Secrets: `.env` was not opened; no password, token or key appears in these documents.
- **Dataset reloaded with the project's own importer:** 3,116 readings, 11 gaps (longest 43.4 h), 6 impossible PAR values, 37 missing soil temperature 2 values, 124 NUL bytes.
- **Database read (read-only):** forecast run of 16 Oct 2026 (56 metric rows, 9,604 predictions), forward forecast from 25 Sep 23:00, sowing date, photo light classes, 16 camera positions.
- **Simulation rerun from the code:** recorded and optimum scenarios, and drought from day 19 (health 0.37 vs 0.52 on day 30).
- **Train/test split recomputed:** 717 / 205 (183 scored) at 1 h; 687 / 182 (160 scored) at 3 h.
- **Test suite run on a copy:** 129 collected, 127 passed, 2 skipped (environment), 0 failed.
