# Document 5: Diagrams, Requirements, Architecture aur Testing

**Maqsad:** har diagram, requirement aur test case ko samajhna aur yeh batana ke woh kyun mojood hai.
**Sources:** final report `final_doc_solved.docx` (Chapter 4 SRS, Chapter 6 diagrams, Chapter 7 test cases), purani SRS PDF, `docs/requirements_and_architecture.md`, `tests/` aur source code.
**Is document ke liye test chalane ka saboot:** **25 October 2026** ko project ki ek copy par Linux cloud environment mein (Qt offscreen) poora test suite chalaya gaya: **129 tests collect hue, 127 pass, 2 skipped, 0 fail**. Dono skip us environment mein expected thay: `test_small_networks_learn_the_daily_cycle` (wahan PyTorch install nahi tha) aur `test_rules_reproduce_the_exported_plant_libraries` (3D library files copy nahi ki gayi thin). Aap ke Windows computer par, jahan PyTorch aur libraries mojood hain, saare 129 chalne chahiye. *Evaluation se pehle apne laptop par ek dafa `python -m pytest` chala lein.*

---

## A. Project ke saare diagrams

Report mein yeh figures hain (Chapters 1, 5 aur 6). Screenshots (Figures 16–21) Document 4 mein hain.

### A1. Figure 1: Gantt chart (Section 1.8)
- **Maqsad:** hafte ke hisaab se project ka schedule, FYP-I aur FYP-II.
- **Symbols:** har bar = ek activity; uski lambai = kitne hafte; position = kab.
- **Kaise parhein:** upar se neeche = activities ki tarteeb; baayein se daayein = waqt.
- **Kya batata hai:** pehle planning, design, proposal, SRS aur greenhouse setup; phir data logging, development, testing aur documentation.
- **Sawal:** *Kya aap ne is par amal kiya?* Mote taur par haan; development increments mein hui (Figure 2 dekhein). *Jo exact dates bolni hain woh confirm kar lein.*

### A2. Figure 2: Development methodology (Section 5.1)
- **Maqsad:** 12 stages wala Agile incremental cycle.
- **Symbols:** circles = stages; **bhare hue circles (stages 5–10)** = software ke chhe increments; arrows = tarteeb aur feedback.
- **Kaise parhein:** problem identification → requirements → design → greenhouse setup → increments (data audit/import, interface aur charts, 3D view, scenario engine, forecasting, live monitoring) → integration aur testing → documentation ke saath release.
- **Sawal:** *Waterfall ke bajaye Agile kyun?* Har increment bana, asal dataset par test hua aur check hua, phir agla shuru hua; jo masla mila woh agla increment ban gaya. Requirements bhi badlin (fasal, platform), jo incremental process ke liye munasib hai.

### A3. Figure 3: Hardware setup aur sensor data ka bahao (Section 5.4.1)
- **Maqsad:** reading kaise sensors → ESP32 → USB → Raspberry Pi → CSV/photo → PC tak jati hai.
- **Symbols:** boxes = devices; arrows = data ki simt, link ke naam ke saath; **dashed MLX90614 box** = woh sensor jo firmware parhta hai lekin September recording mein khaali raha.
- **Sawal:** *MLX90614 dashed kyun?* Iske dono columns (`ambientTemperature`, `objectTemperature`) poori recording mein khaali thay, aur app inhein ignore karti hai.

### A4. Figure 4: Pi camera ki photo (24 Sep 2026, 12:01)
Yeh saboot ki tasveer hai, diagram nahi. Day 20 par soil probes ke saath bed dikhata hai.

### A5. Figure 5: Data acquisition, validation aur preparation pipeline (Section 5.6)
- **Maqsad:** daily files kaise baqi system ke data mein badalti hain.
- **Kaise parhein:** raw files → validation (NUL hatana, line by line parsing, physical limits, gaps) → teen shaakhen: **forecasting ke liye 15-minute series**, **simulation aur 3D ke liye daily means**, **photo measurement**.
- **Sawal:** *Interpolation kyun nahi?* Lambi bandishon ko bharne se aisi values ban jatin jo kabhi naapi nahi gayin [11].

### A6. Figure 6: System architecture (Section 6.1.2)
- **Maqsad:** desktop application ka layered design.
- **Symbols:** chaar horizontal **bands = layers**; boxes = packages/components; bands ke darmiyan arrows = "neeche wali layer use karta hai"; daayein taraf bahar ki cheezein (plant libraries, Blender, Raspberry Pi).
- **Layers (upar se neeche):**
  1. **Presentation:** chhe PySide6 pages.
  2. **Application:** `Session` (data ek dafa load, sab mein share) aur `LiveFeed` (polling thread).
  3. **Engine:** `simulation`, `ml`, `analysis` (photos), `viewer`.
  4. **Data:** importer, quality aur integrity checks, SQLite store, live client.
- **Sawal:** *Layered kyun?* Har layer sirf neeche walon par depend karti hai, is liye engine aur data ko window ke baghair test aur command line se chalaya ja sakta hai.

