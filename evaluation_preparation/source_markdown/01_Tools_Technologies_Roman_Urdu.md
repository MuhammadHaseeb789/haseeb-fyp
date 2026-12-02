# Document 1: Tools, Technologies, Libraries aur APIs

**Project:** AI-Based Digital Twin for Sustainable Crop Growth (desktop application ka naam *Buckwheat Digital Twin* hai)
**Yeh document kis liye hai:** taake aap project mein jo bhi technology asal mein use hui hai, usay asaan alfaaz mein samjha sakein, bata sakein ke kyun choose ki, aur doosre options kya thay.
**Kaise tayyar hua:** 25 October 2026 ko project folder `D:\haseeb-fyp`, ESP32 firmware `D:\Greenhouse_DigitalTwin` aur Raspberry Pi code `D:\Raspberry Pi code\GreenhouseDigitalTwin` ko khud check kiya gaya. Versions `requirements.txt`, `pyproject.toml` aur `platformio.ini` se liye gaye hain.

> **Imandari wala rule.** Kuch technologies (Firebase, MongoDB, MQTT, Unity) purani SRS (`docs/AI Based Digital Twin for Sustainable Crop Growth SRS DOC.pdf`) mein likhi hain, lekin **code mein kahin use nahi huin**. Evaluation mein yeh mat kahiye ga ke yeh system ka hissa hain. Agar koi pooche to section F mein jawab diya hua hai.

---

## A. Poora system ek nazar mein

Project mein teen programs hain, aur har program alag device par chalta hai.

```
 SENSORS ──wires──► ESP32 sensor node ──USB serial (JSON, har second)──► Raspberry Pi logger
 (SHT45, DS18B20 ×2,   C++ / Arduino / PlatformIO                        Python
  soil probes ×2,                                                         ├─ har 5 minute CSV row + photo save
  MH-Z19C, NPK, PAR)                                                      └─ dashboard (web server)
                                                                                   │
           recorded CSV files + photos (PC par copy)                       HTTPS, Tailscale ke zariye
                                  │                                                │
                                  ▼                                                ▼
                        ┌───────────────────── Windows desktop application ─────────────────────┐
                        │ Python 3.12, PySide6 (Qt), pandas, scikit-learn, PyTorch, SQLite      │
                        │ pyqtgraph charts, Qt WebEngine ke andar Three.js 3D view              │
                        └───────────────────────────────────────────────────────────────────────┘
```

---

## B. Poori technology list (sirf woh jo asal mein use hui)

### B1. Desktop application (`D:\haseeb-fyp`)

| Category | Technology (pinned version) | Kahan use hui |
|---|---|---|
| Language | Python 3.12 (README aur `pyproject.toml`: `requires-python >= 3.12`) | `src/buckwheat_twin/` ka saara code |
| Language (chhota hissa) | JavaScript (ES modules) | `src/buckwheat_twin/viewer/web/viewer.js`, yaani 3D page |
| Desktop UI framework | PySide6 6.12.0 (Python ke liye Qt 6) | `src/buckwheat_twin/ui/` (chhe pages, main window, themes) |
| Andar wala browser | Qt WebEngine (PySide6 ka hissa) | `viewer/bridge.py`, `viewer/scheme.py` 3D page chalate hain |
| Charts | pyqtgraph 0.14.0 | Growing Conditions, Forecasts, Scenario Lab, Data Integrity ke charts |
| Data handling | pandas 3.0.6, NumPy 2.5.3 | CSV parhna, clean karna, 15-minute averages, daily means, metrics |
| Machine learning | scikit-learn 1.9.1 | Ridge regression, random forest, boosted trees (`ml/models.py`) |
| Deep learning | PyTorch 2.14.1 (CPU) | LSTM aur GRU (`ml/models.py`). Optional hai, iske baghair bhi app chalti hai |
| Image processing | Pillow 12.3.0 | Photo ki brightness, green share aur camera position signature (`data/photos.py`) |
| Network client | requests 2.34.2 | Pi se live readings (`live/client.py`) |
| Database | SQLite (Python mein built-in, `sqlite3`) | `app_data/twin.sqlite3`, jo `data/store.py` banata hai |
| 3D engine | Three.js (`viewer/web/vendor/three` mein bundled; project notes ke mutabiq version 0.170, MIT licence) | GLB files se 30 plants wala bed draw karta hai |
| 3D file format | glTF 2.0 binary (`.glb`) | `assets/exported/<scenario>/state_XX.glb` |
| 3D modelling | Blender 5.2 (optional) | `assets/buckwheat_model.blend`, `assets/buckwheat_generator.py`, `scripts/export_plant_states.py` |
| Testing | pytest 9.1.1 | `tests/` (16 files, 129 tests) |
| Packaging | PyInstaller 6.21.0 | `scripts/build_app.py` se `BuckwheatTwin.exe` banta hai |
| Environment | conda environment `buckwheat-twin`, pip | README mein setup |
| Font | Inter (SIL Open Font Licence, saath bundled) | `ui/fonts/` |
| Networking | Tailscale (private network) | PC aur Pi ko jorne ke liye. Yeh Python library nahi hai |

