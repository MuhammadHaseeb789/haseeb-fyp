# Document 4: Step-by-Step Software Walkthrough

**Purpose:** to demonstrate the application confidently and explain every page, chart and value.
**Sources:** `src/buckwheat_twin/ui/*.py` (pages), `docs/user_guide.md`, `simulation/*.py`, `ml/*.py`, the dataset and the report's screenshots (Figures 16–21).

> **Page name to check first.** In the current source code the sidebar and page title say **"Forecasts"**. The README, the user guide and the packaged build used for the report's live screenshot say **"Climate Outlook"**. They are the same page. Open your demo build before the evaluation and use the name it shows.

---

## 0. The window

- **Sidebar**, grouped by task:
  - **Monitor** → Live Monitoring
  - **Analyse** → Growing Conditions, Data Integrity
  - **Predict & simulate** → Forecasts (Climate Outlook), Scenario Lab, 3D Digital Twin
- The sidebar card **"Buckwheat bed"** shows the day after sowing and whether the rig is answering.
- **Top bar:** where you are (breadcrumb), the live connection pill (click it to return to Live Monitoring), date and time, and the **Light | Dark** switch (applies everywhere, including charts and 3D, without restarting, and is remembered).
- Every page has a coloured **label** saying what kind of values it shows: **Live, Observed, Manual, Predicted, Simulated**.

---

## A. Every page explained

### A1. Live Monitoring (labels: Live, Manual)

1. **Purpose:** what the greenhouse sensors read **right now**.
2. **What you see:**
   - **Status card**: Live, Connecting, Reconnecting (with reason and next try), Sign-in refused, or Not set up.
   - **Sensor cards** grouped as air, CO2 and light, soil, and soil nutrients: air temperature, relative humidity, CO2, light (PAR), soil temperature probes 1 and 2, soil moisture probes 1 and 2, nitrogen, phosphorus, potassium.
   - On each card: the value as the Pi sent it (hover for the exact number), a small **trend line** of readings received since the app opened, and a line giving the **range recorded in the September dataset** for comparison.
   - **Warnings** list: a sensor that sent no value, a value the instrument cannot produce, a field missing from the Pi's answer (that card is hidden), or a reading outside an optional watch range.
   - **Refresh every** (2–600 s, default 5 s) and **Retry now**.
   - **Buckwheat crop (Manual)**: sowing date with Save; shows today's day after sowing.
   - A card summarising the recorded dataset (Observed).
3. **Where data comes from:** `GET /api/sensors` on the Raspberry Pi dashboard, through `live/client.py` and `ui/live_feed.py`.
4. **Kind of value:** **Live** (measured now, not stored), sowing date **Manual**, dataset summary **Observed**.
5. **Interaction:** change the refresh interval, retry, set the sowing date.
6. **Look first at:** the status (is it Live?) and the time the readings were received.
7. **Example:** "Air temperature 31.2 °C, received 21:31:48. The September recording ranged from 22.2 to 62.9 °C, so this is within what we have seen." *(31.2 is an illustrative value; the range 22.2–62.9 °C is the real cleaned dataset range.)*
8. **Units caution:** soil moisture is **raw counts from an uncalibrated probe; lower means wetter**, not a percentage. The live feed sends no units; the unit shown is the one used in the recorded dataset.
9. **Watch ranges:** set under `[thresholds]` in `config.toml`; **none are set by default**.

**Likely questions**
- *Are live readings saved?* No. They are held in memory only, including the short trend history (NFRQ-11).
- *What if the Pi is offline?* The last readings stay greyed with their time; the page retries, waiting longer each time up to one minute.

### A2. Growing Conditions (label: Observed)

