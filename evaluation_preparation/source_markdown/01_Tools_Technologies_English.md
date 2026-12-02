# Document 1: Tools, Technologies, Libraries and APIs

**Project:** AI-Based Digital Twin for Sustainable Crop Growth (the desktop application is called *Buckwheat Digital Twin*)
**Purpose of this document:** to help you explain every technology the project really uses, why it was chosen, and what the alternatives were.
**How this was prepared:** the project folder `D:\haseeb-fyp`, the ESP32 firmware in `D:\Greenhouse_DigitalTwin` and the Raspberry Pi code in `D:\Raspberry Pi code\GreenhouseDigitalTwin` were inspected on 25 October 2026. Versions are taken from `requirements.txt`, `pyproject.toml` and `platformio.ini`.

> **Important honesty rule.** Some technologies (Firebase, MongoDB, MQTT, Unity) appear in the old SRS (`docs/AI Based Digital Twin for Sustainable Crop Growth SRS DOC.pdf`) but are **not used anywhere in the code**. Do not say they are part of the system. Section F explains how to answer if you are asked about them.

---

## A. The system in one picture

The project has three programs, each on a different device.

```
 SENSORS ──wires──► ESP32 sensor node ──USB serial (JSON, 1 per second)──► Raspberry Pi logger
 (SHT45, DS18B20 ×2,   C++ / Arduino / PlatformIO                         Python
  soil probes ×2,                                                          ├─ saves CSV row + photo every 5 min
  MH-Z19C, NPK, PAR)                                                       └─ dashboard (web server)
                                                                                    │
            recorded CSV files + photos (copied to the PC)                   HTTPS over Tailscale
                                   │                                                │
                                   ▼                                                ▼
                         ┌───────────────────── Windows desktop application ─────────────────────┐
                         │ Python 3.12, PySide6 (Qt), pandas, scikit-learn, PyTorch, SQLite      │
                         │ pyqtgraph charts, Three.js 3D view inside Qt WebEngine                │
                         └───────────────────────────────────────────────────────────────────────┘
```

---

## B. Complete technology inventory (only what is really used)

### B1. Desktop application (`D:\haseeb-fyp`)

| Category | Technology (pinned version) | Where it is used |
|---|---|---|
| Language | Python 3.12 (README and `pyproject.toml`: `requires-python >= 3.12`) | All application code in `src/buckwheat_twin/` |
| Language (small part) | JavaScript (ES modules) | `src/buckwheat_twin/viewer/web/viewer.js`, the 3D page |
| Desktop UI framework | PySide6 6.12.0 (Qt 6 for Python) | `src/buckwheat_twin/ui/` (all six pages, main window, themes) |
| Embedded browser | Qt WebEngine (part of PySide6) | `viewer/bridge.py`, `viewer/scheme.py` host the 3D page |
| Charts | pyqtgraph 0.14.0 | Growing Conditions, Forecasts, Scenario Lab, Data Integrity charts |
| Data handling | pandas 3.0.6, NumPy 2.5.3 | Reading CSV, cleaning, 15-minute resampling, daily means, metrics |
| Machine learning | scikit-learn 1.9.1 | Ridge regression, random forest, gradient-boosted trees (`ml/models.py`) |
| Deep learning | PyTorch 2.14.1 (CPU) | LSTM and GRU networks (`ml/models.py`); optional, the app works without it |
| Image processing | Pillow 12.3.0 | Photo brightness, green share and camera-position signatures (`data/photos.py`) |
| Network client | requests 2.34.2 | Live readings from the Pi (`live/client.py`) |
| Database | SQLite (built into Python, `sqlite3`) | `app_data/twin.sqlite3`, written by `data/store.py` |
| 3D engine | Three.js (bundled in `viewer/web/vendor/three`; project notes say version 0.170, MIT licence) | Draws the 30-plant bed from GLB files |
| 3D file format | glTF 2.0 binary (`.glb`) | `assets/exported/<scenario>/state_XX.glb` |
| 3D modelling | Blender 5.2 (optional) | `assets/buckwheat_model.blend`, `assets/buckwheat_generator.py`, `scripts/export_plant_states.py` |
| Testing | pytest 9.1.1 | `tests/` (16 test files, 129 tests) |
| Packaging | PyInstaller 6.21.0 | `scripts/build_app.py` builds `BuckwheatTwin.exe` |
| Environment | conda environment `buckwheat-twin`, pip | README setup instructions |
| Font | Inter (SIL Open Font Licence, bundled) | `ui/fonts/` |
| Networking | Tailscale (private network) | Needed so the PC can reach the Pi; not a Python library |