### B2. ESP32 sensor node firmware (`D:\Greenhouse_DigitalTwin`)

| Cheez | Verified value (`platformio.ini`, `include/config.h`) |
|---|---|
| Board / framework | `esp32dev`, Arduino framework, platform `espressif32@6.9.0` |
| Build tool / IDE | PlatformIO (VS Code ke andar, `.vscode` folder mojood hai) |
| Language | C++ |
| Libraries | OneWire, DallasTemperature, Adafruit SHT4x, Adafruit Unified Sensor, Adafruit MLX90614, ModbusMaster, ArduinoJson 7 |
| Output | Har 1 second baad USB serial par 115200 baud par ek JSON line |

### B3. Raspberry Pi logger (`D:\Raspberry Pi code\GreenhouseDigitalTwin`)

| Cheez | Verified value |
|---|---|
| Language | Python |
| Serial link | pyserial (`serial`, `serial.tools.list_ports`). ESP32 ko uski CP210x USB description se dhoondta hai |
| Camera | Picamera2 library, still image 1920 × 1080, JPEG quality 95 (`camera/camera.py`, `config.py`) |
| Image save | Pillow |
| Storage | Har din ki ek `sensor_data.csv` `data/YYYY/MM/DD/` mein, photos `images/YYYY/MM/DD/` mein, aur `data/latest_data.json` |
| Check kiye gaye code mein dashboard | FastAPI app jo uvicorn ke zariye port 8000 par chalti hai, aur har second WebSocket (`/ws`) par browser ko readings bhejti hai (`dashboard/dashboard.py`). Folder mein ek purana Flask version bhi hai (`dashboard.py`, port 5000, `/latest`) |
| Threads | `threading` aur lock (`shared_data.py`): ek serial worker, ek logger worker |

> **Available project files se verify nahi hua:** desktop app Pi se `POST /login` aur `GET /api/sensors` ke zariye baat karti hai. Yeh dono endpoints check kiye gaye Pi folder mein **nahi hain** (wahan sirf `/`, `/static` aur `/ws` hain). Matlab Pi par koi naya dashboard chal raha hai jo `D:\Raspberry Pi code` mein nahi hai. Evaluation se pehle yeh confirm karein (*Things to Confirm* dekhein).

### B4. Woh technologies jo **use nahi huin** (lekin purane documents mein hain)

| Purani SRS/proposal mein | Code mein asal haqeeqat |
|---|---|
| Firebase / MongoDB / cloud storage | Use nahi hua. Data local hai: CSV files aur SQLite |
| MQTT broker | Use nahi hua. ESP32→Pi USB serial hai; Pi→PC HTTPS hai |
| Unity 3D / game engine | Use nahi hua. Qt WebEngine ke andar Three.js (jo WebGL use karta hai) |
| Soil pH aur EC sensors | Use nahi hue. `ph_sensor.cpp` khaali file hai; `config.h` mein pH ka pin define hai lekin usay koi nahi parhta |
| TCN model | Implement nahi hua. Deep models sirf LSTM aur GRU hain |

---

## C. Har important technology ki wazahat

Har ek ke liye: yeh kya hai, kahan use hui, kya kaam karti hai, kyun choose ki, alternatives, trade-offs, ek misaal, aur ek mumkinah sawal.

### C1. Python 3.12
- **Kya hai:** ek general programming language jo parhne mein asaan hai, aur data aur machine learning ke liye iski bohat saari libraries hain.
- **Kahan:** poori desktop application, Pi logger aur saare scripts.
- **Kaam:** data, models, charts aur window ko aapas mein jorna.
- **Kyun:** pandas, scikit-learn aur PyTorch sab Python mein hain, is liye data, ML aur UI ek hi language mein ho gaye. Pi logger bhi Python mein hai, to dono taraf ek hi language.
- **Alternatives:** C# (.NET), Java, C++ ya JavaScript/Electron.
- **Trade-off:** heavy loops mein Python, C++ se slow hai, lekin bhaari kaam (NumPy, scikit-learn, PyTorch, Qt) neeche compiled code mein hota hai, is liye yahan farq nahi parta.
- **Misaal:** Python ek office ka manager hai, aur asal tez kaam specialists (NumPy, Qt, PyTorch) karte hain.
- **Sawal: C# ya Java kyun nahi?** *Jawab:* Hamari ML libraries (scikit-learn, PyTorch) Python ki apni hain. Data, ML aur UI ek language mein hone se project simple raha aur ek hi tool (pytest) se test ho gaya.

### C2. PySide6 (Qt for Python) aur Qt WebEngine
- **Kya hai:** Qt ka official Python version. Qt desktop windows, buttons, tables aur threads banane ka professional framework hai. Qt WebEngine ek Chromium browser hai jo Qt window ke andar baith sakta hai.
- **Kahan:** `ui/main_window.py` (sidebar aur pages), har `*_page.py`, `ui/theme.py` (light/dark), `viewer/bridge.py` (3D view).
- **Kaam:** window banana, lambe kaam background threads (`QThread`, `QProcess`) mein chalana, aur 3D web page dikhana.
- **Kyun choose kiya:** (1) app modern desktop app jaisi lagti hai; (2) asal background threads milte hain, to training ya photo measurement ke dauran window hang nahi hoti (NFRQ-02); (3) WebEngine ki wajah se Three.js wala 3D page desktop window ke *andar* dikh jata hai, kisi web server ke baghair.
- **Alternatives:**