1. **Purpose:** how the greenhouse environment changed over the recording, with the photograph of each moment.
2. **What you see:**
   - **Period:** Whole recording, Last 24 hours recorded, Last 3 days recorded, or one day; plus **from** and **to** dates.
   - **Measurements:** choose which charts to show. Each has its own chart and scale on a **shared time axis**:
     - Temperature (°C): Air, Soil probe 1, Soil probe 2
     - Relative humidity (% RH)
     - Soil moisture (raw counts, lower is wetter): probe 1 and 2
     - Carbon dioxide (ppm)
     - Light PAR (µmol/m²/s)
     - Nutrient probe (mg/kg, N, P, K: "one signal reported three ways")
   - **Grey bands:** times when the logger recorded nothing.
   - **Red cursor** that moves on every chart; a **tooltip** with the exact values; on the right the **photo** and all readings of that moment with the day after sowing.
   - **Summary** table: minimum, average, maximum, number of readings and **availability** (share of five-minute slots with a value) for each shown measurement.
   - **Previous / Next / Play**, arrow keys, **Daylight photos only**, **Hide impossible values**.
   - **View this day in the 3D twin**.
3. **Data source:** the cleaned CSV readings; photos from `dataset/images` via the CSV `image` column.
4. **Kind:** **Observed** (recorded). Impossible values are hidden only in the display; untick to see them.
5. **Look first at:** the grey bands (where data is missing), then the daily rise and fall of temperature.
6. **Example (from the report, Figure 17):** at 12:01 on 24 September (day 20 after sowing) the readout shows **58.7 °C and 29.9 % RH**; the photo is `img_20260924_120136.jpg`. The midday heat inside polycarbonate is clear.

### A3. Data Integrity (labels: Observed, Manual)

1. **Purpose:** how complete and reliable the recorded data is, in plain words.
2. **Summary tab:** each check has a status:
   - **Consistent**: checked, nothing wrong
   - **Missing information**: data is absent (*not* evidence of a faulty sensor)
   - **Confirmed problem**: breaks a stated rule (impossible value, damaged file, duplicate time)
   - **Not evaluated**: the records cannot answer it (for example sensor accuracy)
   Checks include: Readings received, Logging gaps, Sampling regularity, Duplicate times, Empty sensor values, Impossible values, Unreadable values, File damage, Photo collection, Photo light and camera positions. Each shows what was found, why it matters and **the rule used**. **No overall score** is given. A table shows each sensor's usable, empty and impossible values, and a chart shows the share of expected readings per day.
3. **Issue log, Gaps, Files** tabs: every issue (time, measurement, type, value), every gap (start, end, length) and every file (rows, skipped lines, NUL bytes).
4. **Camera positions** tab: **Measure photos** (background task, a few minutes the first time) measures brightness, green share and day/night, and groups photos into positions; you can label a position (Manual).
5. **Verified facts to quote:** 3,116 of the expected five-minute slots received = **68.6 %**; **11 gaps, longest 43.4 h**; **124 NUL bytes** (21 Sep); **6 impossible PAR values** (20 Sep); **37 empty soil temperature 2 values** (26 Sep); 44 issues in total. Photos: 1,290 daylight, 639 dark, 493 lamp-lit (visible but PAR = 0), 694 readings without a photo, **16 camera positions**.
6. The report records the Summary as 1 Consistent, 5 Missing information, 2 Confirmed problem and 1 Not evaluated (TC-03).

**Likely question:** *Did you delete the impossible values?* No. They stay in the raw data; they are blanked only in the cleaned copy used for charts and analysis (NFRQ-09).

### A4. Forecasts / Climate Outlook (label: Predicted)

1. **Purpose:** machine-learning forecasts of air temperature, humidity, soil temperature and CO2, 1 and 3 hours ahead, and how far to trust them.
2. **Train and evaluate** button: trains every model on 12–22 Sep and tests it on 23–25 Sep (about a minute, window stays usable, progress bar). Results are saved, so the page opens with them next time.
3. **Tabs:**
   - **Outlook:** one card per measurement. For 1 h and 3 h: the forecast time, value, **± usual error** (test MAE), the model, and a verdict (**Beats simple guess** / **No better than simple guess** / **Mixed**). A model "beats" only if it is at least **5 %** better. Click a card to draw it.
   - **How accurate are the models:** choose Measurement and Ahead; a table of every model's error (best in bold) with "Compared with the last value", "Compared with the hour average" and "Test moments"; and a chart on the **test days only**.
   - **All results:** best model against best simple guess for every measurement and horizon, with a verdict.