### A7. Figure 7: Level 1 data flow diagram (Section 6.1.3)
- **Maqsad:** processes, stores aur bahar ki entities ke darmiyan kaunsa data chalta hai.
- **Symbols (Gane–Sarson):** shaded rectangles = external entities (User, Raspberry Pi); **numbered rounded boxes = processes** (1.0 validate, 2.0 photos naapna, 3.0 forecast, 4.0 simulate, 5.0 3D draw, 6.0 live readings); **khule rectangles D1–D4 = data stores**; label wale arrows = data flows.
- **Kaise parhein:** raw files (D1/D2, jinhein app kabhi nahi likhti) se shuru → process 1.0 → baqi processes → stores aur User.
- **Sawal:** *DFD aur flowchart mein farq?* DFD batata hai **kaunsa data** kahan jata hai; flowchart/activity diagram **steps aur faislon ki tarteeb** batata hai.

### A8. Figure 8: Use case diagram (Section 6.3.1)
- **Maqsad:** users system ke saath kya kya kar sakte hain.
- **Symbols:** stick figure = **actor** (User; Raspberry Pi aur Blender external actors); ovals = **use cases**; rectangle = system boundary; lines = association; **«include»** = base use case ke saath hamesha hota hai (live readings monitor karne mein sign in *include* hai); **«extend»** = optional izafa (what-if change lagana aur exact 3D frames banana scenario chalane ko *extend* karte hain; growth animate karna 3D mein bed dekhne ko *extend* karta hai).
- **Sawal:** *Sirf ek insaani actor kyun?* Saare users ke functions ek jaise hain; roles nahi hain.

### A9. Figure 9: Entity relationship diagram (Section 6.3.2)
- **Maqsad:** logical data model.
- **Symbols:** boxes = entities, PK (primary key) aur FK (foreign key) ke saath; **crow's-foot** sire = cardinality (ek, kai, zero ya ek); lines = naam wale relationships.
- **Misaalen:** ek sensor reading ki ek photo aur kai data issues ho sakte hain; har photo ka zyada se zyada ek analysis record; ek camera position kai analysed photos ko group karti hai; ek forecast run ke kai metrics aur predictions; ek plant library mein kai growth states.

### A10. Figure 10: Activity diagram (Section 6.3.3)
- **Maqsad:** scenario chalane ke steps.
- **Symbols:** bhara circle = start; rounded boxes = actions; diamonds = faisle (kaunsa base? exact 3D frames hain?); bar = fork/join; ring wala circle = end.

### A11. Figure 11: Sequence diagram (Section 6.3.4)
- **Maqsad:** Growing Conditions se ek recorded din ko 3D mein kholna.
- **Symbols:** upar objects aur neeche jati **lifelines**; **activation bars** = masroof; solid arrows = calls; **dashed arrows = returns**.
- **Kaise parhein:** HistoryPage → Session (recorded conditions) → rules (season simulate) → frames/matching (exact ya qareeb wali state) → TwinPage/WebBridge → 3D page `twin://` se GLB load karta hai → note wapas.

### A12. Figure 12: Component diagram (Section 6.3.5)
- **Maqsad:** software components aur unki dependencies (UI paanch andar ke components ke saath; live client → HTTPS par Raspberry Pi; viewer support → `twin://` se Three.js page; optional Blender naye frames likhta hai).
- **Symbols:** component boxes; provided/required interfaces; dashed dependency arrows.

### A13. Figure 13: State machine diagram (Section 6.3.6)
- **Maqsad:** live connection (`LiveFeed`) ki halatein.
- **States:** Off (sign-in save nahi), Connecting, Live, Retrying (network ka masla, intezar 60 s tak barhta hai), Rejected (sign-in mana, **khud se dobara try nahi**).
- **Symbols:** rounded boxes = states; arrows = event ke label ke saath transitions.

### A14. Figure 14: Class diagram (Section 6.3.7)
- **Symbols:** class boxes (naam, main attributes, methods); **bhara diamond = composition** (MainWindow pages aur LiveFeed ka maalik; Session ImportResult aur Store ka maalik; PlantLibrary mein PlantState); solid arrows = associations; dashed arrows = dependencies.

### A15. Figure 15: Database diagram (Section 6.3.8)
- **Maqsad:** `app_data/twin.sqlite3` ka physical SQLite schema: 8 tables (`meta`, `photo_analysis`, `camera_positions`, `forecast_runs`, `forecast_metrics`, `forecast_predictions`, `forward_runs`, `forward_values`).
- **Note:** asal schema mein **koi FOREIGN KEY constraint declare nahi**; dashed line `photo_analysis.position_id → camera_positions` ek logical link hai jo app khud sambhalti hai.
- **Sawal:** *ER diagram aur database diagram mein farq?* ER = logical concepts aur relationships; database diagram = asal tables aur column types.