| Option | Kis cheez mein acha | Yahan kyun nahi |
|---|---|---|
| Tkinter | Python mein built-in, bohat simple | 3D ke liye andar browser nahi, purana look, tables/charts kamzor |
| PyQt6 | Wohi Qt features | Licence GPL/commercial hai; PySide6 official LGPL binding hai |
| Web app (Flask/React) | Har browser mein khulti hai, kai users | Server, login security, hosting chahiye; supervisor ne single-user desktop app par agree kiya tha |
| Electron | Web UI ko desktop app bana deta hai | ML ke liye JavaScript ya alag Python server chahiye; bohat bara size |

- **Misaal:** Qt ek tayyar ghar ka dhancha hai, aur WebEngine deewar par laga TV hai jo 3D bed dikhata hai.
- **Sawal: website ke bajaye desktop app kyun?** *Jawab:* System ek greenhouse aur ek user ke liye hai. Desktop app ko server, user database ya internet hosting nahi chahiye. Yeh supervisor ke saath tay hua tha aur report (Section 4.2.1) mein likha hai.

### C3. pandas aur NumPy
- **Kya hain:** NumPy numbers ki tez arrays sambhalta hai. pandas column names aur time index wali tables deta hai (Python ke andar Excel samjhein).
- **Kahan:** `data/importer.py` (readings ki table), `data/quality.py` (gaps, impossible values), `ml/dataset.py` (`resample("15min").mean()`, `shift` se lags, rolling mean), `simulation/recorded.py` (daily means).
- **Kyun:** "har 15 minute ka average", "1 ghanta pehle wali value" ya "har din ka mean" jaise kaam pandas mein ek line ke hain. Loops se khud karna lamba bhi hota aur ghalti ka khatra bhi.
- **Alternative:** sirf Python lists aur `csv` module (pehla raw read ab bhi isi se hota hai taake toot-phoot wali lines chhor sakein), ya Polars (naya aur tez, lekin scikit-learn ke saath kam common).
- **Misaal:** pandas aisa Excel hai jo program ho sakta hai aur har dafa bilkul same tareeqe se chalta hai.
- **Sawal: CSV ko pehle `csv` module se kyun parha, seedha `pandas.read_csv` se kyun nahi?** *Jawab:* 21 September wali file power cut ki wajah se aakhir mein 124 NUL bytes par khatam hoti hai. Raw bytes parh kar, NUL hata kar, line by line parse karne se ek kharab line ki wajah se poora din zaya nahi hota. Phir achi lines ko pandas mein convert karte hain.

### C4. pyqtgraph
- **Kya hai:** Qt par bani tez charting library.
- **Kahan:** saare interactive charts (sensor history, forecasts, scenario growth/health/stress).
- **Kyun:** hazaron points jaldi draw karta hai, hover tooltips aur chalta hua cursor deta hai, aur seedha Qt window mein fit hota hai. Report ki static images ke liye Matplotlib behtar hai, lekin interactive scrubbing ke liye slow hai.
- **Alternatives:** Matplotlib (static, slow interaction), Plotly (browser view chahiye), QtCharts (kam features).
- **Sawal: charts missing data ke upar line kyun nahi banate?** *Jawab:* `ui/session.py` ka function `with_breaks()` har us gap ke andar ek khaali (NaN) point daal deta hai jo 1.5 × 5 minute se lamba ho, aur pyqtgraph ko `connect="finite"` kaha gaya hai, is liye line gap par ruk jati hai.

### C5. scikit-learn
- **Kya hai:** classical machine learning ki standard Python library.
- **Kahan:** `ml/models.py`, `predict_tabular()`: `make_pipeline(StandardScaler(), Ridge(alpha=1.0))`, `RandomForestRegressor(n_estimators=300, min_samples_leaf=3, random_state=0)`, `HistGradientBoostingRegressor(random_state=0)`.
- **Kyun:** reliable hai, documentation achi hai, har model ka `fit/predict` interface ek jaisa hai, aur chhote tabular data par acha chalta hai (hamare paas taqreeban 700 training examples hain).
- **Alternatives:** XGBoost ya LightGBM (bohat strong boosted trees, lekin extra dependency; scikit-learn ka HistGradientBoosting usi family ka hai), statsmodels (ARIMA type models).
- **Sawal: XGBoost kyun nahi?** *Jawab:* scikit-learn ka histogram gradient boosting wohi idea hai (boosted decision trees) aur ek aur dependency se bacha leta hai. Sirf 11 training days ke saath accuracy ko library ka choice limit nahi kar raha.

