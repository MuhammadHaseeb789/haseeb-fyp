# Document 5: Diagrams, Requirements, Architecture and Testing

**Purpose:** to understand every diagram, requirement and test case and to explain why it exists.
**Sources:** final report `final_doc_solved.docx` (Chapter 4 SRS, Chapter 6 diagrams, Chapter 7 test cases), the old SRS PDF, `docs/requirements_and_architecture.md`, `tests/` and the source code.
**Test execution evidence gathered for this document:** on **25 October 2026** the full test suite was run on a copy of the project in a Linux cloud environment (Qt offscreen): **129 tests collected, 127 passed, 2 skipped, 0 failed**. The two skips were expected in that environment: `test_small_networks_learn_the_daily_cycle` (PyTorch not installed there) and `test_rules_reproduce_the_exported_plant_libraries` (the 3D library files were not copied). On your Windows computer with PyTorch and the libraries present, all 129 should run. *Run `python -m pytest` once on your laptop before the evaluation.*

---

## A. Every project diagram

The report contains these figures (Chapters 1, 5 and 6). Screenshots (Figures 16–21) are covered in Document 4.

### A1. Figure 1: Gantt chart (Section 1.8)
- **Purpose:** the project schedule by week, FYP-I and FYP-II.
- **Symbols:** each bar = one activity; its length = duration in weeks; position = when.
- **Read:** top to bottom = order of activities; left to right = time.
- **Tells us:** planning, design, proposal, SRS and greenhouse setup first; then data logging, development, testing and documentation.
- **Q:** *Did you follow it?* Broadly yes; the development was done in increments (see Figure 2). *Confirm the exact dates you will quote.*

### A2. Figure 2: Development methodology (Section 5.1)
- **Purpose:** the Agile incremental cycle in 12 stages.
- **Symbols:** circles = stages; **filled circles (stages 5–10)** = six software increments; arrows = order and feedback.
- **Read:** problem identification → requirements → design → greenhouse setup → increments (data audit/import, interface and charts, 3D view, scenario engine, forecasting, live monitoring) → integration and testing → release with documentation.
- **Q:** *Why Agile and not waterfall?* Each increment was built, tested on the real dataset and checked before the next; problems found became the next increment. Requirements also changed (crop, platform), which suits an incremental process.

### A3. Figure 3: Hardware setup and flow of sensor data (Section 5.4.1)
- **Purpose:** how a reading travels from sensors → ESP32 → USB → Raspberry Pi → CSV/photo → PC.
- **Symbols:** boxes = devices; arrows = data direction labelled with the link; the **dashed MLX90614 box** = a sensor read by the firmware but empty in the September recording.
- **Q:** *Why is the MLX90614 dashed?* Its two columns (`ambientTemperature`, `objectTemperature`) were empty throughout the recording, and the app ignores them.

### A4. Figure 4: Photograph from the Pi camera (24 Sep 2026, 12:01)
Evidence image, not a diagram. It shows the bed on day 20 with the soil probes.

### A5. Figure 5: Data acquisition, validation and preparation pipeline (Section 5.6)
- **Purpose:** how the daily files become the data used by the rest of the system.
- **Read:** raw files → validation (NUL removal, line-by-line parsing, physical limits, gaps) → three branches: **15-minute series for forecasting**, **daily means for simulation and 3D**, **photo measurement**.
- **Q:** *Why no interpolation?* Filling long outages would create values that were never measured [11].

### A6. Figure 6: System architecture (Section 6.1.2)
- **Purpose:** the layered design of the desktop application.
- **Symbols:** four horizontal **bands = layers**; boxes = packages/components; arrows between bands = "uses the layer below"; external items on the right (plant libraries, Blender, Raspberry Pi).
- **Layers (top to bottom):**
  1. **Presentation:** the six PySide6 pages.
  2. **Application:** `Session` (data loaded once, shared) and `LiveFeed` (polling thread).
  3. **Engine:** `simulation`, `ml`, `analysis` (photos), `viewer`.
  4. **Data:** importer, quality and integrity checks, SQLite store, live client.
- **Q:** *Why layered?* Each layer depends only on the ones below, so the engine and data can be tested and run from the command line without a window.