### A16. Woh diagrams jo nahi hain lekin faidamand hote (recommended, mojood nahi)
| Diagram | Kyun madadgar |
|---|---|
| **Deployment diagram** | Kaunsa software kis device par chalta hai: ESP32 firmware, Pi logger aur dashboard, Windows app, Tailscale link |
| **Wiring/circuit diagram** | Table 2 mein pins hain, lekin files mein koi schematic nahi |
| **ML training/evaluation flow** | Figure 5 preparation dikhata hai; alag diagram (Document 2, section H1 jaisa) split → train → score → forward forecast dikhata |

Yeh **claim mat karein** ke yeh mojood hain.

---

## B. Requirements

### B1. Concepts
- **Requirement:** ek bayan ke system ko kya karna hai ya kitna acha karna hai; isay check karna mumkin hona chahiye.
- **Functional requirement (FR):** koi rawaiya ya function. *"System logging gaps dhoondhe aur unka shuru, khatam aur lambai report kare."*
- **Non-functional requirement (NFR):** koi khoobi ya pabandi: kitna tez, kitna mehfooz, kitna asaan, kitna portable. *"Load hui 3D state 100 ms se kam mein draw ho."*
- **Objective vs feature vs requirement:** *objective* ek maqsad hai ("data validate karna"); *feature* product ka woh hissa jo yeh deta hai (Data Integrity page); *requirement* bilkul wazeh aur testable bayan (FRQ-16 se FRQ-18).
- **Testing se rishta:** har requirement ko us component tak trace karna chahiye jo usay implement kare, aur us test tak jo usay check kare.

### B2. Functional requirements (report Section 4.4, FRQ-01 se FRQ-39)

Status ka matlab: **Implemented + auto test** = code mila aur automated tests mojood hain; **Implemented, system test** = code mila, saboot report ka project computer par system test hai; **Not verified here** = is preparation mein check nahi ho saka.

| ID | Asaan wazahat | Component | Status |
|---|---|---|---|
| FRQ-01 | Env variables / `.env` se khud sign in | `live/credentials.py`, `live/client.py` | Implemented + auto test (`test_credentials_come_from_environment_first_then_env_file`) |
| FRQ-02 | Refresh interval 2–600 s | `ui/live_feed.py` | Implemented + auto test |
| FRQ-03 | Values bilkul waise dikhana jaise aayin, dataset ki unit ke saath | `live/client.py` `parse_snapshot` | Implemented + auto test (`test_readings_are_kept_exactly_as_received`) |
| FRQ-04 | Missing, non-numeric, impossible, watch range se bahar ko flag | `live/client.py`, `dashboard_page.py` | Implemented + auto test (`test_configured_thresholds_flag_readings`) |
| FRQ-05 | Connection ki halat dikhana; 1 min tak barhte intezar ke saath retry | `ui/live_feed.py` | Implemented + auto test (`test_offline_pi_backs_off_instead_of_hammering_it`) |
| FRQ-06 | Sowing date save karna, sowing ke baad ka din dikhana | `dashboard_page.py`, `store.py` (meta) | Implemented + auto test |
| FRQ-07 | Har `sensor_data.csv` badle baghair parhna | `data/importer.py` | Implemented + auto test (`test_source_files_are_not_modified`) |
| FRQ-08 | Na parhi jane wali lines aur NUL bytes chhor kar report karna | `importer.py` | Implemented + auto test |
| FRQ-09 | Range se bahar aur missing values flag, asal values mehfooz | `quality.py` | Implemented + auto test |
| FRQ-10 | Gaps dhoondhna, shuru, khatam, lambai ke saath | `quality.find_gaps` | Implemented + auto test |
| FRQ-11 | Shared time axis par charts, gaps nazar aayein | `history_page.py`, `session.with_breaks` | Implemented + auto test (`test_lines_are_broken_across_logging_gaps`) |
| FRQ-12 | Juri photo dikhana ya batana kyun nahi | `history_page.py`, `photos.py` | Implemented + auto test |
| FRQ-13 | Summary min/avg/max/availability | `history_page.py` | Implemented + auto test |
| FRQ-14 | Readings mein aage peeche, sirf daylight | `history_page.py` | Implemented + auto test |
| FRQ-15 | Us din ka simulated bed 3D mein kholna | `history_page.py`, `frames.py` | Implemented + auto test |
| FRQ-16 | Chaar statuses aur rule ke saath integrity checks | `data/integrity.py`, `quality_page.py` | Implemented, system test (TC-03) |
| FRQ-17 | Har issue, gap aur file ki list | `quality_page.py` | Implemented, system test |
| FRQ-18 | Har sensor ki usable/missing/impossible | `integrity.sensor_table` | Implemented, system test |
| FRQ-19 | Photo brightness, green share, light class | `photos.py` | Implemented + auto test |
| FRQ-20 | Image signatures se camera positions | `analysis/camera.py` | Implemented + auto test |
| FRQ-21 | Measurements aur labels save; labels qaim; dobara use | `store.py`, `photo_pipeline.py` | Implemented + auto test |
| FRQ-22 | Time split, koi training target test period mein nahi | `ml/dataset.py` | Implemented + auto test |
| FRQ-23 | 2 baselines, 3 ML, 2 deep models unhi moments par | `ml/evaluate.py` | Implemented + auto test |
| FRQ-24 | MAE aur dono baselines se behtari report | `evaluate.py`, `forecast_page.py` | Implemented + auto test |
| FRQ-25 | Aakhri 6 ghante lagatar wale lamhe se forecast, test error ke saath | `ml/forward.py` | Implemented + auto test |
| FRQ-26 | PyTorch ke baghair kaam | `models.deep_learning_available` | Implemented + auto test |
| FRQ-27 | Har din simulate; growth, health, stress | `simulation/rules.py` | Implemented + auto test |
| FRQ-28 | Recording follow, Observed/Assumed/Predicted label | `simulation/recorded.py` | Implemented + auto test (`test_recorded.py`) |
| FRQ-29 | Kisi din se what-if, optional wapsi | `simulation/scenario.py` | Implemented + auto test |
| FRQ-30 | Har rule parameter source ke saath list | `scenario_page.assumptions_table` | Implemented + auto test |
| FRQ-31 | Background Blender se exact 3D frames | `simulation/blender_build.py` | Job/command ka auto test; asal Blender run system test (TC-12) |
| FRQ-32 | Blender ke baghair window mein 3D bed | `viewer/`, `twin_page.py` | Implemented + auto test (stand-in browser) |
| FRQ-33 | Ghumana, zoom, pan, reset, front/side/top | `viewer.js`, `twin_page.py` | Implemented, system test |
| FRQ-34 | Growth states mein aage peeche aur animation | `twin_page.py` | Implemented + auto test |
| FRQ-35 | Batana ke view exact hai ya closest | `frames.py`, `matching.py` | Implemented + auto test |
| FRQ-36 | 3D start na ho to wajah; rendering check | `viewer/check.py`, `rendering.py` | Implemented + auto test (`test_rendering.py`) |
| FRQ-37 | Har jagah light/dark theme, yaad rakhna | `ui/theme.py` | Implemented + auto test |
| FRQ-38 | `BuckwheatTwin.exe` wala Windows folder | `scripts/build_app.py` | Implemented, system test (TC-14) |
| FRQ-39 | Window ke baghair self-check | `packaging/buckwheat_twin_app.py` | Implemented, system test (TC-14) |