4. **Data source:** `forecast_*` and `forward_*` tables in SQLite, made by `ml/evaluate.py` and `ml/forward.py`.
5. **Kind:** **Predicted**. **The forecasts start from the end of the recording (25 Sep 23:00), not from today**, and the page says so. Live readings are not used.
6. **Example:** "Air temperature at 00:00 on 26 Sep: 27.1 °C ± 1.14 from the random forest. That is a prediction with an average test error of 1.14 °C, not a measurement. The logger recorded nothing then, so it cannot be checked."

### A5. Scenario Lab (label: Simulated)

1. **Purpose:** "What do the rules say happens to the bed under these conditions?"
2. **Controls:**
   - **Base conditions:** **Recorded greenhouse** or **Generator optimum** (see section B).
   - **What if:** No change, Drought, Waterlogging, Heat stress, Cold stress, Low light, pH stress, EC stress, Combined stress. Changing any value in the **From that day** column makes it **Custom**.
   - **From day** (default 19) and optional **and return to … on day** (default 38).
   - Value table: **Normal** (or **Average** when following the recording, read-only) and **From that day**. Soil moisture, pH and EC have an amber **star** because the rig does not measure them in this form.
   - **Use recorded averages as normal** (only with Generator optimum): fills air temp, soil temp, humidity and daylight PAR with the recording's averages.
3. **Charts** (horizontal axis = simulated **days after sowing**, 0–50):
   - **Growth** (0 sown → 1 mature): this scenario (solid, filled) and **optimal conditions** (grey dashed) for comparison.
   - **Bed health** (1 healthy · 0 dead): average plant (green) and weakest plant (red).
   - **Stress by cause** (0 none · 1 severe): the three largest causes.
   - **Bands:** green = days recorded by the rig (days 9–21); blue = after the recording, a predicted typical day; **orange wash** = days the what-if change applies.
4. **Day slider:** text such as "Day 30: Vegetative Growth, growth 0.65. Bed health moderate stress (0.52). Main stress: too little light. Growing at 70 % of the ideal rate." plus where that day's conditions came from.
5. **Buttons:** **Show this day in 3D**, **Play in 3D** (animate a range of days), **Build exact 3D frames** (runs Blender in the background; greyed out if Blender is not found).
6. **Assumptions tab:** every number the rules use, each with source "Assumption, not yet sourced or calibrated".
7. **Kind:** **Simulated**. Nothing is sent to the greenhouse.

### A6. 3D Digital Twin (label: Simulated; "Greenhouse now" is Live)

1. **Purpose:** the simulated 30-plant bed, drawn inside the app.
2. **Controls:** **Scenario** (Optimal, stress scenarios, Recorded greenhouse, latest custom build), **Growth state** slider, **Play growth**, **View**: Reset / Front / Side / Top, **Auto-rotate**. Mouse: drag to turn, scroll to zoom, right-drag to move.
3. **Right panel:** simulated stage, height of the tallest plant, bed health, main stress, and the conditions the rules used for that state.
4. **Greenhouse now:** latest live readings **for comparison only; the simulated bed does not use them**.
5. **Note at the top** (when sent from another page): whether the view was generated for exactly those conditions or is the closest pre-built one, and by how much it differs.
6. **Example (report Figure 20):** Optimal scenario, day 50: Full Flowering / Mature, healthy bed.

---

## B. Recorded greenhouse values versus generator optimum values (essential)

### B1. What they are

| | Recorded greenhouse | Generator optimum |
|---|---|---|
| Meaning | Conditions the rig actually recorded, averaged per day | Ideal values the plant generator was written with |
| Source in code | `simulation/recorded.py`: daily means of the cleaned readings | `simulation/rules.py`: `Parameters.baseline` |
| Air temperature | Each day's mean (recorded days 9–21 average **35.0 °C**) | **25 °C** |
| Soil temperature | Mean of both probes (average **32.1 °C**) | **22 °C** |
| Relative humidity | Each day's mean (average **75.9 %**) | **65 %** |
| Light (PAR) | Mean of readings with PAR > 0 (average **352 µmol/m²/s**) | **700 µmol/m²/s** |
| Soil moisture | Not usable (raw counts) → **70 %** default | **70 %** |
| Soil pH / EC | No sensor → **6.5 / 1.2 dS/m** | **6.5 / 1.2 dS/m** |
| Label on screen | Observed (recorded days), Assumed (before recording), Predicted (after) | Simulated (assumption) |