### B2. ESP32 sensor node firmware (`D:\Greenhouse_DigitalTwin`)

| Item | Verified value (`platformio.ini`, `include/config.h`) |
|---|---|
| Board / framework | `esp32dev`, Arduino framework, platform `espressif32@6.9.0` |
| Build tool / IDE | PlatformIO (inside VS Code, `.vscode` folder present) |
| Language | C++ |
| Libraries | OneWire, DallasTemperature, Adafruit SHT4x, Adafruit Unified Sensor, Adafruit MLX90614, ModbusMaster, ArduinoJson 7 |
| Output | One JSON line every 1 second on USB serial at 115200 baud |

### B3. Raspberry Pi logger (`D:\Raspberry Pi code\GreenhouseDigitalTwin`)

| Item | Verified value |
|---|---|
| Language | Python |
| Serial link | pyserial (`serial`, `serial.tools.list_ports`), finds the ESP32 by its CP210x USB description |
| Camera | Picamera2 library, still image 1920 × 1080, JPEG quality 95 (`camera/camera.py`, `config.py`) |
| Image saving | Pillow |
| Storage | One `sensor_data.csv` per day in `data/YYYY/MM/DD/`, photos in `images/YYYY/MM/DD/`, plus `data/latest_data.json` |
| Dashboard in the inspected code | FastAPI app run by uvicorn on port 8000, sends readings to the browser over a WebSocket (`/ws`) every second (`dashboard/dashboard.py`). An older Flask version (`dashboard.py`, port 5000, `/latest`) is also in the folder. |
| Threads | `threading` with a lock (`shared_data.py`): one serial worker, one logger worker |

> **Not verified from the available project files:** the desktop app talks to the Pi with `POST /login` and `GET /api/sensors`. Those two endpoints are **not** in the inspected Pi folder (it only has `/`, `/static` and `/ws`). The Pi must be running a newer dashboard that is not in `D:\Raspberry Pi code`. Confirm this before the evaluation (see *Things to Confirm*).

### B4. Technologies that are **not** used (but appear in older documents)

| Mentioned in old SRS/proposal | Reality in the code |
|---|---|
| Firebase / MongoDB / cloud storage | Not used. Data is local: CSV files and SQLite. |
| MQTT broker | Not used. ESP32→Pi is USB serial; Pi→PC is HTTPS. |
| Unity 3D / WebGL game engine | Not used. Three.js (which uses WebGL) inside Qt WebEngine. |
| Soil pH and EC sensors | Not used. `ph_sensor.cpp` is an empty file; a pH pin is defined in `config.h` but nothing reads it. |
| TCN model | Not implemented. Only LSTM and GRU are the deep models. |

---

## C. Each important technology explained

For each one: what it is, where it is used, what job it does, why chosen, alternatives, trade-offs, an analogy and a likely question.

### C1. Python 3.12
- **What it is:** a general-purpose programming language that is easy to read and has a huge collection of libraries for data and machine learning.
- **Where:** the whole desktop application, the Pi logger and all scripts.
- **Job:** glue between data, models, charts and the window.
- **Why chosen:** pandas, scikit-learn and PyTorch are all Python-first, so data work, ML and the UI live in one language. The Pi logger is also Python, so the team uses one language on both sides.
- **Alternatives:** C# (.NET), Java, C++ or a JavaScript/Electron stack.
- **Trade-off:** Python is slower than C++ for heavy loops, but the heavy work (NumPy, scikit-learn, PyTorch, Qt) runs in compiled code underneath, so this does not matter here.
- **Analogy:** Python is the manager of an office; the specialists (NumPy, Qt, PyTorch) do the fast work.
- **Q: Why not C# or Java?** *A:* Our ML libraries (scikit-learn, PyTorch) are native to Python. Using one language for data, ML and UI kept the project simpler and testable with one tool (pytest).