### B3. Non-functional requirements (report Section 4.5, NFRQ-01 se NFRQ-19)

| ID | Khoobi | Asaan matlab | Kaise verify ho sakta hai | Status |
|---|---|---|---|---|
| NFRQ-01 | Performance | 3D state < 100 ms mein draw | 3D page ke report kiye draw times | Report: project computer par 38–73 ms (TC-08). **Yahan verify nahi hua** |
| NFRQ-02 | Performance | Lambe kaam ke dauran window chalti rahe | Code mein background `QThread`/`QProcess`; app use karke | Design code mein verified; rawaiya system test se |
| NFRQ-03 | Performance | Scenario charts foran update | Value badal kar | Report: simulation dasiyon ms leti hai; system test |
| NFRQ-04 | Reliability | Kharab line, missing photo ya offline Pi app ko na roke | Importer aur live tests | Implemented + auto test |
| NFRQ-05 | Reliability | Blender/PyTorch/GPU na ho to wazahat, baqi chalta rahe | Missing Blender aur no-PyTorch path ke tests | Implemented + auto test |
| NFRQ-06 | Security | Credentials code/config/DB/logs/screen par kabhi nahi | Code review, `test_password_is_not_shown_and_is_forgotten_on_close` | Implemented + auto test |
| NFRQ-07 | Security | HTTPS, sirf sign-in aur `/api/sensors`, koi khula port nahi | Code review (`client.py`, `twin://` scheme) | App ki taraf verified; **Pi ki taraf HTTPS verify nahi hua** |
| NFRQ-08 | Security | Mana hua sign-in khud se dobara try na ho | `test_refused_sign_in_is_not_retried` | Implemented + auto test |
| NFRQ-09 | Data integrity | Dataset ya original Blender file par kabhi na likhe | `test_source_files_are_not_modified` | Implemented + auto test (dataset); Blender file TC-12 ke mutabiq |
| NFRQ-10 | Data integrity | Har value par Live/Observed/Manual/Predicted/Simulated label | Page badges | Implemented (page labels); har ek value ka mukammal check nahi hua |
| NFRQ-11 | Data integrity | Live readings save na hon | Code review | Implemented (live feed se likhne ka koi rasta nahi) |
| NFRQ-12 | Usability | Asaan wazahat, ek jaise rang, gap markers | Dekh kar | Implemented (page headers, grey bands) |
| NFRQ-13 | Usability | 1920 × 1080 ke liye design, chhoti screen par bhi qabil-e-istemaal | Chhoti screen par chala kar | **Verify nahi hua** |
| NFRQ-14 | Maintainability | Alag packages | Folder structure | Verified (config, data, live, analysis, simulation, ml, viewer, ui) |
| NFRQ-15 | Maintainability | Tests asal dataset ke baghair chalein | Test suite | Verified: tests synthetic data use karte hain; `test_september_dataset` asal files use karta hai lekin na hon to skip ho jata hai |
| NFRQ-16 | Portability | Dedicated GPU ke baghair Windows 10/11 | Doosre PC par chala kar | Report: packaged build project computer par chala; software rendering confirm. Doosre PCs verify nahi |
| NFRQ-17 | Portability | Dataset folders `config.toml` mein | `test_config.py` | Implemented + auto test |
| NFRQ-18 | Safety | Scenarios kabhi equipment se na juren | Code review | Verified: app mein hardware par likhne ka koi rasta nahi |
| NFRQ-19 | Safety | Custom builds sirf app ke banaye folders hatayein | `test_only_earlier_custom_builds_are_removed` | Implemented + auto test |