### A7. Figure 7: Level 1 data flow diagram (Section 6.1.3)
- **Purpose:** what data moves between processes, stores and outside entities.
- **Symbols (Gane–Sarson):** shaded rectangles = external entities (User, Raspberry Pi); **numbered rounded boxes = processes** (1.0 validate, 2.0 measure photos, 3.0 forecast, 4.0 simulate, 5.0 draw 3D, 6.0 live readings); **open rectangles D1–D4 = data stores**; labelled arrows = data flows.
- **Read:** start at the raw files (D1/D2, never written by the app) → process 1.0 → other processes → stores and the User.
- **Q:** *Difference between a DFD and a flowchart?* A DFD shows **what data** moves where; a flowchart/activity diagram shows **the order of steps and decisions**.

### A8. Figure 8: Use case diagram (Section 6.3.1)
- **Purpose:** what the users can do with the system.
- **Symbols:** stick figure = **actor** (User; Raspberry Pi and Blender as external actors); ovals = **use cases**; rectangle = system boundary; lines = association; **«include»** = always happens as part of the base use case (monitoring live readings *includes* signing in); **«extend»** = optional extra (applying a what-if change and building exact 3D frames *extend* running a scenario; animating growth *extends* viewing the bed in 3D).
- **Q:** *Why only one human actor?* All users have the same functions; there are no roles.

### A9. Figure 9: Entity relationship diagram (Section 6.3.2)
- **Purpose:** the logical data model.
- **Symbols:** boxes = entities with PK (primary key) and FK (foreign key); **crow's-foot** ends = cardinality (one, many, zero or one); lines = named relationships.
- **Read examples:** a sensor reading may have one photograph and many data issues; each photograph has at most one analysis record; a camera position groups many analysed photographs; a forecast run has many metrics and predictions; a plant library contains many growth states.

### A10. Figure 10: Activity diagram (Section 6.3.3)
- **Purpose:** steps of running a scenario.
- **Symbols:** filled circle = start; rounded boxes = actions; diamonds = decisions (which base? exact 3D frames available?); bar = fork/join; ringed circle = end.

### A11. Figure 11: Sequence diagram (Section 6.3.4)
- **Purpose:** opening a recorded day in 3D from Growing Conditions.
- **Symbols:** objects across the top with **lifelines** downwards; **activation bars** = busy; solid arrows = calls; **dashed arrows = returns**.
- **Read:** HistoryPage → Session (recorded conditions) → rules (simulate season) → frames/matching (exact or closest state) → TwinPage/WebBridge → 3D page loads GLB via `twin://` → note returned.

### A12. Figure 12: Component diagram (Section 6.3.5)
- **Purpose:** software components and their dependencies (UI with five internal components; live client → Raspberry Pi over HTTPS; viewer support → Three.js page via `twin://`; optional Blender writes new frames).
- **Symbols:** component boxes; provided/required interfaces; dashed dependency arrows.

### A13. Figure 13: State machine diagram (Section 6.3.6)
- **Purpose:** states of the live connection (`LiveFeed`).
- **States:** Off (no sign-in stored), Connecting, Live, Retrying (network failure, waits grow up to 60 s), Rejected (refused sign-in, **not retried automatically**).
- **Symbols:** rounded boxes = states; arrows = transitions labelled with the event.

### A14. Figure 14: Class diagram (Section 6.3.7)
- **Symbols:** class boxes (name, main attributes, methods); **filled diamond = composition** (MainWindow owns pages and LiveFeed; Session owns ImportResult and Store; PlantLibrary contains PlantState); solid arrows = associations; dashed arrows = dependencies.

### A15. Figure 15: Database diagram (Section 6.3.8)
- **Purpose:** the physical SQLite schema of `app_data/twin.sqlite3`: 8 tables (`meta`, `photo_analysis`, `camera_positions`, `forecast_runs`, `forecast_metrics`, `forecast_predictions`, `forward_runs`, `forward_values`).
- **Note:** **no FOREIGN KEY constraint is declared** in the real schema; the dashed line `photo_analysis.position_id → camera_positions` is a logical link maintained by the app.
- **Q:** *ER diagram vs database diagram?* ER = logical concepts and relationships; database diagram = the actual tables and column types.