A day needs **at least 12 hours of readings** (144 five-minute readings) to count. With sowing on 4 September: 12 Sep (day 8) had only 73 readings, so days 0–8 use the **average of the first three recorded days** (Assumed); days 9–21 (13–25 Sep) are **Observed**; day 17 (21 Sep, 75 readings after the power cut) **repeats day 16**; days 22–50 use a **typical recorded day** (Predicted).

### B2. Is the optimum scientifically proven?
**No. Do not call it a proven ideal.** It is the default configuration of the Blender plant generator, and the app labels every parameter "Assumption, not yet sourced or calibrated". It is a **chosen reference**, not a validated buckwheat requirement. Two points help:
- Literature in your report [4] gives a germination optimum around **24–26 °C** and flower damage above **32 °C**, so 25 °C is reasonable, but the other numbers (for example 750 PAR, 70 % moisture) are not sourced.
- Small inconsistency: the generator's **baseline light is 700**, but the envelope's **optimum light is 750**. So under "Generator optimum" the light score is just below 1, and the environment score is 0.98, not 1.00.

### B3. How the two are compared
The rules score each condition from 0 (at or beyond the limit) to 1 (at the envelope optimum). The difference from the optimum is turned into **stress** (for example air above 25 °C → heat stress). Health falls only when stress is **sustained** above a threshold.

### B4. How to interpret "recorded higher/lower than optimum"
- **Recorded air 35 °C vs optimum 25 °C:** the rules see heat stress (35 is 10 of the 17 degrees between optimum and maximum 42).
- **Recorded daylight PAR 352 vs optimum 750:** the rules see low-light stress.
- **What it means:** a **deviation from a chosen reference**, judged by assumed rules. It is a **simulated warning**, not a measured problem in the real plants. The real plants were never measured.
- **Real numbers:** following the recording with no change, the simulated bed health is 0.87 on day 9, 0.67 on day 21 and 0.52 on day 30 (main stress: low light; heat on some days). Under the generator optimum it stays 1.00 and reaches maturity on day 50.

### B5. What to say
"The optimum is the reference the plant generator was built with. We compare the recorded greenhouse against it to show how the rules react. The parameters are labelled as assumptions; calibrating them needs measured plant data."

---

## C. Every important chart

### C1. Growing Conditions charts
- **X axis:** date and time (shared by all charts). **Y axis:** the measurement's unit (shown in the chart title).
- **Lines:** Temperature chart: Air (blue), Soil probe 1 (orange), Soil probe 2 (green). Others: one line each (soil moisture and NPK have two/three).
- **Read left to right:** time passes; daily waves are day/night cycles.
- **High/low:** high air temperature at midday (up to 62.9 °C), low at night (minimum 22.2 °C). Humidity moves the opposite way.
- **Sudden rise or fall:** could be sunrise/sunset, a door or fan, watering, or a sensor glitch. **The data alone cannot tell which.** Do not call a spike a real event without other evidence.
- **Gaps (grey bands):** periods with no reading longer than 1.5 × 5 min. The line is deliberately broken (`with_breaks`). A gap means **no record**, not necessarily a sensor failure: power, network and logger stops look the same.
- **Hidden values:** with "Hide impossible values", the 6 impossible PAR readings are not drawn.
- **Cannot conclude:** plant growth, soil water percentage (moisture is uncalibrated) or causes of changes.

### C2. Forecasts, Outlook chart
- **X axis:** time, 24 h before and after the forecast start (25 Sep 23:00). **Y axis:** the measurement's unit.
- **Blue line/area:** recorded values. **Dashed vertical line "Recorded | Forecast"**: where recording ends.
- **Orange dots with error bars:** model forecasts at +1 h and +3 h, bar = ± test MAE.
- **Grey dashed line with grey band:** typical day ± its usual error.
- **Gaps:** after 25 Sep 23:00 the logger recorded almost nothing (26 Sep gap), so there is no blue line to compare with.

### C3. Forecasts, "How accurate are the models" chart
- **Test days only** (23–25 Sep). **Blue:** recorded. **Orange:** chosen model's forecast. **Grey dashed:** hour-of-day average for reference.
- The closer orange is to blue, the better. Gaps in the test days are kept as breaks.