---

## C. Testing ke concepts aur project ke test cases

### C1. Concepts asaan alfaaz mein
| Term | Matlab | Hamare project se misaal |
|---|---|---|
| Software testing | Check karna ke software wohi karta hai jo usay karna chahiye | pytest chalana; asal data par app chalana |
| Test case | Ek tay shuda check: preconditions, inputs/steps, expected result | TC-01 Validate Dataset Import |
| Expected vs actual result | Kya hona chahiye vs kya hua | Expected 3,116 readings; actual 3,116 |
| Pass / Fail | Actual = expected / nahi | |
| Blocked | Chal nahi sakta kyunke koi zaroori cheez gaib hai | Pi band ho to live test |
| Not executed | Plan hua lekin abhi chala nahi | |
| Unit test | Ek chhote hisse ko akele test karna | `test_gap_is_found_with_its_length` |
| Integration test | Kai hisson ko saath kaam karte test karna | Live page + client + stand-in dashboard |
| System test | Poori application ko user ki tarah test karna | TC-06 asal Pi ke saath live readings |
| Functional testing | Functions (FRQs) check karna | TC-01 se TC-13 |
| Non-functional testing | Khoobiyan (speed, security) check karna | TC-08 draw time, NFRQ-06 password kabhi nahi dikhta |
| Hardware testing | Devices aur wiring check karna | Pi ka `test_serial.py` parsed readings print karta hai; formal test case nahi |
| Model evaluation | Unseen data par prediction ka error naapna | 23–25 Sep par MAE |
| Regression testing | Har tabdeeli ke baad saare tests dobara chalana | Har change ke baad poora suite (report 7.3) |
| Verification | "Kya product sahi banaya?" (spec ke mutabiq) | FRQ/NFRQ ke against tests |
| Validation | "Kya sahi product banaya?" (users ki zaroorat ke mutabiq) | Supervisor ko demonstration; asal users abhi nahi |

**Zaroori baat:** kam MAE **model evaluation** hai, is baat ka saboot nahi ke software requirements pass hain. Software tests aur model metrics alag sawalon ka jawab dete hain.

### C2. Automated test files (16 files, 129 tests)
`test_importer` (14), `test_live` (21), `test_scenario_page` (17), `test_rules` (13), `test_forecasting` (11), `test_ui` (8), `test_recorded` (5), `test_library` (5), `test_photos` (5), `test_september_dataset` (5), `test_camera` (4), `test_photo_pipeline` (4), `test_rendering` (4 functions, parameters ke saath 7 cases), `test_store` (4), `test_twin_page` (4), `test_config` (2). Interface tests Qt offscreen chalate hain aur browser aur Pi ki jagah stand-ins lagate hain.

### C3. 14 documented test cases (report Section 7.4)
**Status** column woh hai jo report mein likha hai. **Is preparation mein check hua saboot** column batata hai ke kya alag se confirm ho saka.