### C6. PyTorch
- **Kya hai:** neural networks banane ki deep learning library.
- **Kahan:** `ml/models.py`, `fit_deep()`: ek `torch.nn.LSTM` ya `torch.nn.GRU` layer, 32 units, phir `torch.nn.Linear(32, 1)`; Adam optimiser aur mean squared error loss.
- **Kyun:** mashhoor hai, parhne mein asaan, CPU par chalti hai. Packaged app mein CPU version shamil hai, to "Train and evaluate" kisi bhi Windows PC par LSTM aur GRU train kar leta hai.
- **Alternatives:** TensorFlow/Keras (wohi salahiyat), ya deep learning bilkul na karna.
- **Khaas design:** yeh **optional** hai. `deep_learning_available()` check karta hai ke `torch` import ho raha hai ya nahi. Agar nahi, to app baqi paanch models train karti hai aur ek note dikhati hai (FRQ-26).
- **Sawal: GPU chahiye?** *Jawab:* Nahi. Networks bohat chhote hain (GRU mein 4,161 aur LSTM mein 5,537 parameters) aur CPU par seconds mein train ho jate hain.

### C7. Pillow
- **Kya hai:** Python ki standard image library.
- **Kahan:** `data/photos.py`: har photo ko chhote size mein kholta hai aur brightness naapta hai. Excess-green index `(2G − R − B)/(R + G + B) > 0.10` se green pixels ka hissa nikalta hai, aur ek chhota grey "signature" banata hai jisse pata chalta hai ke camera kab hila.
- **Kyun:** yeh measurements simple aur transparent hain; poori computer vision library (OpenCV) ki zaroorat nahi thi.
- **Alternative:** OpenCV (zyada taqatwar, bara), deep learning vision models (labelled images chahiye, jo hamare paas nahi).
- **Sawal: kya yeh computer vision AI hai?** *Jawab:* Nahi. Yeh simple, rule-based image measurement hai (brightness aur ek colour index). Hum yeh saaf bata dete hain.

### C8. SQLite
- **Kya hai:** ek chhota database jo ek hi file mein hota hai aur Python mein built-in hai.
- **Kahan:** `app_data/twin.sqlite3`, jo `data/store.py` banata hai. Aath tables: `meta` (maslan sowing date aur theme), `photo_analysis`, `camera_positions`, `forecast_runs`, `forecast_metrics`, `forecast_predictions`, `forward_runs`, `forward_values`.
- **Kaam:** sirf woh cheezein save karta hai jo application *khud banati* hai: photo measurements, camera labels, sowing date, forecast results. Recorded sensor values CSV files mein hi rehti hain (yahi asal source hai).
- **Kyun:** koi server install nahi karna parta, ek file hai, aur ek user ke liye kaafi hai.

| Storage option | Kyun nahi liya |
|---|---|
| Firebase / cloud database | Internet, account aur security rules chahiye; app offline aur single-user hai |
| MySQL / PostgreSQL | Database server install karke chalana parta |
| Sirf CSV files | Ek record (maslan camera label) ko safely update karna mushkil |

- **Sawal: sensor readings bhi database mein kyun nahi daalin?** *Jawab:* CSV files asal saboot hain aur kabhi modify nahi hotin (NFRQ-09). Unhein hi akela source rakhne se do copies nahi banti jo aapas mein mukhtalif ho sakti hon.

### C9. requests (HTTP client)
- **Kya hai:** web requests bhejne ki standard Python library.
- **Kahan:** `live/client.py`, class `GreenhouseClient`.
- **Kaam:** form ke saath `POST /login` karke sign in karti hai, session cookie rakhti hai, phir baar baar `GET /api/sensors` se JSON mangwati hai.
- **Kyun:** simple aur reliable hai; cookies, timeouts aur HTTPS certificates khud sambhal leti hai.
- Errors kaise sambhale jate hain, yeh section D mein hai.

### C10. Three.js, glTF/GLB aur Blender
- **Kya hain:** Blender 3D modelling software hai. Project ki Blender file ke andar ek generator script hai jo 30 plants wala buckwheat bed banata hai. glTF 2.0 (`.glb`) 3D models ka compact format hai, samjhein "3D ka JPEG". Three.js ek JavaScript library hai jo web page mein WebGL (graphics card) ke zariye 3D draw karti hai.
- **Kahan:** `scripts/export_plant_states.py` Blender ko background mein chalata hai aur har growth state ki ek GLB file aur `manifest.json` likhta hai. `viewer/web/viewer.js` inhein `GLTFLoader` se load karta hai, aur `OrbitControls` se user ghuma sakta hai.
- **Kyun:** bed ka model pehle se Blender mein bana hua tha. Ek dafa export karne se **app chalate waqt Blender ki zaroorat nahi rehti**. Three.js, Qt WebEngine ke andar NVIDIA GPU ke baghair bhi chalta hai aur zaroorat pare to software rendering par aa jata hai.
- **Private address scheme:** `viewer/scheme.py` ek `twin://` scheme register karta hai. `twin://app/viewer.html` page deta hai aur `twin://library/<scenario>/state_04.glb` 3D files deta hai. Na web server, na koi network port.

