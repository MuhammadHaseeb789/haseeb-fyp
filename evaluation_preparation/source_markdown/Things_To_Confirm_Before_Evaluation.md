# Things to Confirm Before Evaluation

This list holds only what could **not** be verified from the project files, what is missing or inconsistent, and claims to settle before the panel asks. Everything else in the ten documents was checked against the code, the dataset, the database or the report on 25 October 2026.

## 1. Must check on your own laptop (about 15 minutes)

| # | Item | Why | How to settle it |
|---|---|---|---|
| 1 | **Page name: "Forecasts" or "Climate Outlook"** | Current source code says *Forecasts*; README, user guide and the packaged build in the report's screenshot say *Climate Outlook* | Open the build you will demo and use its label |
| 2 | **Run the full test suite** | The 129 tests were run in a cloud copy: 127 passed, 2 skipped (no PyTorch, no 3D library files there) | `python -m pytest` in `D:\haseeb-fyp`; expect 129 passed |
| 3 | **Saved model files load on your laptop** | `models\` was created on 24 Oct in the cloud environment; not yet run on Windows | `python models\load_example.py` (expect MAE 1.14 °C and 2.97 % RH) |
| 4 | **Which sowing date the demo build uses** | Project database has 4 Sep 2026 (September bed); the report's live screenshot shows a new bed sown 5 Oct 2026 | Check the Buckwheat crop card on Live Monitoring |
| 5 | **Forecasts already trained in the demo build** | Retraining during the demo takes about a minute and overwrites the stored 16 Oct run | Open Forecasts before the evaluation; do not retrain unless asked |
| 6 | **Tailscale and Pi reachable from the evaluation room** | Live Monitoring needs both | Test once on the day; keep report Figure 21 as a fallback |

## 2. Raspberry Pi and hardware facts not in the inspected files

| # | Item | What the files show |
|---|---|---|
| 7 | **Pi dashboard code with `/login` and `/api/sensors`** | `D:\Raspberry Pi code` has a FastAPI dashboard with only `/`, `/static` and a WebSocket `/ws` (port 8000), plus an old Flask `/latest` (port 5000). The endpoints the desktop app uses are not there. Bring the current Pi code |
| 8 | **How HTTPS is provided on the Pi** | The app uses an `https://` address, but no certificate or HTTPS setup exists in the inspected Pi code (possibly Tailscale serve; unverified) |
| 9 | **Raspberry Pi model and camera** | The report says the camera log shows a Raspberry Pi 5 (BCM2712) and IMX708 (Camera Module 3); this log was not re-checked |
| 10 | **Exhaust fan relay** | The ESP32 firmware switches a relay (on at ≥ 25 °C or ≥ 70 % RH, off at ≤ 23 °C and ≤ 65 %). Was a fan connected during the September run? Its state is not logged, but it would affect the recorded climate |
| 11 | **Stale readings if the ESP32 stops** | `logger_worker.py` keeps saving the last reading it received with a new timestamp; check whether any repeated values exist in the CSVs and be ready to discuss |
| 12 | **Pi `config.py` says `rpicam-still`** but the camera code uses Picamera2 | Leftover from an earlier version; know this if asked |
| 13 | **Power supply and wiring schematic** | Not in the files; no circuit diagram exists |

## 3. Results quoted from the project computer only (not re-measured)

| # | Claim | Source |
|---|---|---|
| 14 | 3D state draw time 38–73 ms (NFRQ-01, TC-08) | Report |
| 15 | Blender exact build 8–10 s for 20 frames (TC-12) | Report (user guide says 20–40 s; know both) |
| 16 | Packaged build and `--self-check` passed (TC-14) | Report |
| 17 | Live screenshot 21 Oct 2026 21:31:48, 11 channels, Connected (TC-06) | Report figure |
| 18 | LSTM/GRU figures in the report | Stored 16 Oct run; reproduced exactly when saved on 24 Oct, but deep-learning results can vary slightly between computers |
| 19 | Boosted trees CO2 1 h | Stored 20.23 ppm; 19.82 ppm when retrained elsewhere. Quote the stored value |

## 4. Requirements or plans that are incomplete

| # | Item | Status |
|---|---|---|
| 20 | NFRQ-13: usable on smaller screens | No recorded test |
| 21 | Alerts for recorded readings (project notes R6; old SRS REQ-4 alarm) | Only optional live watch ranges, none configured |
| 22 | Manual observations: stage, height, notes (R8) | Not implemented |
| 23 | Login with roles (R14) | Not implemented (single user) |
| 24 | Growth prediction from measured plants (R12) | Not possible yet: no plant measurements |
| 25 | pH and EC sensing | No sensor; `ph_sensor.cpp` is empty |
| 26 | TCN model from the proposal | Not implemented |
| 27 | Firebase, MongoDB, MQTT, Unity in the old SRS | Not implemented; be ready to explain the change |
| 28 | Old SRS errors: "REQ-4" used twice; section 5.5 says government agencies will approve models | The project notes say these need correcting in the final report |
| 29 | Soil moisture calibration | Raw counts only; dry and wet calibration readings needed |

## 5. Model and simulation statements to phrase carefully

| # | Topic | Safe wording |
|---|---|---|
| 30 | Train/test percentages | "Split by date at 23 September; about 80 % training and 20 % testing (717 vs 183 at 1 h)." The code sets a date, not a percentage |
| 31 | R² | Calculated for the evidence files from stored predictions; the app itself stores MAE, RMSE and skill |
| 32 | Plant model parameters | All assumptions from the Blender generator, unsourced except that 25 °C roughly matches the literature optimum [4] |
| 33 | "Low light" and "heat" stress in the recorded scenario | The rules' judgement against assumed optima; not a measurement of the real plants |
| 34 | Generator optimum light | Baseline 700 µmol/m²/s, but the envelope optimum is 750; small inconsistency in the generator |
| 35 | Digital twin claim | Decision-support twin; not fully synchronised (live readings do not drive the 3D bed; plant state is simulated) |
| 36 | Saved weights | The app retrains in memory; files in `models\` are evidence created on 24 Oct 2026 and are not loaded by the app |
| 37 | Generalisation | Untested beyond one bed, one greenhouse and 3 test days |

## 6. Dates and numbers to double-check before quoting
- Gantt chart dates and week numbers (Figure 1).
- The new collection run (sown 5 Oct 2026): any new data or results you plan to mention are not in these documents.

---
### Roman Urdu mein khulasa
Evaluation se pehle: (1) demo build mein page ka naam dekh lein (Forecasts ya Climate Outlook); (2) laptop par `python -m pytest` aur `python models\load_example.py` chala lein; (3) sowing date aur Tailscale/Pi ka connection check karein; (4) Pi ka woh code saath layein jis mein `/login` aur `/api/sensors` hain; (5) confirm karein ke September mein exhaust fan laga hua tha ya nahi; (6) plant model ko "validated" na kahein, aur 3D bed ko "live sensors se chalta" na kahein.