### A16. Diagrams that are missing but could be useful (recommended, not existing)
| Diagram | Why it would help |
|---|---|
| **Deployment diagram** | Shows which software runs on which device: ESP32 firmware, Pi logger and dashboard, Windows app, Tailscale link |
| **Wiring/circuit diagram** | Table 2 lists pins, but no schematic exists in the files |
| **ML training/evaluation flow** | Figure 5 covers preparation; a dedicated diagram (like Document 2, section H1) would show split → train → score → forward forecast |

Do **not** claim these exist.

---

## B. Requirements

### B1. Concepts
- **Requirement:** a statement of what the system must do or how well it must do it; it must be checkable.
- **Functional requirement (FR):** a behaviour or function. *"The system shall detect logging gaps and report their start, end and length."*
- **Non-functional requirement (NFR):** a quality or constraint: how fast, how safe, how easy, how portable. *"A loaded 3D state shall be drawn in under 100 ms."*
- **Objective vs feature vs requirement:** an *objective* is a goal ("validate the data"); a *feature* is a part of the product that delivers it (Data Integrity page); a *requirement* is the precise, testable statement (FRQ-16 to FRQ-18).
- **Link to testing:** every requirement should be traceable to a component that implements it and a test that checks it.

### B2. Functional requirements (report Section 4.4, FRQ-01 to FRQ-39)

Status key: **Implemented + auto test** = code found and automated tests exist; **Implemented, system test** = code found, evidence is the report's system test on the project computer; **Not verified here** = could not be checked in this preparation.

| ID | Simple explanation | Component | Status |
|---|---|---|---|
| FRQ-01 | Sign in automatically using env variables / `.env` | `live/credentials.py`, `live/client.py` | Implemented + auto test (`test_credentials_come_from_environment_first_then_env_file`) |
| FRQ-02 | Refresh interval 2–600 s | `ui/live_feed.py` | Implemented + auto test |
| FRQ-03 | Show values exactly as sent, with dataset unit | `live/client.py` `parse_snapshot` | Implemented + auto test (`test_readings_are_kept_exactly_as_received`) |
| FRQ-04 | Flag missing, non-numeric, impossible, out-of-watch-range | `live/client.py`, `dashboard_page.py` | Implemented + auto test (`test_configured_thresholds_flag_readings`) |
| FRQ-05 | Show connection state; retry with growing waits up to 1 min | `ui/live_feed.py` | Implemented + auto test (`test_offline_pi_backs_off_instead_of_hammering_it`) |
| FRQ-06 | Record sowing date, show day after sowing | `dashboard_page.py`, `store.py` (meta) | Implemented + auto test |
| FRQ-07 | Read every `sensor_data.csv` without modifying | `data/importer.py` | Implemented + auto test (`test_source_files_are_not_modified`) |
| FRQ-08 | Skip unparseable lines and NUL bytes, report them | `importer.py` | Implemented + auto test |
| FRQ-09 | Flag out-of-range and missing values, keep originals | `quality.py` | Implemented + auto test |
| FRQ-10 | Detect gaps with start, end, length | `quality.find_gaps` | Implemented + auto test |
| FRQ-11 | Charts on shared time axis with visible gaps | `history_page.py`, `session.with_breaks` | Implemented + auto test (`test_lines_are_broken_across_logging_gaps`) |
| FRQ-12 | Show linked photo or say why none | `history_page.py`, `photos.py` | Implemented + auto test |
| FRQ-13 | Summary min/avg/max/availability | `history_page.py` | Implemented + auto test |
| FRQ-14 | Step through readings, daylight only | `history_page.py` | Implemented + auto test |
| FRQ-15 | Open simulated bed for the day in 3D | `history_page.py`, `frames.py` | Implemented + auto test |
| FRQ-16 | Integrity checks with four statuses and rule | `data/integrity.py`, `quality_page.py` | Implemented, system test (TC-03) |
| FRQ-17 | List every issue, gap and file | `quality_page.py` | Implemented, system test |
| FRQ-18 | Per-sensor usable/missing/impossible | `integrity.sensor_table` | Implemented, system test |
| FRQ-19 | Photo brightness, green share, light class | `photos.py` | Implemented + auto test |
| FRQ-20 | Camera positions from image signatures | `analysis/camera.py` | Implemented + auto test |
| FRQ-21 | Store measurements and labels; keep labels; reuse | `store.py`, `photo_pipeline.py` | Implemented + auto test |
| FRQ-22 | Time split, no training target in test period | `ml/dataset.py` | Implemented + auto test |
| FRQ-23 | 2 baselines, 3 ML, 2 deep models on same moments | `ml/evaluate.py` | Implemented + auto test |
| FRQ-24 | Report MAE and improvement over both baselines | `evaluate.py`, `forecast_page.py` | Implemented + auto test |
| FRQ-25 | Forecast from latest 6-hour unbroken moment, with test error | `ml/forward.py` | Implemented + auto test |
| FRQ-26 | Work without PyTorch | `models.deep_learning_available` | Implemented + auto test |
| FRQ-27 | Simulate every day; growth, health, stress | `simulation/rules.py` | Implemented + auto test |
| FRQ-28 | Follow recording, label Observed/Assumed/Predicted | `simulation/recorded.py` | Implemented + auto test (`test_recorded.py`) |
| FRQ-29 | What-if from a day, optional return | `simulation/scenario.py` | Implemented + auto test |
| FRQ-30 | List every rule parameter with source | `scenario_page.assumptions_table` | Implemented + auto test |
| FRQ-31 | Exact 3D frames via background Blender | `simulation/blender_build.py` | Implemented + auto test of job/command; actual Blender run is system test (TC-12) |
| FRQ-32 | 3D bed in the window without Blender | `viewer/`, `twin_page.py` | Implemented + auto test (stand-in browser) |
| FRQ-33 | Rotate, zoom, pan, reset, front/side/top | `viewer.js`, `twin_page.py` | Implemented, system test |
| FRQ-34 | Step and animate growth states | `twin_page.py` | Implemented + auto test |
| FRQ-35 | Say whether a view is exact or closest | `frames.py`, `matching.py` | Implemented + auto test |
| FRQ-36 | Explain if 3D cannot start; rendering check | `viewer/check.py`, `rendering.py` | Implemented + auto test (`test_rendering.py`) |
| FRQ-37 | Light/dark theme everywhere, remembered | `ui/theme.py` | Implemented + auto test |
| FRQ-38 | Windows folder with `BuckwheatTwin.exe` | `scripts/build_app.py` | Implemented, system test (TC-14) |
| FRQ-39 | Self-check without a window | `packaging/buckwheat_twin_app.py` | Implemented, system test (TC-14) |