| 3D option | Trade-off |
|---|---|
| Unity / Unreal | Bohat taqatwar, lekin bhaari, alag runtime, Python window mein embed karna mushkil |
| Blender live chalana | Bilkul exact, lekin Blender install hona chahiye aur slow hai (har frame par seconds) |
| VTK / PyOpenGL | Mumkin hai, lekin plant model dobara likhna parta |
| **Three.js + pehle se exported GLB (choose kiya)** | Halka, offline, purana model dobara use hota hai. Limitation: sirf pehle se bani states exact dikhti hain |

- **Sawal: kya 3D model real-time hai?** *Jawab:* View real time mein interactive hai (ghumana, zoom). Plant ki *shakal* pehle se bani growth states se aati hai, jinhein rule-based simulation chunti hai. Yeh live sensor readings se nahi chalti. Document 2, section E dekhein.

### C11. pytest
- `tests/` ke 129 automated tests chalata hai. Interface tests Qt ko offscreen chalate hain, aur asal browser aur asal Pi ki jagah stand-ins (nakli versions) lagate hain. Tafseel Document 5 mein hai.

### C12. PyInstaller
- Python application ko ek Windows folder bana deta hai jismein `BuckwheatTwin.exe` hota hai, aur yeh Python ke baghair chalta hai (`scripts/build_app.py`). Ismein `--self-check` option bhi hai.

### C13. ESP32, Arduino framework aur PlatformIO
- **Kya hain:** ESP32 ek sasta microcontroller hai jismein Wi-Fi, bohat saare input pins aur kai serial ports hain. Arduino framework `analogRead()` jaise simple functions deta hai. PlatformIO build aur upload tool hai jo library versions pin kar deta hai.
- **Kahan:** `D:\Greenhouse_DigitalTwin\src\main.cpp` aur sensor files.
- **Kaam:** har sensor ko uske apne timer par parhta hai (non-blocking `millis()` loop) aur har second ek JSON line print karta hai.
- **Kyun:** ESP32 mein itne serial ports hain ke CO2 sensor (UART) aur RS485 bus ek saath chal sakein, aur soil probes ke liye analogue pins bhi hain. Raspberry Pi par seedha yeh karne ke liye extra converter hardware lagta, aur fixed timing microcontroller zyada reliable tareeqe se sambhalta hai.
- **Alternatives:** Arduino Uno (kam serial ports aur kam memory), sensors ko seedha Raspberry Pi GPIO par parhna (Pi mein analogue inputs nahi hain).

### C14. Raspberry Pi aur Picamera2
- **Kaam:** ESP32 ka JSON leta hai, asal ghari ka time lagata hai, har 5 minute photo kheenchta hai, CSV files likhta hai, aur dashboard chalata hai.
- **Kyun:** chhota Linux computer hai jismein camera connector, hazaron photos ke liye storage aur network access hai.
- Report kehti hai ke camera library ka log Raspberry Pi 5 (BCM2712) aur Camera Module 3 sensor (IMX708) batata hai. *Is preparation mein yeh log dobara check nahi kiya gaya.*

---

## D. APIs aur communication

### D1. API kya hota hai
**API (Application Programming Interface)** ek tay shuda tareeqa hai jisse ek program doosre program se kuch maangta hai. Misaal: desktop app Pi se *poochti* hai "apni latest readings do", aur Pi tay shuda format (JSON) mein *jawab* deta hai.

### D2. Saare communication links jo asal mein mojood hain

| # | Kahan se → Kahan | Tareeqa | Data | Kitni dafa |
|---|---|---|---|---|
| 1 | Sensors → ESP32 | I2C, 1-Wire, analogue, UART, RS485/Modbus | Raw sensor values | Har sensor 1–5 s |
| 2 | ESP32 → Raspberry Pi | USB serial (CP210x bridge), 115200 baud | 13 fields wali ek JSON line | Har 1 s |
| 3 | Pi → apni disk | Files likhna | CSV row + JPEG photo + `latest_data.json` | Har 300 s |
| 4 | Pi → PC (recorded data) | Folders PC par copy | Har din ki CSV files aur photos | Haath se copy |
| 5 | Pi dashboard → desktop app | Tailscale par HTTPS, `POST /login`, `GET /api/sensors` | JSON readings | Default har 5 s (2–600 s) |
| 6 | Python ↔ 3D page | Qt WebEngine: Python `window.twin.show(...)` call karta hai; page `TWIN:` se shuru hone wali console lines se jawab deta hai | Kaunsi GLB dikhani hai; "ready"/"shown"/"error" | Jab zaroorat ho |
| 7 | App → Blender (optional) | `QProcess` job file ke saath `blender.exe --background` chalata hai | Scenario conditions; wapas GLB files | Request par |

### D3. Protocols asaan alfaaz mein

