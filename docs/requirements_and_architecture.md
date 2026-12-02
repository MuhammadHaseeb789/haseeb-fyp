# Requirements and Architecture

AI-Based Digital Twin for Sustainable Crop Growth (buckwheat)
Written 10 October 2026, after inspecting the project documents, the dataset
and the Blender model. Updated as the project develops.

## 1. What is being built

A Windows desktop application that:

1. loads the recorded greenhouse sensor readings and photographs,
2. shows their history, quality problems and gaps,
3. displays the buckwheat bed in an interactive 3D view inside the application,
4. lets the user try hypothetical environmental conditions and see a
   simulated plant response,
5. forecasts sensor values with machine-learning models that are evaluated on
   held-out data.

The internal milestone (about one week away) uses the September 2026 dataset.
The external evaluation will use the new collection run, which is being
recorded now.

## 2. What the inspection found

### Sensor data (12 to 28 September 2026)

| Fact | Value |
|---|---|
| Files | 16 daily `sensor_data.csv` files, identical header |
| Valid readings | 3,116, one every 5 minutes when logging |
| Coverage | 68.6% of five-minute slots |
| Gaps | 11, the longest 43.4 hours (26 to 28 September) |
| Damaged file | 21 September ends in 124 NUL bytes (power cut) |
| Impossible readings | 6 light readings on 20 September (3,309 to 54,519) |
| Missing values | Soil temperature probe 2, all 37 rows on 26 September |

Points that shape the design:

- `nitrogen`, `phosphorus` and `potassium` move in a fixed ratio (correlation
  above 0.995). The probe provides one signal, not three.
- Soil moisture is uncalibrated raw counts. Lower means wetter and 0 means
  saturated, so zeros are valid readings.
- Air temperature exceeds 50 °C in 388 readings. The sensor sits inside the
  polycarbonate greenhouse, so these are kept as recorded.
- Soil pH and soil EC, listed in the SRS, are not measured. CO2 and NPK, not
  listed in the SRS, are.
- No watering or feeding record exists.

### Photographs

| Fact | Value |
|---|---|
| Usable photos | 2,422 JPEG, all 1920 × 1080 |
| Sensor rows without a photo | 694 |
| Black night frames | 639 |
| Frames showing only the greenhouse wall | about 94 |
| Camera positions | at least 8 over 16 days |

- The photo series splits into 16 camera positions (found automatically and
  stored with any manual labels); position 11 shows only the greenhouse wall.
- Several folders stop at about 250 photos while the sensor file has 288
  rows. Something in logging or copying limits the count. The new run must be
  checked for this.
- Because the camera moved, plant size in pixels cannot be compared across
  the whole period. A green-pixel index does rise steadily within a fixed
  view, so the method works when the camera stays still.
- No plant heights or leaf counts were recorded.

### 3D model

- `assets/buckwheat_model.blend` was produced by a generator script stored
  inside it, now extracted to `assets/buckwheat_generator.py`.
- The generator builds a bed of 30 plants in 16 growth states across a 50-day
  life, and can apply stress scenarios that change geometry and colour.
- The saved `.blend` holds the `COMBINED_STRESS` scenario, not a healthy bed.
- The generator runs headless in Blender 5.2 in a few seconds. Each state
  exports to a GLB file (16 states and soil are 45 MB for the healthy
  scenario) and renders in a browser engine without a dedicated GPU.

## 3. Changes from the proposal and SRS

| Topic | Proposal / SRS | This project | Reason |
|---|---|---|---|
| Crop | Fonio | Buckwheat | Crop actually grown |
| Platform | Web dashboard, cloud database | Windows desktop, local files and SQLite | Agreed with supervisor |
| 3D | Unity, WebGL or Three.js | Three.js inside the desktop window | Reuses the existing model, no Blender at run time |
| Monitoring | Live MQTT feed | Playback of recorded data | Dataset is a recording |
| Sensors | pH and EC included | pH and EC absent, CO2 and NPK present | What the rig measures |
| Prediction | Growth and yield with LSTM, GRU, TCN | Sensor forecasting now, growth later | No growth measurements yet |
| Security | Roles, SSL/TLS | Single local user | No network service |