### B3. Non-functional requirements (report Section 4.5, NFRQ-01 to NFRQ-19)

| ID | Quality | Simple meaning | How it can be verified | Status |
|---|---|---|---|---|
| NFRQ-01 | Performance | 3D state drawn in < 100 ms | Draw times reported by the 3D page | Report: 38–73 ms on project computer (TC-08). **Not verified here** |
| NFRQ-02 | Performance | Window responsive during long tasks | Background `QThread`/`QProcess` in code; use the app | Design verified in code; behaviour from system test |
| NFRQ-03 | Performance | Scenario charts update immediately | Change a value | Report: simulation takes tens of ms; system test |
| NFRQ-04 | Reliability | Damaged line, missing photo or offline Pi never stops the app | Importer and live tests | Implemented + auto test |
| NFRQ-05 | Reliability | Missing Blender/PyTorch/GPU explained, rest works | Tests for missing Blender and no-PyTorch path | Implemented + auto test |
| NFRQ-06 | Security | Credentials never in code/config/DB/logs/screen | Code review, `test_password_is_not_shown_and_is_forgotten_on_close` | Implemented + auto test |
| NFRQ-07 | Security | HTTPS, only sign-in and `/api/sensors`, no open ports | Code review (`client.py`, `twin://` scheme) | App side verified; **Pi-side HTTPS not verified** |
| NFRQ-08 | Security | Refused sign-in not retried automatically | `test_refused_sign_in_is_not_retried` | Implemented + auto test |
| NFRQ-09 | Data integrity | Never write to the dataset or original Blender file | `test_source_files_are_not_modified` | Implemented + auto test (dataset); Blender file per TC-12 |
| NFRQ-10 | Data integrity | Every value labelled Live/Observed/Manual/Predicted/Simulated | Page badges | Implemented (page labels); full coverage of every value not checked |
| NFRQ-11 | Data integrity | Live readings not stored | Code review | Implemented (no write path from live feed) |
| NFRQ-12 | Usability | Plain-language descriptions, consistent colours, gap markers | Inspection | Implemented (page headers, grey bands) |
| NFRQ-13 | Usability | Designed for 1920 × 1080, usable smaller | Run on a smaller screen | **Not verified** |
| NFRQ-14 | Maintainability | Separate packages | Folder structure | Verified (config, data, live, analysis, simulation, ml, viewer, ui) |
| NFRQ-15 | Maintainability | Tests run without the real dataset | Test suite | Verified: tests use synthetic data; `test_september_dataset` uses the real files but skips if absent |
| NFRQ-16 | Portability | Windows 10/11 without dedicated GPU | Run on another PC | Report: packaged build ran on project computer; software rendering confirmed. Other PCs not verified |
| NFRQ-17 | Portability | Dataset folders in `config.toml` | `test_config.py` | Implemented + auto test |
| NFRQ-18 | Safety | Scenarios never connect to equipment | Code review | Verified: no hardware write path in the app |
| NFRQ-19 | Safety | Custom builds only remove app-created folders | `test_only_earlier_custom_builds_are_removed` | Implemented + auto test |