### C4. Scenario Lab charts
- **X axis:** simulated days after sowing (0–50). **Y axes:** growth factor 0–1; health 0–1; stress 0–1.
- Distinguish: grey dashed = optimal reference; green band = days with recorded conditions; blue band = predicted days; orange wash = what-if period.
- **A falling health line** means the rules accumulate stress, not that real plants are dying.

### C5. Data Integrity "Readings per day" chart
Share of expected five-minute readings received each day (% of expected). Low bars = days with gaps (for example 21 Sep after the power cut, 26 and 28 Sep).

---

## D. Historical data and images

1. The Pi saves each reading and photo with the same timestamp, and writes the photo path in the CSV `image` column (for example `images/2026/09/24/img_20260924_120136.jpg`).
2. The importer links each reading to its photo through that column (`data/photos.py`, `link_photos`), with statuses **OK, MISSING, EMPTY, UNREADABLE**.
3. The photo shown is **the one named by that reading**, so time matching is exact by design; there is no nearest-time guessing. If a reading has no photo (694 readings), the panel says why.
4. **Limitations:** the camera was moved (16 positions), so plant size in pixels cannot be compared across the whole period; night frames are black (639) or lamp-lit (493); the green share counts weeds too.
5. **How to interpret together:** use the photo to understand conditions (sunny, dark, lamp on) and check visually what the plants looked like. Do not read plant growth numbers from it; none were measured.

---

## E. Scenarios and forecasts

| Feature | Inputs | Uses | Output | What it cannot prove |
|---|---|---|---|---|
| Forecasts (1 h / 3 h) | Recorded readings | Trained ML models | Future sensor value ± test MAE | Anything after 25 Sep; that live conditions will match |
| Typical day | All recorded days | Average per 15-min slot | 24 h profile ± error | Weather on a specific day |
| Scenario Lab | Base (recorded/optimum), what-if values, days | **Rules** (assumed parameters) | Growth, health, stress per day | Real plant response |
| 3D Digital Twin | Simulated growth/health/stress | Pre-exported GLB states | 3D bed image | Real plant appearance |

- Scenarios **never alter hardware**; they are software only (NFRQ-18).
- **Compare forecast with history:** in "How accurate are the models" (test days only).
- **Uncertainty:** shown as ± test MAE; it is an average, so individual errors can be larger (RMSE is larger than MAE).

---

## F. Live demonstration script (about 8–10 minutes)

**Before you start:** laptop charged; Tailscale connected; demo build opened once; sowing date saved; Forecasts already trained (do *not* retrain during the demo unless asked; it takes about a minute and overwrites the stored run); a Scenario Lab exact build is optional (needs Blender).

1. **Live Monitoring (1 min).** "This is the greenhouse right now, read from the Raspberry Pi every 5 seconds." Point to **Connected**, the received time, one card's trend line and the recorded range. Mention soil moisture is raw counts. Show the crop card (day after sowing). Toggle **Light/Dark** once.
   - *If the Pi is offline:* "The Pi is not reachable here, so the page keeps the last readings greyed and retries automatically. The rest of the application works from the recorded data." Show the report's Figure 21 as evidence of a live connection on 21 Oct.
2. **Data Integrity (1 min).** Read the Summary: 68.6 % of slots, 11 gaps, power-cut file with 124 NUL bytes, 6 impossible light values, 37 empty soil values. "All reported, none changed."
3. **Growing Conditions (1.5 min).** Choose one day, hover across midday: tooltip, red cursor, photo and readings follow. Point at a **grey band**. Stop on **24 Sep 12:01**: 58.7 °C. Click **View this day in the 3D twin**.
4. **3D Digital Twin (1 min).** Read the note (exact or closest). Use Front/Top, Auto-rotate, Play growth. Say: "Simulated, not measured from the photo."
5. **Scenario Lab (1.5 min).** Recorded greenhouse + No change: point to the green band (days 9–21) and blue band (predicted). Then **What if: Drought from day 19**: health falls (day 30: 0.37 instead of 0.52; by day 50 all plants dead). Open the **Assumptions** tab: "every number is an assumption."
6. **Forecasts (1.5 min).** Outlook cards: value, ± error, model, verdict. Then **How accurate are the models**: air temperature 1 h, random forest 1.14 °C against hour average 1.46 °C, "measured on 183 test moments the models never saw". Point out that at 3 h the hour average wins.
7. **Close (30 s).** "Live, observed, predicted and simulated values are always labelled. One hour ahead, trained models beat simple forecasts for all four measurements. The plant model is rule-based with assumed parameters; the next step is measuring the plants to calibrate it."