### C2. PySide6 (Qt for Python) and Qt WebEngine
- **What it is:** the official Python binding of Qt, a professional framework for desktop windows, buttons, tables and threads. Qt WebEngine is a Chromium browser that can sit inside a Qt window.
- **Where:** `ui/main_window.py` (sidebar and pages), each `*_page.py`, `ui/theme.py` (light/dark), `viewer/bridge.py` (the 3D view).
- **Job:** draws the window, runs long tasks in background threads (`QThread`, `QProcess`), and hosts the 3D web page.
- **Why chosen:** (1) it looks and behaves like a modern desktop app; (2) it has real background threads so the window does not freeze during training or photo measurement (NFRQ-02); (3) WebEngine lets us show a Three.js 3D page *inside* the desktop window without a web server.
- **Alternatives:**

| Option | Good at | Why it was not used here |
|---|---|---|
| Tkinter | Built into Python, very simple | No embedded browser for 3D, dated look, weak tables and charts |
| PyQt6 | Same Qt features | Licence is GPL/commercial; PySide6 is the official LGPL binding |
| Web app (Flask/React) | Opens in any browser, multi-user | Needs a server, login security and hosting; the supervisor agreed a single-user desktop app |
| Electron | Web UI as desktop app | Would need JavaScript for the ML side or a separate Python server; much larger |

- **Analogy:** Qt is a ready-made house frame; WebEngine is a TV mounted on the wall that shows the 3D bed.
- **Q: Why a desktop app and not a website?** *A:* The system serves one greenhouse and one user. A desktop app needs no server, no user database and no internet hosting. This was agreed with the supervisor and is written in the report (Section 4.2.1).

### C3. pandas and NumPy
- **What they are:** NumPy handles fast arrays of numbers; pandas adds tables with column names and time indexes (like Excel inside Python).
- **Where:** `data/importer.py` (build the readings table), `data/quality.py` (gaps, impossible values), `ml/dataset.py` (`resample("15min").mean()`, lags with `shift`, rolling mean), `simulation/recorded.py` (daily means).
- **Why chosen:** time-series operations such as "average every 15 minutes", "value 1 hour earlier" or "mean of each day" are one line each in pandas. Doing this by hand with loops would be long and error-prone.
- **Alternative:** plain Python lists and the `csv` module (still used for the first raw read so broken lines can be skipped), or Polars (newer, faster, but less common with scikit-learn).
- **Analogy:** pandas is Excel that can be programmed and repeated exactly.
- **Q: Why read the CSV with the `csv` module first instead of `pandas.read_csv`?** *A:* The 21 September file ends with 124 NUL bytes from a power cut. Reading raw bytes, removing NULs and parsing line by line means one broken line never throws away the whole day. Then pandas converts the good lines.

### C4. pyqtgraph
- **What it is:** a fast charting library built on Qt.
- **Where:** all interactive charts (sensor history, forecasts, scenario growth/health/stress).
- **Why chosen:** it draws thousands of points quickly, supports hover tooltips and moving cursors, and fits directly into a Qt window. Matplotlib is better for static report images but slower for live interactive scrubbing.
- **Alternatives:** Matplotlib (static, slower interaction), Plotly (needs a browser view), QtCharts (fewer features).
- **Q: How do the charts avoid drawing a line across missing data?** *A:* `ui/session.py` function `with_breaks()` inserts an empty (NaN) point inside every gap longer than 1.5 × 5 minutes, and pyqtgraph is told `connect="finite"`, so the line stops at the gap.

