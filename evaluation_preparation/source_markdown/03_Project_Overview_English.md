# Document 3: Complete Project Overview and Problem Justification

**Purpose:** to explain the project from the very beginning, even to someone who has never heard of a digital twin, and to justify why it is worth doing.
**Sources:** the final report (`final_doc_solved.docx`, Chapters 1–3 and 9), the approved proposal (`docs/26 - AI Based Digital Twin For Sustainable Crop Growth.pdf`), the old SRS, `README.md`, `docs/requirements_and_architecture.md` and the code.

> **Statistics rule.** The only statistics used below are the ones already cited in your report: FAO 2017 [1] and the Pakistan Economic Survey 2024–25 [2]. They were checked against those sources on 23 October 2026 when the presentation was prepared. Do not add other numbers about crop losses unless you have a source.

---

## A. Domain, subdomain, specific problem, proposed solution

These four words go from wide to narrow, like zooming in on a map.

| Level | Meaning | In our project |
|---|---|---|
| **Domain** | The broad field | **Agriculture** (food production, sustainable crop management) |
| **Subdomain** | A smaller area inside it | **Smart agriculture / precision farming**: sensors, data, AI and digital twins for controlled-environment (greenhouse) cropping |
| **Specific problem** | The exact difficulty we focus on | A small greenhouse growing an under-researched crop (**buckwheat**) has no affordable tool that combines live sensing, data checking, forecasting, crop simulation and a visual model, so conditions are understood late and resources are used inefficiently |
| **Proposed solution** | What we built | A low-cost **AI-based digital twin**: a Windows application that reads the greenhouse rig's live and recorded data, checks its quality, forecasts the climate with trained models, simulates the bed under real or "what-if" conditions and shows it in 3D |

**One sentence:** *In agriculture (domain), within smart greenhouse farming (subdomain), small growers of under-used crops such as buckwheat lack an affordable integrated monitoring and prediction tool (problem), so we built a low-cost AI-based digital twin of a greenhouse buckwheat bed (solution).*

---

## B. The problem in simple language

### B1. The general agricultural problem (from the report)
- Agriculture must feed more people with fewer resources. FAO projects about **9.7 billion people by 2050** and demand at least **50 % higher** [1].
- In Pakistan agriculture contributed about **23.5 % of GDP** and employed **over 37 % of the labour force** in 2024–25 [2].
- Much crop management still depends on **manual observation**. Conditions change all the time, but checks are occasional and leave no record, so stress is noticed late and water, energy and fertiliser are used inefficiently.

### B2. Why buckwheat, why a greenhouse
- The proposal targeted **under-utilised, climate-resilient crops** (it used fonio as the example). The crop actually grown is **common buckwheat** (*Fagopyrum esculentum*): short life cycle, low nutrient needs, gluten-free, comparatively little studied [4].
- Buckwheat is **sensitive to heat and dryness**, especially early in growth and at flowering [4]. Most of Pakistan's summer is outside its comfort range, so a controlled greenhouse was used.

### B3. Why sensor readings alone are not enough
A sensor tells you "it is 58 °C now". It does not tell you:
- whether the data you have is complete and trustworthy (gaps, power cuts, impossible values);
- what is likely to happen in the next hours (forecasting);
- how the crop might respond if conditions changed (simulation);
- how to see all of this together with the photos and the plants.

### B4. Who could benefit
Students and researchers running greenhouse experiments, small growers, and supervisors/evaluators who need to see clearly which values are measured and which are modelled. *(These are the user classes in report Section 4.2.3. The project has not been tested with real farmers; do not claim that.)*