| TC | Title | Requirements | Report status | Is preparation mein check hua saboot |
|---|---|---|---|---|
| TC-01 | Validate Dataset Import | FRQ-07–10, NFRQ-09 | Pass | **Confirm:** 3,116 readings, 11 gaps (43.4 h), 6 impossible PAR, 37 missing soil temp 2, 124 NUL bytes; importer tests pass |
| TC-02 | Display Growing Conditions | FRQ-09, 11, 13 | Pass | `test_ui` pass; visual check dobara nahi kiya |
| TC-03 | Generate Data Integrity Report | FRQ-16–18 | Pass | 44 issues aur 11 gaps confirm; status counts dobara nahi chale (photos chahiye) |
| TC-04 | Measure Photos and Label Camera Positions | FRQ-12, 14, 19–21 | Pass | **Database mein confirm:** 1,290 daylight, 639 dark, 493 lamp-lit, 16 positions; photo tests pass |
| TC-05 | Validate Live Client Behaviour | FRQ-01–05, NFRQ-06, 08 | Pass | **Confirm:** saare 21 `test_live` tests pass |
| TC-06 | Monitor Live Readings from the Greenhouse | FRQ-01–03, 06, NFRQ-07 | Pass | Sirf screenshot ka saboot (21 Oct 2026, 21:31:48); **dobara nahi chala** |
| TC-07 | Open a Recorded Day in 3D | FRQ-06, 15, 35 | Pass | Automated test pass; asal 3D view dobara nahi chala |
| TC-08 | Display the Embedded 3D Twin | FRQ-32–34, NFRQ-01 | Pass | Tests pass; **38–73 ms dobara nahi naapa** |
| TC-09 | Validate Plant Rules and Assumptions | FRQ-27, 30 | Pass | Rules tests pass; library comparison **yahan skip** (GLB files copy nahi hui) |
| TC-10 | Apply a Scenario Simulation | FRQ-27, 29, NFRQ-03 | Pass | **Rules chala kar confirm:** day 19 se drought → day 30 par health 0.37, bina iske 0.52 |
| TC-11 | Follow the Recorded Greenhouse | FRQ-28 | Pass | **Confirm:** days 9–21 Observed, day 17 day 16 ko dohrata hai, day 16 air 36.4 °C, day 30 Predicted |
| TC-12 | Build Exact 3D Frames | FRQ-31, NFRQ-19 | Pass | Job/command tests pass; Blender run (8–10 s) **dobara nahi chala** |
| TC-13 | Train and Evaluate Forecasting Models | FRQ-22–26 | Pass | **Confirm:** 183/160 test moments; models save karte waqt stored metrics dobara aaye (43/48 bilkul same) |
| TC-14 | Theme, Packaging and Rendering Check | FRQ-36–39 | Pass | Theme/config/rendering tests pass; packaging aur self-check **dobara nahi chale** |

> Yeh mat kahiye ke "saare 14 test cases aaj pass hue". Yeh kahiye: "Report mein saare 14 saboot ke saath pass likhe hain; hum ne data aur simulation ke figures aur automated tests dobara check kiye."

### C4. Kisi test case ko live kaise dikhayein
- **TC-01:** `python -m buckwheat_twin summary` → readings, coverage, gaps, issues by type dikhata hai.
- **TC-05:** `python -m pytest tests\test_live.py -v` → 21 tests.
- **TC-10:** Scenario Lab → Recorded greenhouse → Drought from day 19 → slider 30 par.
- **TC-13:** Forecasts → How accurate are the models (dobara train ki zaroorat nahi).
- **Poora regression:** `python -m pytest` (preparation run mein taqreeban 30 second).

---

## D. Architecture aur data flow

### D1. Terms
| Term | Matlab | Hamari misaal |
|---|---|---|
| Component | Wazeh kaam wala aisa hissa jo badla ja sake | Live client, importer, 3D viewer |
| Module | Code ki ek file | `ml/models.py` |
| Package | Modules ka folder | `buckwheat_twin.simulation` |
| Service | Program jo requests ka jawab de | Pi dashboard |
| API | Tay shuda request/jawab ka format | `GET /api/sensors` → JSON |
| Data flow | Hisson ke darmiyan data ka chalna | CSV → importer → Session → pages |
| Layered architecture | Upar wali layers sirf neeche wali use karti hain | UI → application → engine → data |

### D2. Poora system kaise jura hai
```
[Sensors] → [ESP32 firmware, C++] --USB serial JSON har 1 s--> [Pi logger, Python]
                                                                ├─ har 300 s CSV + JPEG ──(copy)──► dataset/ (read-only)
                                                                └─ dashboard ──HTTPS/Tailscale──► live/client.py
 Desktop app (ek Python process):
   Presentation: 6 pages (PySide6)
   Application : Session (dataset + DB ek dafa load), LiveFeed (thread)
   Engine      : ml (forecasts), simulation (rules), analysis (photos), viewer (twin:// + Three.js)
   Data        : importer, quality/integrity, store (SQLite), live client
 Main thread se bahar: live polling thread, 3D ke liye Chromium render process, optional Blender process
```
- Koi cloud service nahi, koi message broker nahi.
- Yeh client–server application **nahi** (purani SRS mein socha gaya, apnaya nahi gaya).

### D3. Agar koi component fail ho jaye
| Failure | Asar | Kaise sambhalta hai |
|---|---|---|
| Pi offline / Tailscale band | Live data nahi | Aakhri values grey, har 60 s tak retry; baqi pages par koi asar nahi |
| Ghalat password | Live data nahi | "Sign-in refused", khud se retry nahi |
| CSV ki kharab line / NUL bytes | Woh line zaya | Skip aur report; baqi file use hoti hai |
| Photo gaib | Photo nahi | Status MISSING dikhta hai |
| PyTorch nahi | LSTM/GRU nahi | Paanch models train, note dikhta hai |
| Blender nahi | Exact 3D builds nahi | Button wazahat ke saath grey; closest views chalte rehte hain |
| GPU/3D start nahi | 3D nahi | Message; `check3d --apply` software rendering chun leta hai |
| ESP32 nikal gaya | Pi ko readings nahi | Pi ka serial worker har 2 s retry |
| Camera fail | Us reading ki photo nahi | Row status `CAMERA_ERROR` ke saath save |