---

## C. Testing concepts and the project's test cases

### C1. Concepts in simple words
| Term | Meaning | Example from our project |
|---|---|---|
| Software testing | Checking that the software does what it should | Running pytest; running the app on the real data |
| Test case | One defined check: preconditions, inputs/steps, expected result | TC-01 Validate Dataset Import |
| Expected vs actual result | What should happen vs what did happen | Expected 3,116 readings; actual 3,116 |
| Pass / Fail | Actual equals expected / does not | |
| Blocked | Cannot be run because something it needs is missing | Live test with the Pi switched off |
| Not executed | Planned but not run yet | |
| Unit test | Tests one small piece in isolation | `test_gap_is_found_with_its_length` |
| Integration test | Tests pieces working together | Live page + client + stand-in dashboard |
| System test | Tests the whole application as a user would | TC-06 live readings on the real Pi |
| Functional testing | Checks functions (FRQs) | TC-01 to TC-13 |
| Non-functional testing | Checks qualities (speed, security) | TC-08 draw time, NFRQ-06 password never shown |
| Hardware testing | Checks devices and wiring | Pi `test_serial.py` prints parsed readings; not a formal test case |
| Model evaluation | Measures prediction error on unseen data | MAE on 23–25 Sep |
| Regression testing | Re-running all tests after every change | Whole suite run after each change (report 7.3) |
| Verification | "Did we build the product right?" (meets the spec) | Tests against FRQ/NFRQ |
| Validation | "Did we build the right product?" (meets user needs) | Demonstration to supervisor; real users not yet |

**Important:** a low MAE is **model evaluation**, not proof that software requirements pass. Software tests and model metrics answer different questions.

### C2. Automated test files (16 files, 129 tests)
`test_importer` (14), `test_live` (21), `test_scenario_page` (17), `test_rules` (13), `test_forecasting` (11), `test_ui` (8), `test_recorded` (5), `test_library` (5), `test_photos` (5), `test_september_dataset` (5), `test_camera` (4), `test_photo_pipeline` (4), `test_rendering` (4 functions, 7 cases with parameters), `test_store` (4), `test_twin_page` (4), `test_config` (2). Interface tests run Qt offscreen and replace the browser and the Pi with stand-ins.

### C3. The 14 documented test cases (report Section 7.4)
The **Status** column is what the report records. The **Evidence checked in this preparation** column says what could be confirmed independently.