| Protocol | Asaan matlab | Kis liye (`config.h` mein verified) |
|---|---|---|
| I2C | Do taaren (data + clock) jo kai sensors share karte hain; har sensor ka apna address | SHT45 air temp/humidity aur MLX90614 infrared, SDA GPIO 21, SCL GPIO 22 |
| 1-Wire | Ek data taar par kai sensors; har ek ki unique ID | Do DS18B20 soil temperature probes, GPIO 4 |
| Analogue input (ADC) | Pin voltage ko number ki tarah parhta hai (12-bit, 0–4095) | Do soil moisture probes, GPIO 34 aur 35, 10 samples ka average |
| UART | Simple serial link: ek taar bhejne ki, ek lene ki | MH-Z19C CO2 sensor, 9600 baud, RX 16, TX 17 |
| RS485 + Modbus RTU | Lambi aur noise se bachi hui cable; devices ke address aur registers | NPK probe (address 1, registers 0x1E–0x20) aur PAR sensor (address 2), MAX485 chip ke zariye, RX 26, TX 27, DE/RE 25 |
| USB serial | USB cable par UART | ESP32 se Pi, 115200 baud |
| HTTP/HTTPS | Web request aur response; HTTPS encrypted hota hai | Desktop app se Pi dashboard |
| WebSocket | Connection khula rehta hai taake server khud data bhej sake | Pi ka browser dashboard (`/ws`); desktop app isay use nahi karti |
| GPIO digital output | Pin on ya off | Exhaust fan relay, GPIO 33 (active LOW) |

### D4. Live API tafseel se (`live/client.py`)
1. **Sign in:** `POST /login`, form mein `username` aur `password`. Agar redirect (HTTP 3xx) login page ke ilawa kahin aur jaye to sign in kamyab, aur server ek **session cookie** de deta hai.
2. **Readings:** usi cookie ke saath `GET /api/sensors`. Jawab HTTP 200 aur ek JSON object hona chahiye, maslan `{"airTemperature": 31.2, "humidity": 70.1, ...}`. Key names wohi hain jo CSV columns ke hain.
3. **Credentials:** environment variables `GREENHOUSE_USERNAME` / `GREENHOUSE_PASSWORD` ya local `.env` file se parhe jate hain (`live/credentials.py`). Code, config, database ya logs mein kabhi nahi (NFRQ-06). `.env` file `.gitignore` mein hai.
4. **Errors kaise sambhalte hain:**

| Halat | Code kya karta hai |
|---|---|
| Ghalat password (wapas `/login` par redirect, ya login par 200/401/403) | `SignInRejected`; **khud se dobara try nahi karta** (NFRQ-08), status "Sign-in refused" |
| Session expire (sensor request par redirect/refusal/HTML) | **Sirf ek dafa** dobara sign in, agar phir bhi mana ho to ruk jata hai |
| HTTP 429 (bohat zyada koshishen) | Thora intezar karke phir try |
| Timeout (connect ke liye 5 s, jawab ke liye 10 s) ya network nahi | `LiveError` aur saaf message ("Check that Tailscale is connected…"); phir retry |
| Baar baar fail | Har failure ke baad intezar double, zyada se zyada 60 s (`ui/live_feed.py`, `LONGEST_WAIT = 60`) |
| 3 intervals tak koi jawab nahi | Readings grey ho kar "purani" dikhti hain, kabhi live nahi |
| Koi field missing, number nahi, ya impossible | Card par mark hoti hai; values kabhi bhari ya badli nahi jatin |

5. **HTTPS + Tailscale kyun theek hai:** Tailscale PC aur Pi ke beech private encrypted network bana deta hai, is liye Pi ko public internet par kholna nahi parta, aur HTTPS request ko bhi encrypt karta hai. App sirf parhti hai, Pi par kabhi kuch likhti nahi (NFRQ-07).

### D5. ESP32 ka JSON message
Har second `src/json_manager.cpp` aisi ek line print karta hai (values sirf misaal ke liye):
`{"timestamp": 123456, "soilTemp1": 30.5, "soilTemp2": 30.2, "airTemperature": 31.6, "humidity": 78.5, "ambientTemperature": ..., "objectTemperature": ..., "soilMoisture1": 1022, "soilMoisture2": 961, "co2": 735, "nitrogen": 8, "phosphorus": 12, "potassium": 24, "par": 0}`
(Yahan `timestamp` ESP32 ka milliseconds mein running time hai; save karte waqt Pi isay asal clock time se badal deta hai.) Jo line `{` se shuru na ho (debug text) ya valid JSON na ho, Pi usay chhor deta hai.

---

## E. Faislon ke comparison tables (jin par panel sawal kar sakta hai)

> In tables mein "kyun choose kiya" code aur project notes (`docs/requirements_and_architecture.md`, report Sections 4.2.1 aur 6.1.1) par mabni hai. Jahan files mein yeh record nahi ke koi alternative socha gaya tha, wahan **"consider kiya gaya, iska record nahi"** likha hai.

### E1. Desktop ya web
| | Desktop (choose kiya) | Web dashboard (purani SRS ka plan) |
|---|---|---|
| Users | Ek | Kai |
| Server chahiye | Nahi | Haan |
| Security ka kaam | Sirf Pi ka sign-in | Accounts, roles, SSL, hosting |
| Faisle ka record | Supervisor ke saath tay (report 4.2.1) | Purani SRS mein plan, phir chhor diya |