---

## G. Viva question bank: software walkthrough

### 1. Basic questions
**Q1. How many pages does the app have?** Six: Live Monitoring, Growing Conditions, Data Integrity, Forecasts (Climate Outlook), Scenario Lab and 3D Digital Twin.

**Q2. What do the labels Live, Observed, Manual, Predicted and Simulated mean?** Read now from the Pi; recorded by the rig; entered by a person; output of a trained model with its test error; output of the rule-based plant model.

**Q3. What are the grey bands on the charts?** Times the logger recorded nothing (longer than 7.5 minutes). Lines are never drawn across them.

**Q4. What unit is soil moisture?** Raw counts from an uncalibrated capacitive probe; lower means wetter; it is not a percentage.

### 2. Understanding-based questions
**Q5. Does a gap mean the sensor failed?** No. A gap means no record. Power cuts, network or logger stops all look the same. The 21 September gap follows a power cut (NUL bytes in the file).

**Q6. Why is the air temperature so high (62.9 °C)?** The sensor is inside a polycarbonate greenhouse in the sun. The values are within the sensor's range, so they are kept as recorded.

**Q7. Where does the photo next to the chart come from?** From the CSV row's `image` column: the photo taken with that exact reading.

**Q8. Why do the forecasts start on 25 September and not today?** The models forecast from the latest moment that has six unbroken hours of recorded readings. Live readings are not stored or used by the models.

**Q9. What does "± 1.14" mean on a forecast?** The model's average absolute error on the test days. It is a typical error, not a guaranteed limit.

### 3. Why-did-you-choose-this questions
**Q10. Why show both recorded and optimum bases?** Recorded shows how the rules judge the real greenhouse; optimum shows the ideal reference. Comparing them shows how far conditions were from the reference.

**Q11. Why not fill the gaps to make smooth charts?** Filling would invent values that were never measured, and could mislead the forecasts. We report gaps instead.

**Q12. Why does the 3D view sometimes say "closest pre-built view"?** Only exported states can be drawn exactly. For other conditions we show the nearest state and report how different it is, so nobody mistakes it for an exact drawing.

### 4. Implementation-specific questions
**Q13. What happens when I press "Train and evaluate"?** A background thread builds 15-minute examples, splits at 23 Sep, trains seven models for each of eight jobs, scores them on the same test moments, retrains the best ones on all days, forecasts from 25 Sep 23:00 and saves everything in SQLite.

**Q14. What does "Build exact 3D frames" do?** It writes a job file and runs Blender in the background (up to 26 frames) to generate the bed for exactly these conditions; Blender's window does not open and the original model is not changed.

**Q15. Where is the sowing date stored?** In the `meta` table of `app_data/twin.sqlite3` (`sowing_date = 2026-09-04` in the project copy).

### 5. Challenging follow-up questions
**Q16. Is the 3D bed showing the real plants today?** No. It shows the simulated bed for a chosen day and scenario. "Greenhouse now" beside it is live but does not change the plants.

**Q17. The scenario says the bed is under stress with recorded conditions. Were the real plants stressed?** Not known. That is the rules' judgement using assumed parameters. Plant health was not measured.

**Q18. Why is light considered "low" when the photos look sunny?** The rules compare the daily mean of daylight PAR (352) with an assumed optimum of 750. Inside polycarbonate, PAR is reduced. The optimum is unsourced, so treat this as a simulation result.

**Q19. Your page is called Forecasts in the code but Climate Outlook in the guide. Which is right?** The same page; the label changed between versions. *Confirm which label your demo build shows.*

**Q20. What if the evaluator asks you to forecast live from today?** Not supported: the models forecast from the end of the recording. Storing live readings to forecast from now is listed as future work.

---
*Cross-references:* model details → Document 2; requirements and test cases for each page → Document 5.