| TC | Title | Requirements | Report status | Evidence checked in this preparation |
|---|---|---|---|---|
| TC-01 | Validate Dataset Import | FRQ-07–10, NFRQ-09 | Pass | **Confirmed:** 3,116 readings, 11 gaps (43.4 h), 6 impossible PAR, 37 missing soil temp 2, 124 NUL bytes; importer tests passed |
| TC-02 | Display Growing Conditions | FRQ-09, 11, 13 | Pass | `test_ui` passed; visual check not repeated |
| TC-03 | Generate Data Integrity Report | FRQ-16–18 | Pass | 44 issues and 11 gaps confirmed; status counts not re-run (needs photos) |
| TC-04 | Measure Photos and Label Camera Positions | FRQ-12, 14, 19–21 | Pass | **Confirmed in the database:** 1,290 daylight, 639 dark, 493 lamp-lit, 16 positions; photo tests passed |
| TC-05 | Validate Live Client Behaviour | FRQ-01–05, NFRQ-06, 08 | Pass | **Confirmed:** all 21 `test_live` tests passed |
| TC-06 | Monitor Live Readings from the Greenhouse | FRQ-01–03, 06, NFRQ-07 | Pass | Screenshot evidence only (21 Oct 2026, 21:31:48); **not re-run** |
| TC-07 | Open a Recorded Day in 3D | FRQ-06, 15, 35 | Pass | Automated test passed; real 3D view not re-run |
| TC-08 | Display the Embedded 3D Twin | FRQ-32–34, NFRQ-01 | Pass | Tests passed; **38–73 ms not re-measured** |
| TC-09 | Validate Plant Rules and Assumptions | FRQ-27, 30 | Pass | Rules tests passed; library comparison **skipped here** (no GLB files copied) |
| TC-10 | Apply a Scenario Simulation | FRQ-27, 29, NFRQ-03 | Pass | **Confirmed by running the rules:** drought from day 19 → health 0.37 on day 30 vs 0.52 without it |
| TC-11 | Follow the Recorded Greenhouse | FRQ-28 | Pass | **Confirmed:** days 9–21 Observed, day 17 repeats day 16, day 16 air 36.4 °C, day 30 Predicted |
| TC-12 | Build Exact 3D Frames | FRQ-31, NFRQ-19 | Pass | Job/command tests passed; Blender run (8–10 s) **not re-run** |
| TC-13 | Train and Evaluate Forecasting Models | FRQ-22–26 | Pass | **Confirmed:** 183/160 test moments; stored metrics reproduced when models were saved (43/48 exact) |
| TC-14 | Theme, Packaging and Rendering Check | FRQ-36–39 | Pass | Theme/config/rendering tests passed; packaging and self-check **not re-run** |

> Do not say "all 14 test cases passed today". Say: "The report records all 14 as passed with evidence; we re-checked the data and simulation figures and the automated tests."

### C4. How to demonstrate a test case live
- **TC-01:** `python -m buckwheat_twin summary` → shows readings, coverage, gaps, issues by type.
- **TC-05:** `python -m pytest tests\test_live.py -v` → 21 tests.
- **TC-10:** Scenario Lab → Recorded greenhouse → Drought from day 19 → slider to 30.
- **TC-13:** Forecasts → How accurate are the models (no need to retrain).
- **Full regression:** `python -m pytest` (about 30 seconds in the preparation run).

---

## D. Architecture and data flow

### D1. Terms
| Term | Meaning | Our example |
|---|---|---|
| Component | A replaceable part with a clear job | Live client, importer, 3D viewer |
| Module | One code file | `ml/models.py` |
| Package | A folder of modules | `buckwheat_twin.simulation` |
| Service | A program that answers requests | The Pi dashboard |
| API | The agreed request/answer format | `GET /api/sensors` → JSON |
| Data flow | Data moving between parts | CSV → importer → Session → pages |
| Layered architecture | Upper layers use only lower layers | UI → application → engine → data |

### D2. How the whole system connects
```
[Sensors] → [ESP32 firmware, C++] --USB serial JSON 1 s--> [Pi logger, Python]
                                                             ├─ CSV + JPEG every 300 s ──(copied)──► dataset/ (read-only)
                                                             └─ dashboard ──HTTPS/Tailscale──► live/client.py
 Desktop app (one Python process):
   Presentation: 6 pages (PySide6)
   Application : Session (loads dataset + DB once), LiveFeed (thread)
   Engine      : ml (forecasts), simulation (rules), analysis (photos), viewer (twin:// + Three.js)
   Data        : importer, quality/integrity, store (SQLite), live client
 Outside the main thread: live polling thread, Chromium render process for 3D, optional Blender process
```
- No cloud service, no message broker.
- It is **not** a client–server application (considered in the old SRS, not adopted).