Two SRS statements need correcting in the final report: section 5.5 says the
models will be approved by government agencies, and section 4.2.3 numbers two
requirements as REQ-4.

## 4. Four kinds of data

Every value the application stores or shows belongs to exactly one class and
carries that label on screen and in exports.

| Class | Meaning | Examples |
|---|---|---|
| Observed | Recorded by the rig | Sensor readings, photographs |
| Manual | Entered by a person | Growth stage noted from a photo, a measured height |
| Predicted | Output of a trained model, with its test error | Air temperature three hours ahead; the typical day used after the recording ends |
| Simulated | Output of the rule-based scenario engine | Plant health under a drought scenario |

Derived quality information (flags, gaps, camera positions, the green-pixel
index) is stored separately and always traces back to observed data.

## 5. Requirements

Status for the internal milestone: **In** means planned for it, **Later**
means after it.

| ID | Requirement | Status |
|---|---|---|
| R1 | Import sensor files read-only; skip damaged lines; report every problem found | In (done) |
| R2 | Flag impossible values, missing values and gaps; never alter recorded values | In (done) |
| R3 | Link each reading to its photo; handle missing, empty and night photos | In (done) |
| R4 | Historical graphs for every sensor with zoom, date range and gap display | In (done) |
| R5 | Photo timeline synchronised with the graphs; stays responsive with thousands of photos | In (done) |
| R6 | Alerts when recorded readings cross user-set limits | In |
| R7 | Embedded interactive 3D view of the bed with a growth-stage control; no Blender needed | In (done) |
| R8 | Manual observations (stage, height, notes) entered against a date | In |
| R9 | Green-pixel vegetation index per camera position, daylight frames only | In (basic) |
| R10 | Scenario engine: change conditions, see a simulated response, linked to the 3D view; follows the recorded greenhouse | In (done) |
| R11 | Sensor forecasting baselines with evaluation on held-out days; forecasts past the end of the recording | In (done) |
| R12 | Growth prediction from measured targets | Later (needs the new dataset) |
| R13 | Windows packaging, user guide, test report | Packaging and user guide done; test report in progress |
| R14 | Simple local login with roles | Later |

Quality requirements: the dataset is never modified; the interface stays
responsive during loading; the 3D view runs without Blender or an NVIDIA GPU;
simulations never connect to greenhouse hardware; no model is described as
accurate without measured error.

## 6. Architecture

```
dataset/ (read-only)          assets/exported/ (GLB states + manifest)
      |                                   |
      v                                   v
  data layer  --->  analysis  --->   desktop interface (PySide6)
      |                |             graphs | photos | 3D view | scenarios
      v                v                       ^            ^
  app_data/twin.sqlite3 (flags,                |            |
  manual entries, runs)              forecasting models   scenario engine
```

| Package | Responsibility |
|---|---|
| `buckwheat_twin.config` | Folder locations; `config.toml` switches dataset |
| `buckwheat_twin.data` | Column definitions, importer, quality checks, photo linking, SQLite store |
| `buckwheat_twin.analysis` | Resampling, daily summaries, alerts, vegetation index |
| `buckwheat_twin.simulation` | Rule-based scenario engine and its parameter table |
| `buckwheat_twin.ml` | Forecasting baselines, training, evaluation |
| `buckwheat_twin.viewer` | Web page, Three.js, and the bridge to the interface |
| `buckwheat_twin.ui` | Windows, tabs, background loading |
| `scripts/` | Audits and Blender export tools, run from the command line |

Technology: Python 3.12, pandas and NumPy, PySide6 with Qt WebEngine,
PyQtGraph for graphs, SQLite, Three.js for the 3D view, scikit-learn for the
first models. Deep-learning models are added only if the new dataset is large
enough to justify them.

The sensor CSV files stay the single source of recorded values. SQLite holds
only what the application adds.

### 3D view