### C5. scikit-learn
- **What it is:** the standard Python library for classical machine learning.
- **Where:** `ml/models.py`, `predict_tabular()`: `make_pipeline(StandardScaler(), Ridge(alpha=1.0))`, `RandomForestRegressor(n_estimators=300, min_samples_leaf=3, random_state=0)`, `HistGradientBoostingRegressor(random_state=0)`.
- **Why chosen:** reliable, well documented, same `fit/predict` interface for every model, works well on small tabular data (we have about 700 training examples).
- **Alternatives:** XGBoost or LightGBM (very strong boosted trees, extra dependency; scikit-learn's HistGradientBoosting is the same family), statsmodels (ARIMA-type models).
- **Q: Why not XGBoost?** *A:* scikit-learn's histogram gradient boosting is the same idea (boosted decision trees) and avoids another dependency. With only about 11 training days, the choice of library is not what limits accuracy.

### C6. PyTorch
- **What it is:** a deep-learning library for building neural networks.
- **Where:** `ml/models.py`, `fit_deep()`: one `torch.nn.LSTM` or `torch.nn.GRU` layer with 32 units, then `torch.nn.Linear(32, 1)`; Adam optimiser, mean-squared-error loss.
- **Why chosen:** popular, readable, runs on CPU; the packaged app includes the CPU version so "Train and evaluate" can train LSTM and GRU on any Windows PC.
- **Alternatives:** TensorFlow/Keras (similar ability), or no deep learning at all.
- **Special design:** it is **optional**. `deep_learning_available()` checks if `torch` can be imported. If not, the app trains only the other five models and shows a note (FRQ-26).
- **Q: Do you need a GPU?** *A:* No. The networks are tiny (GRU 4,161 parameters, LSTM 5,537 parameters) and train on CPU in seconds.

### C7. Pillow
- **What it is:** the standard Python image library.
- **Where:** `data/photos.py`: opens each photo at reduced size, measures brightness, the share of green pixels using the excess-green index `(2G − R − B)/(R + G + B) > 0.10`, and a small grey "signature" used to detect when the camera moved.
- **Why chosen:** these measurements are simple and transparent; a full computer-vision library (OpenCV) was not needed.
- **Alternative:** OpenCV (more powerful, larger), deep-learning vision models (need labelled images, which we do not have).
- **Q: Is this computer vision AI?** *A:* No. It is simple, rule-based image measurement (brightness and a colour index). We say so clearly.

### C8. SQLite
- **What it is:** a small database stored in a single file, built into Python.
- **Where:** `app_data/twin.sqlite3`, created in `data/store.py`. Eight tables: `meta` (for example the sowing date and theme), `photo_analysis`, `camera_positions`, `forecast_runs`, `forecast_metrics`, `forecast_predictions`, `forward_runs`, `forward_values`.
- **Job:** stores only what the application *adds*: photo measurements, camera labels, the sowing date, forecast results. The recorded sensor values stay in the CSV files (single source of truth).
- **Why chosen:** no server to install, one file, enough for one user.

| Storage option | Why not chosen |
|---|---|
| Firebase / cloud database | Needs internet, an account and security rules; the app is offline and single-user |
| MySQL / PostgreSQL | Needs a database server to install and run |
| Only CSV files | Hard to update a single record (for example a camera label) safely |

- **Q: Why not put the sensor readings in the database too?** *A:* The CSV files are the original evidence and are never modified (NFRQ-09). Keeping them as the only source avoids two copies that could disagree.

### C9. requests (HTTP client)
- **What it is:** the standard Python library for sending web requests.
- **Where:** `live/client.py`, class `GreenhouseClient`.
- **Job:** signs in (`POST /login` with a form), keeps the session cookie, then repeatedly asks `GET /api/sensors` and receives JSON.
- **Why chosen:** simple, reliable, handles cookies, timeouts and HTTPS certificates.
- See section D for how errors are handled.

### C10. Three.js, glTF/GLB and Blender
- **What they are:** Blender is 3D modelling software. A generator script inside the project's Blender file builds the 30-plant buckwheat bed. glTF 2.0 (`.glb`) is a compact "JPEG for 3D models". Three.js is a JavaScript library that draws 3D models in a web page using WebGL (the graphics card).
- **Where:** `scripts/export_plant_states.py` runs Blender in the background and writes one GLB file per growth state plus `manifest.json`. `viewer/web/viewer.js` loads them with `GLTFLoader` and lets the user rotate with `OrbitControls`.
- **Why chosen:** the bed model already existed in Blender. Exporting once means **Blender is not needed when the app runs**. Three.js runs inside Qt WebEngine, works without an NVIDIA GPU and can fall back to software rendering.
- **The private address scheme:** `viewer/scheme.py` registers `twin://`. `twin://app/viewer.html` serves the page and `twin://library/<scenario>/state_04.glb` serves the 3D files. No web server, no network port.

| 3D option | Trade-off |
|---|---|
| Unity / Unreal | Very powerful, but heavy, separate runtime, harder to embed in a Python window |
| Run Blender live | Exact, but Blender must be installed and it is slow (seconds per frame) |
| VTK / PyOpenGL | Possible, but would mean rewriting the plant model |
| **Three.js + pre-exported GLB (chosen)** | Light, offline, reuses the existing model; limitation: only pre-built states can be shown exactly |

- **Q: Is the 3D model real-time?** *A:* The view is interactive in real time (rotate, zoom). The plant *shape* comes from pre-built growth states chosen by the rule-based simulation. It is not driven by live sensor readings. See Document 2, section E.

### C11. pytest
- Runs the 129 automated tests in `tests/`. Interface tests run Qt offscreen and replace the real browser and the real Pi with stand-ins. Explained in Document 5.

### C12. PyInstaller
- Turns the Python application into a Windows folder with `BuckwheatTwin.exe` that runs without Python (`scripts/build_app.py`). It also includes a `--self-check` option.

### C13. ESP32, Arduino framework and PlatformIO
- **What they are:** the ESP32 is a cheap microcontroller with Wi-Fi, many input pins and several serial ports. The Arduino framework gives simple functions such as `analogRead()`. PlatformIO is a build and upload tool that pins library versions.
- **Where:** `D:\Greenhouse_DigitalTwin\src\main.cpp` and the sensor files.
- **Job:** reads every sensor on its own timer (non-blocking `millis()` loop) and prints one JSON line per second.
- **Why chosen:** the ESP32 has enough serial ports for the CO2 sensor (UART) and the RS485 bus at the same time, plus analogue pins for the soil probes. Doing this directly on the Raspberry Pi would need extra converter hardware, and a microcontroller handles fixed timing more reliably.
- **Alternatives:** Arduino Uno (too few serial ports and little memory), reading sensors directly on the Raspberry Pi GPIO (no analogue inputs).

### C14. Raspberry Pi with Picamera2
- **Job:** receives the ESP32 JSON, adds the real clock time, takes a photograph every 5 minutes, writes CSV files, runs the dashboard.
- **Why:** a small Linux computer with a camera connector, enough storage for thousands of photos, and network access.
- The report says the camera library log identifies a Raspberry Pi 5 (BCM2712) and a Camera Module 3 sensor (IMX708). *This log was not re-checked in this preparation.*

---

## D. APIs and communication

### D1. What an API is
An **API (Application Programming Interface)** is an agreed way for one program to ask another program for something. Example: the desktop app *asks* the Pi "give me your latest readings" and the Pi *answers* with data in an agreed format (JSON).

### D2. All communication links that really exist

| # | From → To | Method | Data | Rate |
|---|---|---|---|---|
| 1 | Sensors → ESP32 | I2C, 1-Wire, analogue, UART, RS485/Modbus | Raw sensor values | 1–5 s per sensor |
| 2 | ESP32 → Raspberry Pi | USB serial (CP210x bridge), 115200 baud | One JSON line with 13 fields | Every 1 s |
| 3 | Pi → its own disk | File writes | CSV row + JPEG photo + `latest_data.json` | Every 300 s |
| 4 | Pi → PC (recorded data) | Folders copied to the PC | Daily CSV files and photos | Manual copy |
| 5 | Pi dashboard → desktop app | HTTPS over Tailscale, `POST /login`, `GET /api/sensors` | JSON readings | Every 5 s by default (2–600 s) |
| 6 | Python ↔ 3D page | Qt WebEngine: Python calls `window.twin.show(...)`; page replies by console lines starting `TWIN:` | Which GLB to show; "ready"/"shown"/"error" | On demand |
| 7 | App → Blender (optional) | `QProcess` starts `blender.exe --background` with a job file | Scenario conditions; returns GLB files | On request |

### D3. The protocols in simple words

| Protocol | Simple meaning | Used for (verified in `config.h`) |
|---|---|---|
| I2C | Two wires (data + clock) shared by several sensors, each with an address | SHT45 air temp/humidity and MLX90614 infrared, SDA GPIO 21, SCL GPIO 22 |
| 1-Wire | One data wire for many sensors, each with a unique ID | Two DS18B20 soil temperature probes on GPIO 4 |
| Analogue input (ADC) | Pin reads a voltage as a number (12-bit, 0–4095) | Two soil moisture probes, GPIO 34 and 35, average of 10 samples |
| UART | Simple serial link: one wire to send, one to receive | MH-Z19C CO2 sensor at 9600 baud, RX 16, TX 17 |
| RS485 + Modbus RTU | Long, noise-resistant cable; devices have addresses and registers | NPK probe (address 1, registers 0x1E–0x20) and PAR sensor (address 2), through a MAX485 chip, RX 26, TX 27, DE/RE 25 |
| USB serial | UART over a USB cable | ESP32 to Pi, 115200 baud |
| HTTP/HTTPS | Web request/response; HTTPS is encrypted | Desktop app to Pi dashboard |
| WebSocket | Keeps a connection open so the server can push data | Pi's browser dashboard (`/ws`), not used by the desktop app |
| GPIO digital output | A pin switched on or off | Exhaust fan relay on GPIO 33 (active LOW) |

### D4. The live API in detail (`live/client.py`)
1. **Sign in:** `POST /login` with `username` and `password` as a form. A redirect (HTTP 3xx) to anywhere except the login page means success, and the server gives a **session cookie**.
2. **Read:** `GET /api/sensors` with that cookie. The answer must be HTTP 200 and a JSON object, for example `{"airTemperature": 31.2, "humidity": 70.1, ...}`. The key names are the same as the CSV column names.
3. **Credentials:** read from environment variables `GREENHOUSE_USERNAME` / `GREENHOUSE_PASSWORD` or a local `.env` file (`live/credentials.py`). Never in code, config, database or logs (NFRQ-06). `.env` is in `.gitignore`.
4. **Error handling:**

| Situation | What the code does |
|---|---|
| Wrong password (redirect back to `/login`, or 200/401/403 on login) | `SignInRejected`; **not retried automatically** (NFRQ-08), status "Sign-in refused" |
| Session expired (sensor request redirected/refused/HTML) | Signs in again **once**, then gives up if still refused |
| HTTP 429 (too many attempts) | Waits before trying again |
| Timeout (5 s to connect, 10 s to answer) or no network | `LiveError` with a plain message ("Check that Tailscale is connected…"); retry |
| Repeated failures | Wait doubles after each failure, up to 60 s (`ui/live_feed.py`, `LONGEST_WAIT = 60`) |
| No answer for 3 intervals | Readings shown greyed as "old", never as live |
| A field missing, not a number, or impossible | Marked on the card; values are never filled in or changed |

5. **Why HTTPS + Tailscale is appropriate:** Tailscale creates a private encrypted network between the PC and the Pi, so the Pi does not need to be open on the public internet, and HTTPS adds encryption to the request itself. The app only reads; it never writes to the Pi (NFRQ-07).

### D5. The ESP32 JSON message
Every second, `src/json_manager.cpp` prints one line such as:
`{"timestamp": 123456, "soilTemp1": 30.5, "soilTemp2": 30.2, "airTemperature": 31.6, "humidity": 78.5, "ambientTemperature": ..., "objectTemperature": ..., "soilMoisture1": 1022, "soilMoisture2": 961, "co2": 735, "nitrogen": 8, "phosphorus": 12, "potassium": 24, "par": 0}`
(`timestamp` here is the ESP32's running time in milliseconds; the Pi replaces it with the real clock time when saving.) The Pi ignores any line that does not start with `{` (debug text) and any line that is not valid JSON.

---

## E. Comparison tables for decisions the panel is likely to ask about

> In the tables, "chosen because" is based on the code and the project notes (`docs/requirements_and_architecture.md`, report Section 4.2.1 and 6.1.1). Where the files do not record that an alternative was considered, it says **"not recorded as considered"**.

### E1. Desktop versus web
| | Desktop (chosen) | Web dashboard (old SRS plan) |
|---|---|---|
| Users | One | Many |
| Needs a server | No | Yes |
| Security work | Only the Pi sign-in | Accounts, roles, SSL, hosting |
| Decision record | Agreed with supervisor (report 4.2.1) | Planned in old SRS, then dropped |

### E2. Communication ESP32 → Pi
| | USB serial (chosen) | Wi-Fi / MQTT (old SRS idea) |
|---|---|---|
| Wiring | One USB cable | No cable |
| Reliability | Very stable, no network needed | Depends on Wi-Fi |
| Extra software | None | MQTT broker |
| Decision record | Implemented | Not implemented; reason not recorded |

### E3. Machine-learning libraries
| Need | Chosen | Alternatives | Note |
|---|---|---|---|
| Classical models | scikit-learn | XGBoost, LightGBM, statsmodels | Same `fit/predict` API for all; alternatives not recorded as considered |
| Deep models | PyTorch (optional) | TensorFlow/Keras | Optional so the app still works without it |

### E4. Model deployment
| Option | Used? | Explanation |
|---|---|---|
| Retrain inside the app each time ("Train and evaluate", about 1 minute) | **Yes, this is how the app works** | Results (not the models) are saved in SQLite |
| Load saved weight files at start-up | No | The app does not load weight files |
| Saved model files in `models/` | Created on 24 Oct 2026 during preparation, as evidence | Not used by the app; see Document 2 section G |
| Cloud/edge deployment on the Pi | No | Not implemented |

### E5. 3D rendering
See the table in C10.

---

## F. Viva question bank: tools and technologies

### 1. Basic questions

**Q1. Which programming languages did you use?**
Python for the desktop application and the Raspberry Pi logger, C++ (Arduino framework) for the ESP32 firmware, and a small amount of JavaScript for the 3D page.

**Q2. What is PySide6?**
It is the official Python version of Qt, a framework for building desktop windows. We used it for all six pages, the sidebar, the themes and the background threads.

**Q3. Where is your data stored?**
The recorded readings are CSV files (one per day) and JPEG photos. Things the app creates (photo measurements, camera labels, sowing date, forecast results) are in a local SQLite file, `app_data/twin.sqlite3`.

**Q4. What is an API? Give an example from your project.**
An API is an agreed way for one program to request data from another. Our app sends `GET /api/sensors` to the Pi dashboard and receives the current readings as JSON.

**Q5. What is JSON?**
A simple text format of names and values, like `{"co2": 735}`. Both the ESP32 and the Pi dashboard use it.

### 2. Understanding-based questions

**Q6. How does a reading travel from a sensor to your screen?**
The sensor is read by the ESP32 → the ESP32 prints a JSON line every second over USB → the Pi keeps the latest one and every 5 minutes saves it to a CSV with a photo → the CSV folders are copied to the PC and imported by the app. For live values, the app asks the Pi dashboard over HTTPS every 5 seconds.

**Q7. Why does the app need Tailscale?**
The Pi is on the greenhouse network. Tailscale gives the PC and the Pi a private, encrypted connection so the app can reach the Pi without exposing it to the public internet.

**Q8. Why are there two microcomputers (ESP32 and Pi)?**
They do different jobs. The ESP32 is good at reading many sensors with precise timing and has analogue inputs and several serial ports. The Pi is a Linux computer with a camera, storage and networking.

**Q9. What does Qt WebEngine do in your project?**
It is a browser built into the window. It shows our Three.js 3D page. Python tells the page which 3D file to show, and the page reports back when it is ready or if there is an error.

**Q10. What is the `twin://` address?**
A private address scheme registered by our app (`viewer/scheme.py`). It serves the 3D page and GLB files directly from disk inside the app, so there is no web server and no open network port.

### 3. Why-did-you-choose-this questions

**Q11. Why PySide6 and not Tkinter?**
Tkinter cannot embed a browser for the 3D view, and its tables and charts are limited. PySide6 gives background threads, a modern look and Qt WebEngine for 3D.

**Q12. Why SQLite and not Firebase?**
The application is single-user and offline. SQLite needs no server, account or internet. Firebase was listed in the old SRS but was not implemented.

**Q13. Why pyqtgraph and not Matplotlib?**
pyqtgraph is fast and interactive inside Qt (hover tooltips, moving cursors over thousands of points). Matplotlib is better for static figures; we used it only to create evidence images for the report, not inside the app.

**Q14. Why Three.js and not Unity?**
The plant model already existed in Blender. Exporting it to GLB and drawing it with Three.js inside the window keeps the app light, offline, and free of a game engine. It also works without a dedicated graphics card.

**Q15. Why USB serial between the ESP32 and the Pi instead of Wi-Fi?**
It is a direct and stable link that needs no network setup or broker. *Confirm with your team if you want to give a further reason; the files do not record one.*

### 4. Implementation-specific questions

**Q16. Show me where the credentials are handled.**
`src/buckwheat_twin/live/credentials.py` reads `GREENHOUSE_USERNAME` and `GREENHOUSE_PASSWORD` from the environment or the `.env` file. `live/client.py` keeps the password only in memory and its `__repr__` never prints it.

**Q17. What happens if the Pi is switched off?**
The request times out. The page shows "Reconnecting" with the reason, keeps the last readings greyed with their time, and retries with a waiting time that doubles up to one minute. The rest of the app keeps working with recorded data.

**Q18. What happens if the password is wrong?**
The client raises `SignInRejected`, the status becomes "Sign-in refused", and it does **not** retry automatically, so it never hammers the Pi with wrong passwords.

**Q19. Which ESP32 pins and protocols are used for each sensor?**
SHT45 and MLX90614 on I2C (GPIO 21/22); two DS18B20 on 1-Wire (GPIO 4); soil moisture on analogue GPIO 34/35; MH-Z19C on UART (16/17, 9600 baud); NPK and PAR on RS485 Modbus through a MAX485 (26/27, enable 25); fan relay on GPIO 33.

**Q20. Does the app control any hardware?**
No. The desktop application only reads. However, the **ESP32 firmware** itself switches an exhaust-fan relay: on at ≥ 25 °C or ≥ 70 % RH, off when ≤ 23 °C and ≤ 65 % RH (`relay_control.cpp`). The fan state is not recorded in the CSV. *Confirm before the evaluation whether a fan was actually connected during the September recording.*

**Q21. Can the application work without PyTorch?**
Yes. `deep_learning_available()` checks for it. Without PyTorch, five models are trained and a note says LSTM and GRU were skipped (FRQ-26).

### 5. Challenging follow-up questions

**Q22. Your SRS says Firebase, MQTT and Unity. Why are they not in the system?**
The old SRS was written before the design was finalised. After the supervisor agreed on a single-user desktop application, a cloud database, a message broker and a game engine were no longer needed. The final report's SRS (Chapter 4) describes the implemented system. Be honest that these were planned and not implemented.

**Q23. Is the Pi dashboard code that your app connects to in your project folder?**
Not in the inspected copy. `D:\Raspberry Pi code` has a FastAPI dashboard with a WebSocket and no `/login` or `/api/sensors`. *Confirm this before the evaluation and bring the current Pi code.*

**Q24. Your Pi config mentions `rpicam-still`, but the camera code uses Picamera2. Which one is used?**
The current `camera/camera.py` uses Picamera2. `CAMERA_COMMAND = "rpicam-still"` in `config.py` is left over from an earlier version (the report says an earlier version used rpicam-still).

**Q25. Is HTTPS really used, or only HTTP?**
The app's configured address starts with `https://` and the client handles certificate errors. The certificate and HTTPS serving on the Pi side are not in the inspected Pi code. *Confirm before the evaluation how HTTPS is provided on the Pi (for example by Tailscale).*

**Q26. What would you change to make this multi-user?**
Add a server with a shared database and user accounts (the SRS listed roles as "Later"). The data, ML and simulation packages could be reused because they do not depend on the interface.

**Q27. If PyInstaller packages Python, why is the folder so large when built with the dataset?**
The README says the copy with the dataset is about 3.3 GB, mostly the 2,422 photos, plus PyTorch and the 3D libraries.

---
*Cross-references:* models and the 3D twin in depth → Document 2. Page-by-page use → Document 4. Requirements, diagrams and tests → Document 5. Open questions → *Things to Confirm Before Evaluation*.