### E2. ESP32 → Pi communication
| | USB serial (choose kiya) | Wi-Fi / MQTT (purani SRS ka idea) |
|---|---|---|
| Wiring | Ek USB cable | Cable nahi |
| Reliability | Bohat stable, network ki zaroorat nahi | Wi-Fi par depend |
| Extra software | Kuch nahi | MQTT broker |
| Faisle ka record | Implement hua | Implement nahi hua; wajah record nahi |

### E3. Machine learning libraries
| Zaroorat | Choose kiya | Alternatives | Note |
|---|---|---|---|
| Classical models | scikit-learn | XGBoost, LightGBM, statsmodels | Sab ka `fit/predict` API ek jaisa; alternatives consider kiye gaye, iska record nahi |
| Deep models | PyTorch (optional) | TensorFlow/Keras | Optional hai taake iske baghair bhi app chale |

### E4. Model deployment
| Option | Use hua? | Wazahat |
|---|---|---|
| Har dafa app ke andar dobara train ("Train and evaluate", taqreeban 1 minute) | **Haan, app aise hi kaam karti hai** | Results (models nahi) SQLite mein save hote hain |
| Start par saved weight files load karna | Nahi | App weight files load nahi karti |
| `models/` mein saved model files | 24 Oct 2026 ko preparation ke dauran saboot ke taur par banayi gayin | App inhein use nahi karti; Document 2 section G dekhein |
| Pi par cloud/edge deployment | Nahi | Implement nahi hua |

### E5. 3D rendering
C10 wali table dekhein.

---

## F. Viva sawal o jawab: tools aur technologies

### 1. Basic sawal

**S1. Aap ne kaunsi programming languages use kin?**
Desktop application aur Raspberry Pi logger ke liye Python, ESP32 firmware ke liye C++ (Arduino framework), aur 3D page ke liye thori si JavaScript.

**S2. PySide6 kya hai?**
Yeh Qt ka official Python version hai, desktop windows banane ka framework. Hum ne isay chhe pages, sidebar, themes aur background threads ke liye use kiya.

**S3. Aap ka data kahan store hota hai?**
Recorded readings CSV files hain (har din ki ek) aur JPEG photos. Jo cheezein app khud banati hai (photo measurements, camera labels, sowing date, forecast results) woh local SQLite file `app_data/twin.sqlite3` mein hain.

**S4. API kya hai? Apne project se misaal dein.**
API ek tay shuda tareeqa hai jisse ek program doosre se data maangta hai. Hamari app Pi dashboard ko `GET /api/sensors` bhejti hai aur current readings JSON mein wapas aati hain.

**S5. JSON kya hai?**
Names aur values ka simple text format, jaise `{"co2": 735}`. ESP32 aur Pi dashboard dono yeh use karte hain.

### 2. Samajh wale sawal

**S6. Ek reading sensor se screen tak kaise pohanchti hai?**
ESP32 sensor parhta hai → har second USB par JSON line bhejta hai → Pi latest reading rakhta hai aur har 5 minute photo ke saath CSV mein save karta hai → CSV folders PC par copy hote hain aur app import karti hai. Live values ke liye app har 5 second HTTPS par Pi dashboard se poochti hai.

**S7. App ko Tailscale kyun chahiye?**
Pi greenhouse ke network par hai. Tailscale PC aur Pi ko private, encrypted connection deta hai, taake app Pi tak pohanch sake aur Pi ko public internet par na kholna pare.

**S8. Do chhote computers (ESP32 aur Pi) kyun hain?**
Dono ke kaam alag hain. ESP32 bohat saare sensors theek timing se parhne mein acha hai, aur ismein analogue inputs aur kai serial ports hain. Pi Linux computer hai jismein camera, storage aur networking hai.

**S9. Aap ke project mein Qt WebEngine kya karta hai?**
Yeh window ke andar bana browser hai. Hamara Three.js wala 3D page dikhata hai. Python page ko batata hai kaunsi 3D file dikhani hai, aur page wapas batata hai ke ready hai ya koi error aaya.

**S10. `twin://` address kya hai?**
Hamari app ka register kiya hua private address scheme (`viewer/scheme.py`). Yeh 3D page aur GLB files seedha disk se app ke andar deta hai, is liye na web server hai na koi khula network port.

### 3. "Yeh kyun choose kiya?" wale sawal

**S11. Tkinter ke bajaye PySide6 kyun?**
Tkinter 3D view ke liye browser embed nahi kar sakta, aur iski tables aur charts mehdood hain. PySide6 background threads, modern look aur 3D ke liye Qt WebEngine deta hai.

**S12. Firebase ke bajaye SQLite kyun?**
Application single-user aur offline hai. SQLite ko server, account ya internet nahi chahiye. Firebase purani SRS mein tha lekin implement nahi hua.

**S13. Matplotlib ke bajaye pyqtgraph kyun?**
pyqtgraph Qt ke andar tez aur interactive hai (hover tooltips, hazaron points par chalta cursor). Matplotlib static figures ke liye behtar hai. Hum ne isay sirf report ke evidence images ke liye use kiya, app ke andar nahi.