`scripts/export_plant_states.py` runs the generator in Blender and writes one
GLB per growth state plus `manifest.json` for a scenario. The application
loads these files with Three.js inside a web view, one state at a time. The
manifest records the simulated day, stage and health of each state, and marks
the whole library as simulated.

The web view does not read files from disk directly and opens no network
port. The application answers two private addresses itself: `twin://app/`
for the viewer page and `twin://library/` for the exported models. Three.js
(version 0.170, MIT licence) is stored inside the project, so the view works
offline.

### Scenario engine

The generator's growth and health rules are ported to plain Python
(`buckwheat_twin.simulation.rules`) so that scenarios run without Blender.
Decision taken on 10 October 2026: the rules are kept as a clearly labelled
rule-based simulation.

- A scenario has base conditions, a what-if change from a chosen day, and
  optionally a day on which the change ends.
- Base conditions are either the recorded greenhouse or the generator's
  optimum. Following the recorded greenhouse
  (`buckwheat_twin.simulation.recorded`), each simulated day gets that day's
  recorded averages: air temperature, soil temperature (mean of both probes),
  humidity, and PAR over daylight readings. A day needs 12 hours of readings
  to count. Days are labelled by where their values came from: Observed
  (recorded that day; a short day inside the recording repeats the day
  before), Assumed (before the recording began: the first three recorded
  days' average) and Predicted (after the recording ended: a typical recorded
  day, which is the daily average of the hour-of-day forecast, the forecast
  that tested best beyond three hours). With the sowing date of 4 September,
  days 9 to 21 are recorded and day 17 is repeated. Soil moisture, pH and EC
  keep the generator's defaults.
- The Growing Conditions page (formerly Sensor history) sends the cursor's day to the 3D view: the bed as
  the rules simulate it on that day from the conditions recorded up to then,
  labelled Simulated and "not measured from the photo". Building exact 3D
  frames for the recorded greenhouse with no what-if change saves them in
  `assets\exported\recorded_greenhouse`, which later custom builds do not
  delete; Growing Conditions then shows exact views (the built day or the day next
  to it) instead of the closest pre-built one.
- The Python rules give the same growth and health figures as the generator.
  A test compares them with every exported plant library, state by state.
- Every result is tagged Simulated. The Scenarios page lists each parameter
  with its source, and at present every source reads "assumption".
- Air temperature, soil temperature, humidity and daylight PAR can be filled
  from the recorded averages. Soil pH and EC have no sensor. Soil moisture
  needs dry and wet calibration readings before recorded counts can be used.
- The 3D view shows the closest pre-exported state for the simulated growth
  and health, and reports how far that state is from the simulated values.
- The sowing date (4 September 2026, entered by hand and stored as manual
  data) places the recorded period at day 8 to day 24 on the simulated axis.
- A range of days can be played as an animation in the 3D view. Where a
  library was generated for exactly the chosen conditions, its frames are
  used. Otherwise each day shows the closest pre-exported state.
- Exact frames for a custom scenario are generated on request by running
  Blender in the background for about ten seconds
  (`buckwheat_twin.simulation.blender_build`). Blender's window is never
  opened and the original model is not touched. This is the one feature that
  needs Blender installed; the charts, the pre-exported libraries and the
  closest-view playback all work without it. Only the latest custom build is
  kept.

A Blender build for the recorded greenhouse matched the Python rules exactly
(growth, health and main stress on days 9, 14, 21 and 30, checked on
12 October 2026).

What machine learning can and cannot do here: the dataset holds one bed, one
run and no growth measurements, so no model can learn from it how buckwheat
responds to different conditions. Learned models are therefore used to
forecast the sensor values (next section), and the rules turn conditions into
a plant response. When the new dataset provides measured growth, the rule
parameters can be fitted to it or replaced by a trained growth model.

### Forecasting

Package `buckwheat_twin.ml`. Command: `python -m buckwheat_twin train`, or
"Train and evaluate" on the Forecasts page.

- Targets: air temperature, relative humidity, soil temperature (probe 1)
  and CO2, each one hour and three hours ahead.