### B5. Problems in our own data that the project had to handle (verified)
- 3,116 readings, **68.6 %** of the expected five-minute slots; **11 logging gaps**, the longest **43.4 hours** (26–28 Sep).
- A power cut left **124 NUL bytes** at the end of the 21 September file.
- **6 impossible light readings** on 20 September (above the sensor's possible range).
- **37 missing values** from soil temperature probe 2 on 26 September.
- **694 readings without a photo**, 639 black night frames, and the camera was moved: **16 camera positions**.
- Soil moisture is **uncalibrated raw counts**; there is **no pH or EC sensor**; **no plant height or leaf count** was measured.

### B6. Assumptions and limitations (state them honestly)
- One bed, one run, 16 days of data; forecasts tested on 3 days.
- The plant growth model uses **assumed** parameters from the 3D generator; it has not been calibrated.
- The system is decision support. **The desktop application does not control any greenhouse equipment** (the ESP32 firmware has its own fan relay rule; see Document 1, Q20).

---

## C. Our solution from sensor to screen

### C1. The real workflow (verified in the code)

```
1. Sensors (air temp/humidity, 2 soil temp, 2 soil moisture, CO2, NPK, PAR)
        │  wires: I2C, 1-Wire, analogue, UART, RS485/Modbus
2. ESP32 sensor node: reads each sensor on its own timer, sends one JSON line per second
        │  USB serial cable
3. Raspberry Pi logger: keeps the latest reading; every 5 minutes adds the time,
   takes a 1920×1080 photo, appends a row to that day's sensor_data.csv
        │                                        │
        │ folders copied to the PC               │ dashboard answers over HTTPS (Tailscale)
        ▼                                        ▼
4. Desktop application (Buckwheat Digital Twin)
   ├─ Import + validation (never changes the files)          → Data Integrity page
   ├─ History charts + photo of each moment                  → Growing Conditions page
   ├─ Live readings every 5 s                                → Live Monitoring page
   ├─ Forecasting: 7 models, tested on unseen days           → Forecasts page
   ├─ Rule-based plant simulation, recorded or what-if        → Scenario Lab page
   └─ 3D bed drawn with Three.js from pre-exported states    → 3D Digital Twin page
```

### C2. Purpose of each part
| Part | Purpose |
|---|---|
| ESP32 | Reliable, timed reading of many different sensors |
| Raspberry Pi | Time-stamping, photographs, storage, live dashboard |
| CSV files + photos | The permanent, original record (never modified) |
| SQLite database | What the app adds: photo measurements, camera labels, sowing date, forecast results |
| ML forecasting | "What will the climate be in 1 or 3 hours?" with measured error |
| Rule-based simulation | "What do the rules say happens to the plants under these conditions?" |
| 3D view | Makes the simulated state easy to see and explain |

### C3. Every value has a label (a key strength)
| Label | Meaning |
|---|---|
| **Live** | Read from the Pi right now; never stored |
| **Observed** | Recorded by the rig |
| **Manual** | Typed by a person (sowing date, camera labels) |
| **Predicted** | Output of a trained model, shown with its test error |
| **Simulated** | Output of the rule-based plant model |

### C4. What is a digital twin? (everyday analogy)
Think of a **flight simulator** linked to a real aeroplane. The simulator copies the plane's real position and instruments (monitoring), it can tell the pilot what will probably happen in the next minutes (prediction), and the pilot can try a risky manoeuvre in the simulator without danger to the real plane (what-if). A digital twin does the same for a physical thing: here, a greenhouse buckwheat bed.

Another simple analogy: a **cricket match analysis screen** shows the live score (live data), the history of overs (records), the predicted final score (forecast) and "what if he gets out now?" (scenario).

---

## D. What makes our project different (without overclaiming)

### D1. Comparison with common approaches

| Approach | What it gives | What it lacks | Our project |
|---|---|---|---|
| Basic greenhouse monitoring | Current readings | History, forecasts, simulation | Includes it (Live Monitoring) |
| Sensor dashboard | Graphs of readings | Data-quality report, prediction | Includes it plus plain-language data integrity |
| Threshold automation | Switches a device at a limit (for example a fan) | Understanding, prediction | Exists only in the ESP32 firmware (fan relay); the app does not control anything |
| Historical visualisation | Past trends | Link to photos and crop | Charts linked to the photo of each moment |
| Forecasting system | Future climate values | Usually no crop or 3D view | 7 models, evaluated on unseen days, with error bars |
| 3D digital twin | Visual crop model | Often needs a game engine or dense sensors | Rule-based 3D bed in an ordinary Windows app, no Blender or GPU needed |

**Our combination:** live + recorded data, transparent data quality, evaluated forecasting, scenario simulation and an embedded 3D bed, in one low-cost desktop app, with every value labelled by origin.

**Avoid saying:** "first in the world" or "the only one". The report says, carefully, "to the best of the team's knowledge, no fully functional digital twin is available on the market for a small greenhouse crop such as buckwheat". Keep to that wording.

### D2. What it does *not* yet provide
- The 3D bed is **not driven by live readings** and the plant state is **simulated, not measured**.
- No automatic control of irrigation or ventilation from the app.
- No alerts history; live readings are not stored.
- No pH/EC sensing; soil moisture uncalibrated; no growth or yield prediction from measured plant data.
- Single user, no accounts.

### D3. Prototype vs monitoring system vs control system vs digital twin
| Term | Meaning | Are we this? |
|---|---|---|
| Prototype | A working first version to prove an idea | **Yes**, a research prototype |
| Monitoring system | Collects and shows readings | **Yes**, part of it |
| Automated control system | Changes the environment by itself | **No** (only the firmware's fan rule) |
| Digital twin | Virtual copy linked to the real system, used to monitor, predict and explore | **Yes in the decision-support sense**; not a fully synchronised twin, because the plant side is simulated and live readings do not update the 3D bed |

---

## E. Objectives, scope and limitations

### E1. Main objective (aim, report Section 1.6)
To develop an AI-based digital twin of a greenhouse buckwheat bed that supports informed and sustainable crop management by integrating environmental monitoring, data validation, forecasting, growth simulation and 3D visualisation.

### E2. Specific objectives and status

| # | Objective | Status (verified in code/tests) |
|---|---|---|
| 1 | Acquire data live from the Pi and from the recorded dataset without modifying files | Implemented (live client; read-only importer; test that source files are not modified) |
| 2 | Validate the data and report missing values, damaged files, gaps and impossible readings in clear language | Implemented (Data Integrity page) |
| 3 | Show the history in linked charts with the photo of each moment, and measure the photos | Implemented (Growing Conditions; photo measurement and 16 camera positions) |
| 4 | Train baseline, ML and deep models and evaluate them on unseen days | Implemented (7 models, split at 23 Sep) |
| 5 | Scenario engine for recorded or user-defined conditions | Implemented (rule-based) |
| 6 | Interactive 3D model inside the app, without Blender or a dedicated GPU | Implemented (Three.js in Qt WebEngine) |
| 7 | Test, document and package as a Windows application | Implemented (129 tests, user guide, PyInstaller build) |

### E3. Intended users
Students and researchers (primary), supervisors and evaluators, developers who maintain the system (report 4.2.3).

### E4. Scope (in) and out of scope
- **In:** the rig as data source, live acquisition, import and validation, history and photos, photo measurement, forecasting, scenario engine, 3D twin, tests, Windows packaging.
- **Out:** controlling equipment, user accounts, cloud hosting, growth/yield prediction from measured plants.

### E5. Planned or incomplete compared with the proposal/old SRS
| Planned earlier | Now |
|---|---|
| Crop: fonio | Buckwheat (crop actually grown) |
| Web dashboard + cloud (Firebase/MongoDB), MQTT | Desktop app + local SQLite; USB serial and HTTPS |
| Unity/WebGL | Three.js inside the app |
| pH and EC sensors | Not present |
| Crop growth/yield prediction with LSTM/GRU/TCN | Climate forecasting with 7 models; TCN not done; growth is rule-based |
| Alarms for abnormal conditions | Only optional watch ranges on live readings (none set by default) |
| Roles and login | Not implemented (single user) |
| Manual observations such as height and notes (R8 in the project notes) | Not implemented; only the sowing date and camera labels are manual |

### E6. Future improvements (report Chapter 9 and project notes)
Calibrate soil moisture; add pH/EC sensors; measure plant height and leaf count to fit the rule parameters or train a growth model; store live readings and add alerts; a fixed camera with a scale marker; disease/stress detection from photos; pest monitoring; multi-user access.

---

## F. The project at different lengths

### F1. 30-second introduction
"Our project is an AI-based digital twin of a greenhouse buckwheat bed. Sensors connected to an ESP32 and a Raspberry Pi record the greenhouse every five minutes with a photograph. Our Windows application shows the live readings, checks the recorded data for problems, forecasts temperature, humidity, soil temperature and CO2 one and three hours ahead using trained models, and simulates the crop under real or what-if conditions in an interactive 3D view. Every value is labelled as live, observed, predicted or simulated."

### F2. One-minute explanation
"Agriculture has to produce more with fewer resources, and most crop monitoring is still manual. This is worse for under-used crops like buckwheat, which is sensitive to heat and drought. We built a low-cost digital twin for one greenhouse bed. On the hardware side, an ESP32 reads air temperature and humidity, two soil temperature probes, two soil moisture probes, CO2, NPK and light, and sends them to a Raspberry Pi, which saves a reading and a photo every five minutes. On the software side, a Python desktop application imports this data without changing it and reports gaps, a power-cut file and impossible values. It shows linked history charts with photos, live readings from the Pi, and forecasts from seven models, from simple baselines to LSTM and GRU, tested on days they never saw. One hour ahead, trained models beat the simple forecasts for all four measurements. A rule-based plant model, ported from our Blender generator, simulates growth and health, and the bed is drawn in 3D inside the app."

### F3. Three-minute explanation for the panel
1. **Problem (30 s):** food demand rising, resources limited; in Pakistan agriculture is 23.5 % of GDP. Monitoring is manual; under-used crops like buckwheat get little technology; buckwheat is sensitive to heat and dryness.
2. **Goal (15 s):** an affordable digital twin that turns raw sensor data into understanding and prediction for a small greenhouse.
3. **Hardware (30 s):** ESP32 with SHT45, two DS18B20, two capacitive soil probes, MH-Z19C, an NPK probe and a PAR sensor over RS485. USB to a Raspberry Pi with a camera (the report identifies it as a Raspberry Pi 5 from the camera log). Every 5 minutes a CSV row and a 1920×1080 photo. September run: 3,116 readings, 2,422 photos.
4. **Data quality (20 s):** the importer never changes files; it found 11 gaps, a power-cut file, 6 impossible light values and 37 missing soil values, and the app explains each in plain language.
5. **Forecasting (40 s):** 15-minute steps, split by time at 23 September. Seven models on the same test moments. One hour ahead: random forest 1.14 °C air temperature, GRU 2.97 % humidity, random forest 0.23 °C soil temperature, ridge 19.1 ppm CO2; all beat the simple forecasts. Three hours ahead, the time-of-day average was as good as any model, which is expected with 11 training days.
6. **Simulation and 3D (30 s):** rules from the Blender generator compute growth and health for 30 plants per day, following the recorded greenhouse or a what-if change such as drought from day 19. The 3D bed is drawn with Three.js inside the app; every output is labelled Simulated, and every parameter is listed as an assumption.
7. **Close (15 s):** 129 automated tests, Windows package, user guide. Next: longer data, plant measurements to calibrate the rules, more sensors.

### F4. "What problem are you solving, and how?"
"Small greenhouse growers of under-used crops like buckwheat have no affordable way to see, check and anticipate their growing conditions together with the crop. We solve this with a digital twin: sensors and a Raspberry Pi collect data, and our application validates it, forecasts the climate with tested models, and simulates and shows the crop in 3D."

### F5. "What is innovative about your project?"
"Not one single algorithm, but the integration and the honesty. We combine live and recorded sensing, plain-language data-quality reporting, forecasting evaluated on unseen days, a scenario engine and an embedded 3D bed in one low-cost desktop application, for a less-studied crop, and we label every value as live, observed, manual, predicted or simulated so nobody mistakes a simulation for a measurement."

---

## G. Viva question bank: overview and justification

### 1. Basic questions

**Q1. What is your project in one line?**
An AI-based digital twin of a greenhouse buckwheat bed that monitors, checks, forecasts and simulates the growing conditions and shows the bed in 3D.

**Q2. What is a digital twin?**
A virtual copy of a real system, kept up to date with data from it, used to monitor it, predict it and try changes without risk to the real thing.

**Q3. What is your domain and subdomain?**
Domain: agriculture. Subdomain: smart agriculture / precision greenhouse farming using IoT, AI and digital twins.

**Q4. Why buckwheat?**
It is the crop actually grown in the project greenhouse: short-cycle, nutritious, gluten-free and little studied, but sensitive to heat and drought, so monitoring is worthwhile.

**Q5. Who will use the system?**
Students and researchers running greenhouse experiments, plus supervisors and evaluators. It could help small growers, but it has not been tested with them.

### 2. Understanding-based questions

**Q6. What is the difference between monitoring and a digital twin?**
Monitoring shows readings. A twin also connects them to a model of the crop, predicts what comes next and lets you test what-if changes.

**Q7. Why are sensor readings alone not enough?**
They do not show whether data is missing or wrong, what will happen next, or how the crop may respond. Our app adds data-quality checks, forecasts and simulation.

**Q8. What are your objectives?**
Seven: acquire live and recorded data, validate it, show history with photos, train and evaluate forecasting models, provide a scenario engine, show an interactive 3D bed, and test/document/package the system.

**Q9. What is in scope and out of scope?**
In: data acquisition, validation, history, forecasting, simulation, 3D, tests and packaging. Out: controlling equipment, user accounts, cloud hosting, measured growth prediction.

**Q10. How is "AI" used in your project?**
Machine-learning and deep-learning models forecast the greenhouse climate. The plant growth part is rule-based, not AI, and it is labelled as a simulation.

### 3. Why-did-you-choose-this questions

**Q11. Why a greenhouse and not an open field?**
Buckwheat does not tolerate Pakistan's harsh summer heat and dryness well; a greenhouse lets the environment be measured closely and, where equipment exists, adjusted.

**Q12. Why did you change from fonio to buckwheat?**
Buckwheat is the crop actually grown and recorded; the proposal used fonio as an example of an under-utilised crop.

**Q13. Why a desktop app instead of the web dashboard in the SRS?**
One greenhouse, one user; no server, accounts or hosting needed. Agreed with the supervisor.

### 4. Implementation-specific questions

**Q14. How much data did you collect?**
From 12 September 17:41 to 28 September 11:57, 2026: 16 daily CSV files, 3,116 readings, 2,422 photos at 1920 × 1080.

**Q15. When was the crop sown and why does it matter?**
4 September 2026 (stored as manual data). It converts dates into "days after sowing", so the recording covers days 9 to 21 in the simulation. *Note: the live screenshot in the report is of a new bed sown on 5 October 2026; confirm which date your demo build uses.*

**Q16. What were the main results?**
Data problems found and reported without changing files; one hour ahead, trained models beat simple forecasts for all four measurements; the scenario engine matches the Blender generator exactly; 129 automated tests.

### 5. Challenging follow-up questions

**Q17. Is it really a digital twin if the plant state is simulated?**
It is a decision-support digital twin: it mirrors recorded conditions, shows live readings, predicts the climate and lets you explore changes. It is not fully synchronised with the real plants because we had no plant measurements, and live readings do not update the 3D bed. We state this clearly.

**Q18. How do you know your simulation is correct for buckwheat?**
We do not claim that. We verified that the Python rules reproduce the Blender generator exactly, but the parameters are assumptions not yet calibrated. Calibration needs measured plant height and leaf counts.

**Q19. What is the novelty if each component exists elsewhere?**
The integration in one low-cost tool for a less-studied crop, the transparent data-quality reporting, and the strict labelling of measured versus predicted versus simulated values.

**Q20. Is the project feasible for a real farmer?**
The hardware is low-cost and the app runs on an ordinary Windows PC without a GPU. It has not been field-tested with farmers; that would be future work.

**Q21. Did your system save water or energy?**
Not measured. The system supports better decisions, but we have no experiment proving savings. Do not claim it.

**Q22. What are the main limitations?**
One short run (16 days, 3 test days); uncalibrated soil moisture; no pH/EC; no plant measurements; assumed plant parameters; camera moved during the run; 3D not driven by live data.

**Q23. What is the future work?**
A longer recording with plant measurements, calibrating or replacing the rule parameters, calibrated sensors, storing live data with alerts, photo-based health and pest detection, and multi-user access.

---
*Cross-references:* technologies → Document 1; models and twin → Document 2; demonstration → Document 4; requirements and tests → Document 5.