**S14. Unity ke bajaye Three.js kyun?**
Plant model pehle se Blender mein tha. Usay GLB mein export karke window ke andar Three.js se draw karne se app halki rehti hai, offline chalti hai, aur game engine ki zaroorat nahi parti. Yeh dedicated graphics card ke baghair bhi chalti hai.

**S15. ESP32 aur Pi ke beech Wi-Fi ke bajaye USB serial kyun?**
Yeh seedha aur stable link hai jismein network setup ya broker ki zaroorat nahi. *Agar aur wajah batani hai to team se confirm karein; files mein record nahi.*

### 4. Implementation ke sawal

**S16. Dikhaiye credentials kahan sambhale jate hain.**
`src/buckwheat_twin/live/credentials.py` environment ya `.env` file se `GREENHOUSE_USERNAME` aur `GREENHOUSE_PASSWORD` parhta hai. `live/client.py` password sirf memory mein rakhta hai aur uska `__repr__` password kabhi print nahi karta.

**S17. Agar Pi band ho jaye to kya hota hai?**
Request timeout ho jati hai. Page wajah ke saath "Reconnecting" dikhata hai, aakhri readings unke time ke saath grey kar deta hai, aur phir try karta hai. Har dafa intezar double hota hai, zyada se zyada ek minute. Baqi app recorded data par chalti rehti hai.

**S18. Agar password ghalat ho to?**
Client `SignInRejected` deta hai, status "Sign-in refused" ho jata hai, aur yeh khud se dobara try **nahi** karta, taake ghalat password se Pi ko baar baar tang na kare.

**S19. Har sensor ke liye ESP32 ke kaunse pins aur protocols hain?**
SHT45 aur MLX90614 I2C par (GPIO 21/22); do DS18B20 1-Wire par (GPIO 4); soil moisture analogue GPIO 34/35 par; MH-Z19C UART par (16/17, 9600 baud); NPK aur PAR RS485 Modbus par MAX485 ke zariye (26/27, enable 25); fan relay GPIO 33 par.

**S20. Kya app koi hardware control karti hai?**
Nahi, desktop application sirf parhti hai. Lekin **ESP32 firmware** khud ek exhaust fan relay chalata hai: ≥ 25 °C ya ≥ 70 % RH par on, aur ≤ 23 °C aur ≤ 65 % RH par off (`relay_control.cpp`). Fan ki halat CSV mein record nahi hoti. *Evaluation se pehle confirm karein ke September recording ke dauran asal mein fan laga hua tha ya nahi.*

**S21. Kya application PyTorch ke baghair kaam karti hai?**
Haan. `deep_learning_available()` check karta hai. PyTorch na ho to paanch models train hote hain aur note aata hai ke LSTM aur GRU skip hue (FRQ-26).

### 5. Mushkil follow-up sawal

**S22. Aap ki SRS mein Firebase, MQTT aur Unity likha hai. Yeh system mein kyun nahi?**
Purani SRS design final hone se pehle likhi gayi thi. Jab supervisor ke saath single-user desktop application tay hui, to cloud database, message broker aur game engine ki zaroorat nahi rahi. Final report ki SRS (Chapter 4) implement hue system ko describe karti hai. Imandari se bataiye ke yeh plan thay, implement nahi hue.

**S23. Jis Pi dashboard se app connect hoti hai, kya uska code aap ke project folder mein hai?**
Check ki gayi copy mein nahi. `D:\Raspberry Pi code` mein FastAPI dashboard WebSocket ke saath hai, aur `/login` ya `/api/sensors` nahi. *Evaluation se pehle confirm karein aur Pi ka current code saath layein.*

**S24. Pi ke config mein `rpicam-still` likha hai, lekin camera code Picamera2 use karta hai. Asal mein kaunsa?**
Current `camera/camera.py` Picamera2 use karta hai. `config.py` ka `CAMERA_COMMAND = "rpicam-still"` purane version ka bacha hua hai (report bhi kehti hai ke pehle version mein rpicam-still tha).

**S25. Kya asal mein HTTPS use hota hai ya sirf HTTP?**
App ka configured address `https://` se shuru hota hai aur client certificate errors sambhalta hai. Pi ki taraf certificate aur HTTPS serving check kiye gaye Pi code mein nahi hai. *Evaluation se pehle confirm karein ke Pi par HTTPS kaise diya ja raha hai (maslan Tailscale ke zariye).*

**S26. Isay multi-user banane ke liye kya badlenge?**
Shared database aur user accounts ke saath ek server (SRS mein roles "Later" ke taur par likhe thay). Data, ML aur simulation packages dobara use ho sakte hain kyunke woh interface par depend nahi karte.

**S27. Agar PyInstaller Python pack kar deta hai, to dataset ke saath folder itna bara kyun hai?**
README kehti hai ke dataset wali copy taqreeban 3.3 GB ki hai, zyada tar 2,422 photos ki wajah se, phir PyTorch aur 3D libraries.

---
*Cross-references:* models aur 3D twin tafseel se → Document 2. Page by page istemaal → Document 4. Requirements, diagrams aur tests → Document 5. Khule sawal → *Things to Confirm Before Evaluation*.