- Readings are averaged into 15-minute steps. Logging gaps stay empty; no
  input or target is ever filled in.
- Inputs known at time t: all sensors now (NPK as one feature, nitrogen),
  the target 15 minutes, 30 minutes, 1 hour and 3 hours earlier, its last-hour
  average, and the time of day of the forecast.
- Split by time: examples whose target falls before 23 September train the
  models; moments from 23 September are the test. Scaling and averages are
  computed from training days only.
- Models: two baselines that learn nothing (repeat the last value; the
  training days' average for that time of day), three scikit-learn models
  (ridge regression, random forest, gradient-boosted trees) and two small
  PyTorch networks (LSTM and GRU, 32 units, reading the last six hours,
  predicting the change from now, early stopping on the last 15% of the
  training days).
- Every model is scored on the same test moments: about 180 for one hour
  ahead and 160 for three hours ahead, falling on 23 to 25 September.

Results on 12 October 2026 (average absolute error):

| Measurement | Ahead | Best model | Its error | Best simple forecast | Its error |
|---|---|---|---|---|---|
| Air temperature | 1 h | Random forest | 1.14 °C | Hour-of-day average | 1.46 °C |
| Air temperature | 3 h | Hour-of-day average | 1.52 °C | (same) | |
| Relative humidity | 1 h | GRU network | 2.97 % RH | Hour-of-day average | 3.26 % RH |
| Relative humidity | 3 h | Hour-of-day average | 3.42 % RH | (same) | |
| Soil temperature | 1 h | Random forest | 0.23 °C | Last value repeated | 0.47 °C |
| Soil temperature | 3 h | Hour-of-day average | 0.50 °C | (same) | |
| CO2 | 1 h | Ridge regression | 19.1 ppm | Last value repeated | 21.2 ppm |
| CO2 | 3 h | GRU network | 26.2 ppm | Hour-of-day average | 26.5 ppm |

Reading: one hour ahead, trained models beat the simple forecasts for every
measurement. Three hours ahead, the time-of-day average is as good as any
model, which is what a dataset of eleven training days should be expected
to show. The deep networks did not outperform the tree models. The test
period is three days, so differences of a few per cent are not meaningful.
Figures from the deep networks may vary slightly between computers.

Forecasts past the end of the recording (`buckwheat_twin.ml.forward`, made
by the same command and button):

- For each measurement and horizon, the model with the lowest test error is
  trained again on every recorded day and forecasts from the latest moment
  that has six hours of unbroken readings before it. For this dataset that
  is 25 September 23:00; the readings on 28 September are too few to start
  from. Each forecast is shown with that model's average test error.
- A typical day for the next 24 hours is the average of all recorded days at
  each time of day, shown with the hour-of-day average's three-hour test
  error. It does not use the latest readings, so its error does not grow with
  time ahead. Recorded values in those 24 hours are drawn for comparison,
  but the typical day includes them, so that is not an independent check.
- The forecasts land in the logging gap of 26 September, so they cannot be
  checked against readings.

## 7. Open items

| Item | Needed for |
|---|---|
| Dry and wet calibration readings for the soil moisture probes | Driving scenarios from real moisture data |
| Literature sources for the response parameters | Defending the scenario engine at the external evaluation |
| Check the new run for the 250-photo limit | A complete image record |
| Fixed camera, a scale marker in view, weeds kept out of frame | A continuous image-based growth curve |
| Regular height and leaf-count measurements, watering and feeding log | Growth prediction (R12) |

## 8. One-week plan

| Day | Work |
|---|---|
| 1 | Inspection, this note, project skeleton, importer and tests |
| 2 | Photo linking and flags, SQLite store, daily summaries |
| 3 | Main window, sensor graphs, photo timeline |
| 4 | Embedded 3D view with stage control |
| 5 | Scenario engine port, link to 3D view, manual observations |
| 6 | Forecasting baselines and evaluation screen |
| 7 | Testing, documentation, Windows build, demonstration run-through |