### D3. What happens if a component fails
| Failure | Effect | Handling |
|---|---|---|
| Pi offline / Tailscale off | No live data | Last values greyed, retries up to every 60 s; other pages unaffected |
| Wrong password | No live data | "Sign-in refused", no automatic retry |
| Damaged CSV line / NUL bytes | That line lost | Skipped and reported; rest of file used |
| Photo missing | No photo | Status MISSING shown |
| PyTorch missing | No LSTM/GRU | Five models trained, note shown |
| Blender missing | No exact 3D builds | Button greyed with explanation; closest views still work |
| GPU/3D cannot start | No 3D | Message; `check3d --apply` selects software rendering |
| ESP32 unplugged | Pi gets no readings | Pi serial worker retries every 2 s |
| Camera fails | No photo for that reading | Row saved with status `CAMERA_ERROR` |

---

## E. Traceability and gaps

### E1. Compact traceability table
| Requirement group | Component | Test case | Evidence / status |
|---|---|---|---|
| Live monitoring FRQ-01–06 | `live/`, `live_feed.py`, `dashboard_page.py` | TC-05, TC-06 | 21 auto tests passed; live screenshot 21 Oct |
| Import and validation FRQ-07–10 | `data/importer.py`, `quality.py` | TC-01 | Figures reconfirmed |
| Growing conditions FRQ-11–15 | `history_page.py` | TC-02, TC-04, TC-07 | Auto tests passed |
| Data integrity FRQ-16–18 | `integrity.py`, `quality_page.py` | TC-03 | System test (report) |
| Photos FRQ-19–21 | `photos.py`, `camera.py`, `store.py` | TC-04 | DB figures confirmed |
| Forecasting FRQ-22–26 | `ml/` | TC-13 | Test moments and metrics confirmed |
| Scenarios FRQ-27–31 | `simulation/` | TC-09–TC-12 | Rule results reconfirmed |
| 3D twin FRQ-32–36 | `viewer/`, `twin_page.py` | TC-07, TC-08, TC-14 | Auto tests; timings from report |
| Settings/packaging FRQ-37–39 | `theme.py`, `build_app.py`, packaging | TC-14 | Partly auto; packaging from report |
| NFRQ-01–19 | various | TC-05, 08, 10, 12, 14 | See table B3 |

### E2. Inconsistencies to know about
| Where | Inconsistency |
|---|---|
| Old SRS vs implementation | Old SRS: fonio, web dashboard, Firebase/MongoDB, MQTT, Unity, pH/EC sensors, crop growth prediction, "REQ-4" used twice. Final report Chapter 4 replaces it |
| Old SRS vs report | Old SRS uses REQ-x numbering; the final report uses FRQ-01–39 and NFRQ-01–19 |
| Old SRS section 5.5 | Says models will be approved by government agencies; project notes say this must be corrected |
| Page name | Code: "Forecasts"; README/user guide/packaged build: "Climate Outlook" |
| Pi code | Inspected Pi folder has no `/login` or `/api/sensors` endpoints used by the app |
| Project notes R6 | "Alerts when recorded readings cross limits": only live watch ranges exist (none set by default) |
| Project notes R8 | "Manual observations (stage, height, notes)": not implemented |
| Project notes R9 | Green-pixel index per camera position marked "basic" |
| Report Section 5.9 | Says libraries exported for optimal, drought, heat-stress and combined-stress; the folder also has `recorded_greenhouse` and one custom build (not a problem, just more) |
| Firmware | Fan relay exists (automatic control in firmware) but its state is not logged; the app is "no control" |

### E3. Claims not to make until verified
- "All 14 test cases pass today" (re-run them first).
- "The 3D twin updates in real time from the sensors" (it does not).
- "The plant model is scientifically validated" (parameters are assumptions).
- "HTTPS is configured on the Pi with a certificate" (not in inspected Pi code).
- "Draw time is 38–73 ms on any computer" (only measured on the project computer).
- "The app works on any Windows PC" (only tested on the project computer).

---

## F. Viva question bank: diagrams, requirements, testing

### 1. Basic questions
**Q1. What is a functional requirement? Give one.** What the system does. FRQ-10: detect logging gaps and report start, end and length.