---

## E. Traceability aur kamiyan

### E1. Mukhtasar traceability table
| Requirement group | Component | Test case | Saboot / status |
|---|---|---|---|
| Live monitoring FRQ-01–06 | `live/`, `live_feed.py`, `dashboard_page.py` | TC-05, TC-06 | 21 auto tests pass; 21 Oct ka live screenshot |
| Import aur validation FRQ-07–10 | `data/importer.py`, `quality.py` | TC-01 | Figures dobara confirm |
| Growing conditions FRQ-11–15 | `history_page.py` | TC-02, TC-04, TC-07 | Auto tests pass |
| Data integrity FRQ-16–18 | `integrity.py`, `quality_page.py` | TC-03 | System test (report) |
| Photos FRQ-19–21 | `photos.py`, `camera.py`, `store.py` | TC-04 | DB figures confirm |
| Forecasting FRQ-22–26 | `ml/` | TC-13 | Test moments aur metrics confirm |
| Scenarios FRQ-27–31 | `simulation/` | TC-09–TC-12 | Rule results dobara confirm |
| 3D twin FRQ-32–36 | `viewer/`, `twin_page.py` | TC-07, TC-08, TC-14 | Auto tests; timings report se |
| Settings/packaging FRQ-37–39 | `theme.py`, `build_app.py`, packaging | TC-14 | Kuch auto; packaging report se |
| NFRQ-01–19 | mukhtalif | TC-05, 08, 10, 12, 14 | Table B3 dekhein |

### E2. Jo farq maloom hone chahiye
| Kahan | Farq |
|---|---|
| Purani SRS vs implementation | Purani SRS: fonio, web dashboard, Firebase/MongoDB, MQTT, Unity, pH/EC sensors, crop growth prediction, "REQ-4" do dafa. Final report ka Chapter 4 isay replace karta hai |
| Purani SRS vs report | Purani SRS mein REQ-x numbering; final report mein FRQ-01–39 aur NFRQ-01–19 |
| Purani SRS section 5.5 | Kehti hai models government agencies approve karengi; project notes kehte hain isay theek karna hai |
| Page ka naam | Code: "Forecasts"; README/user guide/packaged build: "Climate Outlook" |
| Pi code | Check kiye gaye Pi folder mein woh `/login` ya `/api/sensors` endpoints nahi jo app use karti hai |
| Project notes R6 | "Recorded readings limit cross karein to alerts": sirf live watch ranges hain (default mein koi set nahi) |
| Project notes R8 | "Manual observations (stage, height, notes)": implement nahi hua |
| Project notes R9 | Har camera position ka green-pixel index "basic" likha hai |
| Report Section 5.9 | Kehti hai optimal, drought, heat-stress aur combined-stress ki libraries export huin; folder mein `recorded_greenhouse` aur ek custom build bhi hai (masla nahi, bas zyada hain) |
| Firmware | Fan relay mojood hai (firmware mein automatic control) lekin uski halat log nahi hoti; app "no control" hai |

### E3. Woh claims jo verify kiye baghair na karein
- "Saare 14 test cases aaj pass hain" (pehle dobara chalayein).
- "3D twin sensors se real time mein update hota hai" (nahi hota).
- "Plant model scientifically validated hai" (parameters assumptions hain).
- "Pi par certificate ke saath HTTPS configured hai" (check kiye gaye Pi code mein nahi).
- "Draw time har computer par 38–73 ms hai" (sirf project computer par naapa).
- "App har Windows PC par chalti hai" (sirf project computer par test hui).

---

## F. Viva sawal o jawab: diagrams, requirements, testing

### 1. Basic sawal
**S1. Functional requirement kya hai? Ek misaal dein.** System kya karta hai. FRQ-10: logging gaps dhoondhna aur shuru, khatam aur lambai report karna.

**S2. Non-functional requirement kya hai? Ek misaal dein.** Ek khoobi. NFRQ-06: credentials kabhi code, config, database ya logs mein save na hon.

**S3. Use case diagram kya hai?** Yeh actors aur woh kaam dikhata hai jo woh system ke saath kar sakte hain. Hamare mein ek insaani actor, User, aur saath Raspberry Pi aur Blender hain.

**S4. «include» aur «extend» mein kya farq hai?** Include = base use case ka hamesha hissa (live monitoring mein sign in include hai). Extend = optional izafa (what-if change scenario chalane ko extend karta hai).

**S5. Aap ke paas kitne tests hain?** 16 files mein 129 automated tests, aur 14 documented system test cases (TC-01 se TC-14).