**Q2. What is a non-functional requirement? Give one.** A quality. NFRQ-06: credentials never stored in code, config, database or logs.

**Q3. What is a use case diagram?** It shows actors and what they can do with the system. Ours has one human actor, the User, plus the Raspberry Pi and Blender.

**Q4. What is the difference between «include» and «extend»?** Include = always part of the base use case (live monitoring includes signing in). Extend = optional extra (a what-if change extends running a scenario).

**Q5. How many tests do you have?** 129 automated tests in 16 files, plus 14 documented system test cases (TC-01 to TC-14).

### 2. Understanding-based questions
**Q6. Why is FRQ-22 a functional requirement and not non-functional?** It describes a specific behaviour of the forecasting function (how examples are split), not a general quality like speed.

**Q7. What is the difference between a DFD and a sequence diagram?** A DFD shows what data flows between processes and stores. A sequence diagram shows the order of messages between objects over time for one interaction.

**Q8. What is the difference between integration and system testing?** Integration tests check modules working together (live page + client + stand-in dashboard). System tests check the whole app as a user would (TC-06 with the real Pi).

**Q9. What is the difference between verification and validation?** Verification: built right (meets the spec; our tests). Validation: right product (meets users' needs; demonstrated to the supervisor, not yet to real growers).

**Q10. What is regression testing in your project?** Running the whole pytest suite after every change to catch anything that broke.

### 3. Why-did-you-choose-this questions
**Q11. Why a layered architecture?** It separates the UI from the logic, so the engine and data can be tested without a window and used from the command line.

**Q12. Why use stand-ins (fakes) for the Pi and browser in tests?** Tests must run anywhere without the real greenhouse or a graphics card, and must be repeatable.

**Q13. Why no foreign keys in your database?** The schema is small and maintained by the app; the only link (photo → camera position) is kept by the code. Adding a FOREIGN KEY would be a reasonable improvement.

### 4. Implementation-specific questions
**Q14. How do you know FRQ-07 (no file modification) works?** `test_source_files_are_not_modified` checks the files are unchanged after import, and the importer opens files read-only.

**Q15. How can you demonstrate the live client test case?** `python -m pytest tests\test_live.py -v`: 21 tests covering sign-in, expiry, wrong password, offline back-off and marking odd values.

**Q16. Which requirement is not verified?** NFRQ-13 (usable on smaller screens) has no recorded test. NFRQ-01 timing is only measured on the project computer. Pi-side HTTPS is outside our inspected code.

**Q17. What does the state machine diagram show?** The live connection: Off, Connecting, Live, Retrying (network problems, waits growing to 60 s) and Rejected (refused sign-in, not retried).

### 5. Challenging follow-up questions
**Q18. Your test case says Pass. Show me the actual result.** Point to the Actual Result field (for example TC-01: all figures reproduced) and, where possible, re-run it live (`python -m buckwheat_twin summary`).

**Q19. Your model has a low error. Does that prove the system works?** No. MAE evaluates the model. Software requirements are proven by tests such as TC-01 to TC-14 and the automated suite.

**Q20. Your old SRS requires an alarm for abnormal situations. Is it implemented?** Partly: Live Monitoring flags readings outside optional watch ranges, but none are configured by default and there is no alarm history for recorded data.

**Q21. What would happen if the ESP32 failed during logging?** The Pi serial worker tries to reconnect every 2 seconds. Meanwhile, the logger worker still wakes every 300 s and saves whatever reading `sharedData.get()` holds, which is the last reading received before the failure, with a new timestamp. So a failed ESP32 can produce repeated old values in the CSV. This is a real weakness in `logger_worker.py`. A fix would be to store the time each reading arrived and skip or flag stale readings.

**Q22. Is there a deployment diagram?** No. It would be a useful addition showing the ESP32, Pi, PC and the Tailscale link.

**Q23. Your ER diagram shows foreign keys but the database has none. Isn't that a contradiction?** The ER diagram is the logical model; the database diagram shows the physical tables, and the report states that no FOREIGN KEY constraint is declared and the link is kept by the application.

---
*Cross-references:* technologies → Document 1; model evaluation → Document 2; page behaviour → Document 4; open items → *Things to Confirm Before Evaluation*.