### 2. Samajh wale sawal
**S6. FRQ-22 functional kyun hai, non-functional kyun nahi?** Yeh forecasting function ka ek khaas rawaiya batata hai (examples kaise split hote hain), speed jaisi aam khoobi nahi.

**S7. DFD aur sequence diagram mein kya farq hai?** DFD batata hai processes aur stores ke darmiyan kaunsa data chalta hai. Sequence diagram ek interaction ke liye objects ke darmiyan messages ki waqt ke saath tarteeb dikhata hai.

**S8. Integration aur system testing mein kya farq hai?** Integration tests modules ko saath kaam karte check karte hain (live page + client + stand-in dashboard). System tests poori app ko user ki tarah check karte hain (asal Pi ke saath TC-06).

**S9. Verification aur validation mein kya farq hai?** Verification: sahi banaya (spec ke mutabiq; hamare tests). Validation: sahi cheez banayi (users ki zaroorat ke mutabiq; supervisor ko dikhaya, asal kashtkaron ko abhi nahi).

**S10. Aap ke project mein regression testing kya hai?** Har tabdeeli ke baad poora pytest suite chalana taake jo bhi toota ho pakra jaye.

### 3. "Yeh kyun choose kiya?" wale sawal
**S11. Layered architecture kyun?** Yeh UI ko logic se alag karta hai, is liye engine aur data ko window ke baghair test aur command line se use kiya ja sakta hai.

**S12. Tests mein Pi aur browser ki jagah stand-ins (nakli) kyun?** Tests har jagah asal greenhouse ya graphics card ke baghair chalne chahiye, aur har dafa ek jaisa natija dein.

**S13. Aap ke database mein foreign keys kyun nahi?** Schema chhota hai aur app khud sambhalti hai; sirf ek link (photo → camera position) code rakhta hai. FOREIGN KEY lagana ek munasib behtari hogi.

### 4. Implementation ke sawal
**S14. Aap ko kaise pata FRQ-07 (file na badalna) kaam karta hai?** `test_source_files_are_not_modified` import ke baad check karta hai ke files nahi badlin, aur importer files read-only kholta hai.

**S15. Live client wala test case kaise dikhayenge?** `python -m pytest tests\test_live.py -v`: 21 tests jo sign in, expiry, ghalat password, offline back-off aur ajeeb values ki marking cover karte hain.

**S16. Kaunsi requirement verify nahi hui?** NFRQ-13 (chhoti screens par istemaal) ka koi recorded test nahi. NFRQ-01 ki timing sirf project computer par naapi gayi. Pi ki taraf HTTPS hamare check kiye code se bahar hai.

**S17. State machine diagram kya dikhata hai?** Live connection: Off, Connecting, Live, Retrying (network ke masail, intezar 60 s tak barhta hai) aur Rejected (mana hua sign-in, dobara try nahi).

### 5. Mushkil follow-up sawal
**S18. Aap ka test case Pass kehta hai. Asal result dikhaiye.** Actual Result field dikhayein (maslan TC-01: saare figures dobara aaye) aur jahan mumkin ho live chala kar dikhayein (`python -m buckwheat_twin summary`).

**S19. Aap ke model ka error kam hai. Kya is se saabit hota hai ke system kaam karta hai?** Nahi. MAE model ko evaluate karta hai. Software requirements TC-01 se TC-14 aur automated suite jaise tests se saabit hoti hain.

**S20. Aap ki purani SRS ghair maamooli halaat par alarm maangti hai. Kya implement hua?** Kuch had tak: Live Monitoring optional watch ranges se bahar readings flag karta hai, lekin default mein koi configured nahi aur recorded data ke liye alarm history nahi.

**S21. Agar logging ke dauran ESP32 fail ho jaye to kya hoga?** Pi ka serial worker har 2 second dobara connect karne ki koshish karta hai. Is dauran logger worker phir bhi har 300 s jagta hai aur `sharedData.get()` mein jo reading pari ho usay save karta hai, yaani failure se pehle aayi aakhri reading, naye timestamp ke saath. Is tarah fail hua ESP32 CSV mein purani values dohra sakta hai. Yeh `logger_worker.py` ki asal kamzori hai. Hal yeh hoga ke har reading ke aane ka waqt save karein aur purani readings skip ya flag karein.

**S22. Kya deployment diagram hai?** Nahi. Yeh ek faidamand izafa hoga jo ESP32, Pi, PC aur Tailscale link dikhaye.

**S23. Aap ka ER diagram foreign keys dikhata hai lekin database mein koi nahi. Kya yeh tazaad nahi?** ER diagram logical model hai; database diagram physical tables dikhata hai, aur report saaf kehti hai ke koi FOREIGN KEY constraint declare nahi aur link application sambhalti hai.

---
*Cross-references:* technologies → Document 1; model evaluation → Document 2; pages ka rawaiya → Document 4; khule masail → *Things to Confirm Before Evaluation*.
