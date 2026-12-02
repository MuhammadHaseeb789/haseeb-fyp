# Document 2: Machine Learning Models and the 3D Digital Twin

**Purpose:** to understand every model in the project well enough to explain it and defend it.
**Sources checked:** `src/buckwheat_twin/ml/dataset.py`, `ml/models.py`, `ml/evaluate.py`, `ml/forward.py`, `simulation/rules.py`, `simulation/recorded.py`, `simulation/scenario.py`, `simulation/matching.py`, `simulation/frames.py`, `viewer/library.py`, `assets/buckwheat_generator.py`, the stored results in `app_data/twin.sqlite3` (training run of **16 Oct 2026, 18:32**, deep learning included) and the dataset itself.

> **Two different kinds of "model" exist in this project. Never mix them up.**
> 1. **Forecasting models (machine learning).** They predict future *sensor values* (air temperature, humidity, soil temperature, CO2) 1 and 3 hours ahead. They are trained on recorded data and tested on unseen days.
> 2. **The plant model (rule-based simulation).** It turns conditions into simulated *growth and health* of 30 buckwheat plants, and chooses which 3D state to draw. It is **not** trained and **not** machine learning. Its numbers are assumptions from the Blender generator.

---

## A. Every model that actually exists

### A1. Summary table

| # | Model (key in code) | Family | Predicts | Trained? | Where defined |
|---|---|---|---|---|---|
| 1 | Last value repeated (`last_value`) | Baseline, no learning | Future value = value now | Nothing to learn | `ml/models.py`, `predict_tabular` |
| 2 | Hour-of-day average (`hour_average`) | Baseline | Average of training days at the same 15-minute clock time | Learns one average per 15-minute slot | `ml/models.py`, `predict_tabular` |
| 3 | Linear (ridge) (`linear`) | Machine learning, regression | Future value | Yes | `StandardScaler` + `Ridge(alpha=1.0)` |
| 4 | Random forest (`forest`) | Machine learning, tree ensemble | Future value | Yes | `RandomForestRegressor(n_estimators=300, min_samples_leaf=3, random_state=0)` |
| 5 | Boosted trees (`boosted`) | Machine learning, tree ensemble | Future value | Yes | `HistGradientBoostingRegressor(random_state=0)`, other settings are scikit-learn defaults |
| 6 | LSTM network (`lstm`) | Deep learning, recurrent | Change from now, then converted to a value | Yes (if PyTorch installed) | `fit_deep`: `torch.nn.LSTM(9 → 32)` + `Linear(32 → 1)` |
| 7 | GRU network (`gru`) | Deep learning, recurrent | Same as LSTM | Yes (if PyTorch installed) | `fit_deep`: `torch.nn.GRU(9 → 32)` + `Linear(32 → 1)` |
| 8 | Plant growth and health rules | **Rule-based simulation** | Growth stage, health, stress of 30 plants per day | **No** | `simulation/rules.py` (port of the Blender generator) |
| 9 | Closest 3D state selector | Rule-based matching | Which exported 3D state to draw | No | `simulation/matching.py` |

All forecasting models are **regression** models: they output a number (for example 27.1 °C). None of them is a classifier.

### A2. What is forecast (targets) and how far ahead

| Target column | Meaning | Unit | Sensor |
|---|---|---|---|
| `air_temp` | Air temperature | °C | SHT45 |
| `humidity` | Relative humidity | % RH | SHT45 |
| `soil_temp_1` | Soil temperature, probe 1 | °C | DS18B20 |
| `co2` | Carbon dioxide | ppm | MH-Z19C |

Horizons: **1 hour and 3 hours ahead** (`HORIZONS_HOURS = (1, 3)`). That gives 4 targets × 2 horizons = **8 forecasting jobs**, and 7 models are trained for each job.

Not forecast: soil moisture (uncalibrated counts), PAR (light), NPK and soil temperature probe 2.

### A3. Input features (verified in `ml/dataset.py`)

**For the baselines, ridge, random forest and boosted trees (14 inputs per example):**

| Input | Meaning |
|---|---|
| `air_temp_now`, `humidity_now`, `soil_temp_1_now`, `soil_moisture_1_now`, `co2_now`, `par_now`, `nitrogen_now` | The 7 sensor values at the moment of the forecast (`nitrogen` stands for the whole NPK probe because N, P and K move together) |
| `<target>_lag1`, `_lag2`, `_lag4`, `_lag12` | The target 15 min, 30 min, 1 h and 3 h earlier |
| `<target>_mean_1h` | Average of the target over the last hour (4 steps) |
| `target_hour_sin`, `target_hour_cos` | The clock time of the **moment being forecast**, written as a point on a circle so that 23:45 and 00:00 are close |

**For LSTM and GRU:** a window of the **last 24 steps = 6 hours**, each step with 9 values (the 7 sensors + `hour_sin`, `hour_cos`). Shape: `(examples, 24, 9)`.

### A4. How the data is prepared (preprocessing)

1. **Import and cleaning** (`data/importer.py`, `data/quality.py`): files are read as raw bytes; NUL bytes are removed and counted; lines with the wrong number of fields are skipped; values outside physical limits (for example PAR above 2,500) are blanked in a *cleaned copy*; the original values are kept.
2. **Regular time steps** (`regular_series`): the 5-minute readings are averaged into **15-minute steps** (`resample("15min").mean()`). A 15-minute step with no reading stays **empty (NaN)**.
3. **No filling of missing data.** There is **no interpolation**. Any example with a missing input or a missing target is **dropped** (`build_examples(...).dropna()`). Deep-learning windows that touch a gap are skipped (`build_windows`).
4. **Scaling:** ridge uses `StandardScaler` inside a pipeline (fitted on training data only). LSTM/GRU inputs are standardised with the mean and standard deviation of the **training windows only**. Trees do not need scaling.
5. **Target for the deep models:** instead of predicting the value itself, they predict the **change from now** (`target − current`), standardised with training statistics. The prediction is converted back: `value = change × scale + mean + current value`.

### A5. Training and testing split (exact, verified)

The split is **by date, not random**. `DEFAULT_TEST_START = 2026-09-23`.

- **Training:** examples whose *target time* is **before 23 September 00:00** (data from 12 September 20:30 onwards, about 11 recorded days).
- **Testing:** examples whose *forecast moment* is **on or after 23 September** (they fall on 23–25 September; 26 and 28 September have too few unbroken readings).
- Because training uses the *target time* and testing uses the *moment*, **no training target falls inside the test period** (FRQ-22, checked by `test_no_training_target_falls_in_the_test_period`).

| Horizon | Training examples (tabular models) | Test examples available | Test moments every model could forecast (used for scoring) | Training share (train ÷ (train + scored test)) |
|---|---|---|---|---|
| 1 h | 717 | 205 | **183** | about 80 % / 20 % |
| 3 h | 687 | 182 | **160** | about 81 % / 19 % |

- The scored test set is smaller than the available test set because **all 7 models are compared on exactly the same moments**: those that every model could forecast. LSTM and GRU need 6 unbroken hours before a moment, so they cannot forecast some moments; those moments are removed for everybody (`evaluate.py`, `common = intersection`).
- **Deep models' validation split:** the last **15 %** of the training windows is held back for early stopping. At 1 h: 552 windows to fit, 97 to validate; at 3 h: 536 and 94. (Verified when the models were saved in `models/manifest.json`.)
- **The percentages above are a result, not a setting.** The code sets a date, not "80/20". Say: "We split by time at 23 September; that gives roughly 80 % training and 20 % testing."

### A6. Where everything is (training, weights, prediction)

| What | File | When it runs |
|---|---|---|
| Building examples and windows | `src/buckwheat_twin/ml/dataset.py` | During training |
| Model definitions and training | `src/buckwheat_twin/ml/models.py` | During training |
| Evaluation on the test days | `src/buckwheat_twin/ml/evaluate.py` | During training |
| Forecast past the end of the recording | `src/buckwheat_twin/ml/forward.py` | Right after evaluation |
| Start training | Forecasts page → **Train and evaluate**, or `python -m buckwheat_twin train` | Only when the user asks (about 1 minute) |
| Results saved | `app_data/twin.sqlite3`: tables `forecast_runs`, `forecast_metrics` (56 rows = 8 jobs × 7 models), `forecast_predictions` (9,604 rows), `forward_runs`, `forward_values` | After training |
| Results shown | `src/buckwheat_twin/ui/forecast_page.py` | Whenever the page opens (reads the database) |

**Important about weights:** the application **does not save or load model weight files**. Each "Train and evaluate" retrains all models in memory and stores **only their results** (errors and predictions). On **24 October 2026**, during preparation, the same models were trained with the project's own code and saved as files in `models/` (48 files: `sklearn/*.joblib`, `deep/*.pt`, `baselines/*.json`, plus `manifest.json`, `README.md`, `save_trained_models.py`, `load_example.py`). The app does not use these files; they are evidence that can be opened and reloaded. 43 of 48 reproduce the stored test errors to four decimal places, including all 16 LSTM/GRU files; five boosted-tree files differ slightly (largest: CO2 1 h, 19.82 against 20.23 ppm).

### A7. How the forecasts are used in the software

1. **Forecasts page, tabs "How accurate are the models" and "All results":** every model's MAE on the test days, and charts of predicted versus recorded values.
2. **Forecasts page, tab "Outlook":** for each target and horizon, the model with the lowest test MAE is **retrained on all recorded days** and forecasts from the latest moment that has 6 unbroken hours of readings: **25 September 23:00** (the readings on 28 September are too few). Each forecast is shown with that model's test MAE as "± usual error".
3. **Typical day:** for the next 24 hours, the average of **all recorded days** at each 15-minute clock time, shown with the 3-hour test error of the hour-of-day average.
4. **Scenario Lab, "Recorded greenhouse" base:** for simulated days *after* the recording ended, the plant model uses a "typical recorded day" (labelled **Predicted**).
5. **Live readings are not used by any model.**

Stored forecasts (from 25 Sep 23:00; the logger recorded nothing at those times, so they cannot be checked):

| Measurement | 1 h ahead (model, value ± test MAE) | 3 h ahead |
|---|---|---|
| Air temperature | Random forest, 27.1 ± 1.14 °C | Hour-of-day average, 27.2 ± 1.52 °C |
| Relative humidity | GRU, 97.2 ± 2.97 % RH | Hour-of-day average, 97.9 ± 3.42 % RH |
| Soil temperature | Random forest, 30.1 ± 0.23 °C | Hour-of-day average, 30.2 ± 0.50 °C |
| CO2 | Ridge, 760.2 ± 19.14 ppm | GRU, 760.1 ± 26.22 ppm |

---

## B. How each model works

### B1. Last value repeated (baseline)
- **Simple idea:** "In one hour it will be the same as now."
- **Why include it:** it is the easiest forecast to beat. A model that cannot beat it is useless. It is very strong for slow variables such as soil temperature.
- **Weakness:** it can never predict a change, so it fails at sunrise and sunset.

### B2. Hour-of-day average (baseline)
- **Exact meaning in our code:** the day is divided into **96 slots of 15 minutes** (`slot = hour × 4 + minute // 15`). For each slot, the model stores the **average of the training targets whose target time fell in that slot**. To forecast, it looks up the slot of the time being forecast.
- **Example:** to forecast 14:00 on 24 September, it returns the average of all training values recorded between 14:00 and 14:14 on 12–22 September.
- It is **not** a daily average and **not** a rolling average; it ignores what is happening today.
- **Why it matters:** greenhouse climate follows the sun, so this "typical day" is a strong reference, especially 3 hours ahead.

### B3. Ridge regression (linear)
- **Simple idea:** a weighted sum: `forecast = w1 × input1 + w2 × input2 + … + b`.
- **Ridge** adds a penalty that keeps the weights small (`alpha = 1.0`), which reduces overfitting when inputs are related to each other (our lags are strongly related).
- **StandardScaler** first puts every input on the same scale (mean 0, standard deviation 1), so ppm and °C can be compared.
- **Suits:** smooth, nearly straight-line relationships, such as CO2 1 hour ahead.
- **Limitation:** cannot represent sudden thresholds or curved effects unless they are in the inputs.

### B4. Random forest
- **Simple idea:** a decision tree is a list of yes/no questions ("Is the air temperature now above 40 °C? Is it after 15:00?") that ends in an answer. One tree overfits. A forest builds **300 trees**, each on a random sample of the data and inputs, and **averages** their answers.
- `min_samples_leaf = 3`: each final answer must be based on at least 3 training examples, which prevents memorising single points.
- **Suits:** non-linear patterns and thresholds, such as the quick midday heating of the polycarbonate greenhouse.
- **Limitation:** it cannot predict values outside the range it saw in training (it averages training values), and it needs enough examples.

### B5. Boosted trees (HistGradientBoostingRegressor)
- **Simple idea:** build small trees **one after another**; each new tree corrects the mistakes of the trees before it. "Histogram" means inputs are grouped into bins so training is fast.
- **Suits:** the same kind of patterns as the forest, often slightly more accurate on larger data.
- **Limitation:** more settings to tune; we used scikit-learn defaults with a fixed seed. Results can differ slightly between computers (seen when saving the models).

### B6. LSTM network (Long Short-Term Memory)
- **Simple idea:** it reads the last 6 hours **step by step** (24 steps of 15 minutes) and keeps a small "memory" that it updates at each step. Gates decide what to remember, what to forget and what to output.
- **Our structure (verified):**

```
Input window: 24 time steps × 9 features
(air_temp, humidity, soil_temp_1, soil_moisture_1, co2, par, nitrogen, hour_sin, hour_cos)
   each feature standardised with training-window mean and std
                 │
                 ▼
 LSTM layer, 1 layer, 32 hidden units (batch_first)        ← 5,504 weights
   reads step 1 … step 24, keeps hidden state h and cell state c
                 │  (only the output at the LAST step is used)
                 ▼
 Linear layer 32 → 1                                        ← 33 weights
                 │
                 ▼
 Scaled change  →  × change_std + change_mean + current value  →  forecast
Total trainable parameters: 5,537
```
No activation function is added after the LSTM (the LSTM's own gates use sigmoid and tanh internally).

- **Training settings:** loss = mean squared error (MSE); optimiser = Adam, learning rate 0.001; batch size 64; at most 300 epochs; **early stopping**: stop when validation loss has not improved by at least 0.0001 for 25 epochs, then restore the best weights; random seed 0; at most 4 CPU threads.

### B7. GRU network (Gated Recurrent Unit)
- **Simple idea:** like the LSTM but simpler: two gates instead of three and one memory instead of two. Fewer weights, often just as good on small data.
- **Structure:** identical to the LSTM diagram, with `torch.nn.GRU(9 → 32)` (4,128 weights) + `Linear(32 → 1)` (33) = **4,161 parameters**.

### B8. Why predict the *change* instead of the value?
The comment in `ml/models.py` says it "suits small datasets better". The network only has to learn "how much will it go up or down", while the current value carries the level. This is the same reason "last value" is a strong baseline.

### B9. Why each model family may suit or not suit our data

| Model | Good when | Risk with our data (about 11 training days) |
|---|---|---|
| Baselines | Always useful as a reference | Cannot learn anything new |
| Ridge | Relationships are roughly linear | Misses threshold effects |
| Random forest / boosted trees | Non-linear patterns, few hundred examples | Cannot extrapolate beyond training range |
| LSTM / GRU | Long sequences, lots of data | Few examples → may not beat simpler models; results vary slightly between computers |

**Say this carefully:** no model is "the best" in general. On our 3 test days, the best model differed by sensor and horizon.

---

## C. Technical terms explained with our numbers

| Term | Simple explanation | In our project |
|---|---|---|
| Training data | Examples the model learns from | Examples with target time before 23 Sep |
| Testing data | Examples kept hidden until the end, to measure honestly | Moments from 23 Sep (scored on 23–25 Sep) |
| Feature (input) | Information given to the model | The 14 inputs in A3 |
| Target | The value to predict | Future air temp, humidity, soil temp or CO2 |
| Time series | Values ordered in time | Readings every 5 min, averaged to 15 min |
| Sampling interval | Time between raw readings | 5 minutes (logger), `EXPECTED_INTERVAL_SECONDS = 300` |
| Model step / prediction interval | Time between model steps | 15 minutes (`STEP = "15min"`) |
| Forecast horizon | How far ahead | 1 h = **4 steps** of 15 min; 3 h = **12 steps** |
| One-hour-ahead | Value expected 60 min after the forecast moment | Moment 13:00 → predicts 14:00 |
| Lookback / sliding window / sequence length | How much history the model sees | Deep models: 24 steps = 6 h; tabular models: lags up to 3 h plus 1 h mean |
| Missing data | No reading for a step | Left empty; examples with gaps dropped; **no interpolation** |
| Interpolation | Filling a gap by guessing between neighbours | **Not used**, on purpose |
| Normalisation / scaling | Putting inputs on similar scales | StandardScaler (ridge), training mean/std (LSTM/GRU) |
| Parameters | Numbers the model learns | Tree splits; ridge weights; LSTM 5,537 / GRU 4,161 weights |
| Hyperparameters | Settings chosen before training | 300 trees, leaf ≥ 3, alpha 1.0, 32 units, lr 0.001, batch 64, patience 25 |
| Epoch | One pass through all training windows | Up to 300 |
| Batch size | Examples per weight update | 64 |
| Loss function | Measures how wrong the model is during training | MSE |
| Training loss / validation loss | Error on fit data / on held-back data | Validation = last 15 % of training windows |
| Early stopping | Stop when validation stops improving | Patience 25 epochs |
| Overfitting | Memorising training data, poor on new data | Controlled by early stopping, leaf size, ridge penalty, time split |
| Underfitting | Model too simple to capture the pattern | A model worse than baselines may be underfitting |
| Baseline | Simple reference forecast | Last value; hour-of-day average |
| Inference | Using a trained model to predict | Forward forecast from 25 Sep 23:00 |
| Model persistence | Saving a trained model to a file | Not done by the app; done for evidence in `models/` |
| Generalisation | Working well on data not seen in training | Measured on 23–25 Sep only; another greenhouse is untested |
| Uncertainty | How wrong a forecast may be | Shown as ± the model's test MAE |
| Rule-based model | Output from fixed rules written by people | The plant growth and health simulation |

**Worked example of horizon steps:** a forecast made at 10:00 for 1 hour ahead uses inputs at 10:00 (and lags at 09:45, 09:30, 09:00, 07:00) and its target is the 15-minute average at 11:00. For 3 hours ahead, the target is 13:00.

---

## D. Why different sensors need different models (with our results)

### D1. Results on the test days (stored run, 16 Oct 2026)

**Mean absolute error (lower is better). Best in bold.**

| Measurement | Ahead | Last value | Hour avg | Ridge | Forest | Boosted | LSTM | GRU |
|---|---|---|---|---|---|---|---|---|
| Air temp (°C) | 1 h | 2.09 | 1.46 | 1.88 | **1.14** | 1.29 | 1.57 | 1.98 |
| Air temp (°C) | 3 h | 5.17 | **1.52** | 3.34 | 2.06 | 1.72 | 2.14 | 2.80 |
| Humidity (% RH) | 1 h | 4.53 | 3.26 | 3.91 | 3.15 | 3.81 | 3.25 | **2.97** |
| Humidity (% RH) | 3 h | 12.58 | **3.42** | 6.03 | 3.84 | 3.67 | 5.10 | 5.53 |
| Soil temp (°C) | 1 h | 0.47 | 0.49 | 0.24 | **0.23** | 0.23 | 0.26 | 0.28 |
| Soil temp (°C) | 3 h | 1.34 | **0.50** | 0.91 | 0.57 | 0.59 | 0.55 | 0.74 |
| CO2 (ppm) | 1 h | 21.18 | 27.33 | **19.14** | 20.87 | 20.23 | 19.57 | 19.72 |
| CO2 (ppm) | 3 h | 35.95 | 26.54 | 28.49 | 26.24 | 26.32 | 26.35 | **26.22** |

Best model against the best baseline (from `ML_Evaluation_Evidence/metrics_best_model_summary.csv`):

| Measurement | 1 h: best model, MAE, R² | Improvement over best baseline | 3 h: best |
|---|---|---|---|
| Air temp | Random forest, 1.14 °C, R² 0.79 | 21.7 % better than hour average | Hour average (no model beat it) |
| Humidity | GRU, 2.97 % RH, R² 0.91 | 8.9 % better than hour average | Hour average |
| Soil temp | Random forest, 0.23 °C, R² 0.92 | 51.4 % better than last value | Hour average |
| CO2 | Ridge, 19.1 ppm, R² 0.74 | 9.7 % better than last value | GRU, only 1.2 % better (not meaningful) |

R² was calculated afterwards from the stored predictions for the evidence files; **the application itself stores MAE, RMSE and skill, not R²**.

The Forecasts page calls a model clearly better only if it beats the simple guess by **at least 5 %** (`CLEAR_GAIN = 0.05` in `forecast_page.py`).

### D2. Why the winners differ

| Sensor | Behaviour in our data | What that means for models |
|---|---|---|
| Air temperature | Changes fast: mean 34.9 °C, maximum 62.9 °C at midday inside polycarbonate; strong daily cycle | Non-linear midday heating → trees did best at 1 h; at 3 h the time of day matters more than "now", so the hour average wins |
| Relative humidity | Moves opposite to temperature; often near 100 % at night (median 88 %) | GRU did best at 1 h (sequence of recent hours helps); at 3 h the daily pattern dominates |
| Soil temperature | Slow, smooth (standard deviation 2.5 °C) because soil stores heat | Recent trend is very informative → forest/ridge beat last value by about half at 1 h |
| CO2 | Noisy (585–902 ppm), drops when plants photosynthesise in daylight | Ridge (a smooth weighted trend) did best at 1 h; nothing clearly beats the daily average at 3 h |

**Data volume:** only about 11 training days and a 3-day test. That is why complex models (LSTM/GRU) did not consistently beat simpler ones, and why differences of a few per cent should not be over-read (`docs/requirements_and_architecture.md` says the same).

---

## E. The 3D Digital Twin and its rule-based plant model

### E1. Rule-based versus machine learning

| | Rule-based model (plant) | Machine-learning model (forecasts) |
|---|---|---|
| Where the behaviour comes from | Formulas and numbers written by people | Learned from recorded examples |
| Needs training data? | No | Yes |
| Our case | Growth/health rules from the Blender generator | Ridge, forest, boosted, LSTM, GRU |
| Can be checked against reality? | Not yet: no plant height, leaf count or biomass was measured | Yes: test MAE on unseen days |
| Label in the app | **Simulated** | **Predicted** |

**Why rule-based?** The dataset has one bed, one run of 16 days and **no plant measurements**, so no model can learn how buckwheat responds to conditions (`docs/requirements_and_architecture.md`). Decision recorded on 10 October 2026: keep the rules as a clearly labelled rule-based simulation.

### E2. Inputs to the plant model (7 conditions per day)

| Condition | Where the value comes from (recorded-greenhouse base) | Generator optimum value |
|---|---|---|
| Air temperature | That day's recorded mean | 25 °C |
| Soil temperature | Mean of both soil probes that day | 22 °C |
| Relative humidity | That day's recorded mean | 65 % |
| Light (PAR) | Mean of that day's readings with PAR > 0 (daylight only) | 700 µmol/m²/s |
| Soil moisture | **Not measured in usable form → generator value 70 %** | 70 % |
| Soil pH | **No sensor → 6.5** | 6.5 |
| Soil EC | **No sensor → 1.2 dS/m** | 1.2 dS/m |

CO2 is **not** an input (in the generator it is a disabled, inert input).

### E3. The rules step by step (`simulation/rules.py`)

1. **Suitability score (0 to 1) for each condition**, using an assumed envelope (minimum, optimum, maximum). Score 1 at the optimum, 0 at or beyond a limit, curved in between (power 1.6).

   | Condition | Min | Optimum | Max |
   |---|---|---|---|
   | Air temperature (°C) | 8 | 25 | 42 |
   | Soil temperature (°C) | 8 | 22 | 38 |
   | Humidity (% RH) | 25 | 65 | 95 |
   | Soil moisture (%) | 15 | 70 | 95 |
   | Light PAR (µmol/m²/s) | 100 | **750** | 1,600 |
   | Soil pH | 4.5 | 6.5 | 8.5 |
   | Soil EC (dS/m) | 0.2 | 1.2 | 3.0 |

2. **Environment score** = weighted average: temperature 0.28 (air 60 %, soil 40 %), moisture 0.24, light 0.20, humidity 0.12, pH 0.10, EC 0.06.
3. **Growth:** each day the bed gains `0.30 + 0.70 × score` developmental days. The total ÷ 50 days to maturity gives the **growth factor** (0 = sown, 1 = mature), which sets the **stage**: Germination → Seedling → Vegetative Growth → Branching Growth → Flowering → Full Flowering / Mature.
4. **Stress:** nine stress types are computed (drought, waterlogging, heat, cold, low light, high light, pH, EC, humidity). Combined stress = 0.75 × largest + 0.25 × average.
5. **Health with memory:** felt stress moves 35 % of the way to today's stress each day. If felt stress > 0.15, health falls (0.05 per day at full stress); otherwise it recovers. Above 0.55 permanent **damage** builds up. Health ≤ 0.05 means the plant is **dead**.
6. **30 plants:** each plant is up to ±15 % more or less sensitive (fixed random seed 7), so the bed is not one plant copied 30 times.
7. **Health states:** ≥ 0.90 Healthy, ≥ 0.70 Mild stress, ≥ 0.50 Moderate, ≥ 0.30 Severe, ≥ 0.05 Critical, below that Dead.

### E4. What changes in the 3D picture (`assets/buckwheat_generator.py`)

| Driven by | Visual change |
|---|---|
| Growth factor | Plant size, number of nodes and leaves, branching, flowers appearing (stage) |
| Health (falling) | Leaf colour blends from green towards the dominant stress's colour, then towards dark brown "necrotic" colour as damage grows |
| Health + main stress | Extra leaf droop and curl (strongest for drought and heat), smaller leaves, some leaves and branches omitted, fewer and smaller flowers, upper stem bending (wilting) when severe |
| Disease overlay | Exists in the generator but **disabled** (`DISEASE_ENABLED = False`) |

All of these are **simulated visual approximations**, not measured biology.

### E5. How the 3D view is linked to the software
1. Blender + `scripts/export_plant_states.py` export **plant libraries** to `assets/exported/`: `optimal`, `drought`, `heat_stress`, `combined_stress` (16 states each), `recorded_greenhouse` (26 states) and one custom build. Each has `manifest.json` (day, growth, health, main stress, conditions for every state) and is marked as simulated.
2. When a simulated day must be shown, `frames.py` uses an **exact** library built for exactly these conditions if one exists (built for that day or a day next to it). Otherwise `matching.py` picks the **closest pre-built state** by cost = |growth difference| + 0.8 × |health difference| + 0.15 if the stress type differs, and the app **reports the difference** in a sentence of the form "Growth differs by … and health by … (both on a 0 to 1 scale)".
3. "Build exact 3D frames" (Scenario Lab) runs Blender in the background (`blender_build.py`), at most 26 frames.
4. The 3D Digital Twin page's "Greenhouse now" panel shows live readings **for comparison only. The simulated bed does not use them.**

### E6. Real numbers from the rules (computed from the code and dataset)

| Base | Day 9 | Day 21 | Day 30 | Day 50 |
|---|---|---|---|---|
| Generator optimum | Seedling, health 1.00 | Vegetative, 1.00 | Branching, 1.00 | Mature, 1.00 |
| Recorded greenhouse (no change) | Germination, 0.87, main stress low light | Vegetative, 0.67, low light | Vegetative, 0.52 | Flowering, 0.22 |
| Recorded + drought from day 19 | | | 0.37 (severe), drought | All 30 plants dead (14 already dead on day 40) |

Recorded average used (days 9–21): air 35.0 °C, humidity 75.9 %, soil 32.1 °C, daylight PAR 352 µmol/m²/s. Compared with the assumed optimum (25 °C, 65 %, 22 °C, 750 PAR), the rules see **heat** and **low light** stress. This is the rules' judgement using assumed envelopes, **not** a measurement of the real plants.

### E7. Limitations of the plant model
- Every parameter is labelled in the app as "Assumption, not yet sourced or calibrated".
- Soil moisture, pH and EC are fixed defaults, so drought or pH effects appear only in what-if scenarios.
- The 3D view can show only pre-built states exactly; other days show the closest state.
- It is **not** a biological growth model fitted to buckwheat measurements.
- The 3D bed is **not** updated by live readings. Day-by-day it follows *recorded* daily means.

### E8. Connection between forecasting and the 3D twin
Only one: in Scenario Lab "Recorded greenhouse", days after the recording use the **typical recorded day** (the daily average of the hour-of-day forecast). The ML forecasts (1 h/3 h) **do not** drive the plant model or the 3D view.

---

## F. Evaluation metrics: MAE, RMSE, R², ROC and confusion matrix

### F1. Regression versus classification
- **Regression** predicts a **number**: "air temperature in one hour = 27.1 °C". All our forecasting models are regression.
- **Classification** predicts a **category**: "healthy / diseased", "rain / no rain". We have no trained classifier.

### F2. MAE: Mean Absolute Error
`MAE = average of |predicted − actual|`, in the measurement's own unit.
*Example:* actual 30, 32, 35; predicted 31, 31, 37 → errors 1, 1, 2 → MAE = 4/3 = **1.33 °C**. "On average we are 1.33 °C off." Easy to explain; this is our main metric (FRQ-24).

### F3. RMSE: Root Mean Squared Error
`RMSE = √(average of (predicted − actual)²)`. Same example: squares 1, 1, 4 → mean 2 → RMSE = **1.41 °C**. Large errors count more. If RMSE is much larger than MAE, a few forecasts were badly wrong (for example air temp 1 h: MAE 1.14 but RMSE 3.17, because of sudden midday jumps).

### F4. R²: coefficient of determination
`R² = 1 − (sum of squared errors ÷ sum of squared differences from the mean)`. 1 = perfect, 0 = no better than always guessing the average, negative = worse than that. Example: soil temp 1 h random forest R² = 0.92. **Calculated in the evidence files, not in the app.**

### F5. Skill (used in the app)
`skill = 1 − MAE_model ÷ MAE_baseline`. Example: soil temp 1 h, forest 0.226 vs last value 0.465 → skill = 1 − 0.486 = **0.514 (51 % better)**. Stored as `skill_vs_last_value` and `skill_vs_hour_average`.

### F6. Confusion matrix and ROC curve
- A **confusion matrix** counts, for a classifier, how many items of each true class were predicted as each class (true positives, false positives, …).
- A **ROC curve** shows, for a classifier that outputs a probability, the trade-off between true-positive rate and false-positive rate as the threshold changes; the area under it (AUC) summarises it.
- **They need predicted categories or probabilities.** Our models output continuous numbers (°C, % RH, ppm), so these plots are **not applicable**, not "forgotten". If we later added a classifier (for example "will air temperature exceed 40 °C?"), then a confusion matrix and ROC would become applicable and would have to be implemented.

### F7. What is computed where

| Metric | Computed by the app? | Where |
|---|---|---|
| MAE | Yes | `evaluate.py`, table `forecast_metrics.mae` |
| RMSE | Yes | `forecast_metrics.rmse` |
| Skill vs both baselines | Yes | `forecast_metrics.skill_vs_*` |
| R², bias | No (evidence only) | `ML_Evaluation_Evidence/metrics_all_models.csv` |
| Confusion matrix, ROC | Not applicable (no classifier) | n/a |
| Plant model accuracy | **Not evaluated** (no plant measurements) | n/a |

---

## G. Model files and how to demonstrate them

### G1. Files to open
| What to show | Path (inside `D:\haseeb-fyp`) |
|---|---|
| Train/test split date and features | `src\buckwheat_twin\ml\dataset.py` (`DEFAULT_TEST_START`, `FEATURE_SENSORS`, `TARGET_LAGS`, `split_by_time`) |
| Model definitions | `src\buckwheat_twin\ml\models.py` (`predict_tabular`, `fit_deep`) |
| Evaluation | `src\buckwheat_twin\ml\evaluate.py` |
| Training dataset | `dataset\data\data\2026\09\<day>\sensor_data.csv` (12–22 Sep train, 23–25 Sep test) |
| Stored results | `app_data\twin.sqlite3` (open with any SQLite viewer, table `forecast_metrics`) |
| Saved model files (evidence) | `models\sklearn\*.joblib`, `models\deep\*.pt`, `models\manifest.json`, `models\README.md` |
| Plant rules | `src\buckwheat_twin\simulation\rules.py` |

### G2. Commands (from the project folder, conda env `buckwheat-twin` active)
| Purpose | Command |
|---|---|
| Train, evaluate, print errors and forecasts | `python -m buckwheat_twin train` (about 1 minute; **this overwrites the stored results in `app_data\twin.sqlite3` with a new run**) |
| Show that saved files load and work | `python models\load_example.py` (prints random forest air temp 1 h MAE 1.14 °C and GRU humidity 1 h MAE 2.97 % RH) |
| Run the forecasting tests | `python -m pytest tests\test_forecasting.py` |

> *Confirm before the evaluation:* `load_example.py` was tested in the cloud preparation environment, not yet on your laptop. Run it once at home.

### G3. If the supervisor says "show me the training process"
1. Open `ml/dataset.py` and point to `DEFAULT_TEST_START = 2026-09-23` and `split_by_time`: training targets before 23 Sep, test from 23 Sep.
2. Open `ml/models.py`: the seven models and, for LSTM/GRU, the loop with Adam, MSE, batch 64, early stopping.
3. Open the app → Forecasts → **Train and evaluate** (runs in the background; progress bar). Or run `python -m buckwheat_twin train` and show the printed table.
4. Show "How accurate are the models": predicted (orange) against recorded (blue) on the test days only.
5. Show `models\` and run `load_example.py` for weight files.
6. Say clearly: the app retrains each time; saved weights in `models\` are extra evidence created on 24 October.

---

## H. Architecture diagrams

### H1. Forecasting pipeline
```
 16 daily CSV files ──► importer (skip broken lines, flag impossible values)
        │
        ▼
 cleaned readings (5 min) ──► resample to 15-min means (gaps stay empty)
        │
        ├──► tabular examples (14 inputs) ──► split by time at 23 Sep ──► baselines, ridge, forest, boosted
        │
        └┘
                                                    │
                    all models scored on the SAME test moments (183 at 1 h, 160 at 3 h)
                                                    │
                     MAE, RMSE, skill ──► SQLite ──► Forecasts page
                                                    │
                best model per target/horizon retrained on all days ──► forecast from 25 Sep 23:00
```

### H2. Rule-based twin pipeline
```
 cleaned readings ──► daily means (≥ 12 h of readings) ──► label each day: Observed / Assumed / Predicted
                                     │                     (+ soil moisture, pH, EC = generator defaults)
 what-if preset or custom values ────┤
                                     ▼
              rules.py: suitability → growth factor & stage; stress → health, damage (30 plants)
                                     │
                                     ▼
      frames.py / matching.py: exact exported state, or closest one + reported difference
                                     │
                                     ▼
          twin:// → Three.js page in Qt WebEngine draws state_XX.glb   (label: Simulated)
```

---

## I. Viva question bank: models and the twin

### 1. Basic questions

**Q1. Which models did you use?**
Two baselines (last value repeated, hour-of-day average), three machine learning models (ridge regression, random forest, boosted trees) and two deep learning models (LSTM and GRU). The plant growth model is a separate rule-based simulation.

**Q2. What do your models predict?**
Air temperature, relative humidity, soil temperature (probe 1) and CO2, one hour and three hours ahead.

**Q3. Is this regression or classification?**
Regression: every output is a number with a unit.

**Q4. What is MAE?**
The average size of the error, in the measurement's unit. Our random forest's air-temperature forecast one hour ahead is off by 1.14 °C on average on the test days.

**Q5. How many readings did you have?**
3,116 readings every 5 minutes from 12 to 28 September 2026. After averaging into 15-minute steps, 717 training examples (1 h) and 183 scored test moments.

### 2. Understanding-based questions

**Q6. How did you split training and testing?**
By time, not randomly. Examples whose target is before 23 September train the models; moments from 23 September (23–25 Sep) test them. That is about 80 % training and 20 % testing, but the rule is a date.

**Q7. Why not a random split?**
Neighbouring 15-minute readings are almost the same. A random split would put "tomorrow's" neighbours in training and make the test look better than reality. A time split imitates real use: learn from the past, predict the future.

**Q8. How do you prevent future data leaking into training?**
(1) Every input is from time t or earlier; (2) training uses only examples whose target time is before the test start; (3) scaling and the hour averages are computed from training data only; (4) a test checks that no training target falls in the test period.

**Q9. What happens when data is missing?**
Nothing is filled in. Empty 15-minute steps stay empty; any example or window that touches a gap is dropped. Charts show gaps as grey bands.

**Q10. What does "hour-of-day average" mean exactly?**
For each 15-minute clock slot (96 per day), the average of the training targets at that clock time. It forecasts 14:00 with the average of 14:00–14:14 on the training days.

**Q11. What is a forecast horizon? How many steps is one hour?**
How far ahead we predict. Our step is 15 minutes, so 1 h = 4 steps and 3 h = 12 steps.

**Q12. Why does the hour-of-day average win at 3 hours?**
Three hours ahead, the current reading tells you less than the time of day does, because the greenhouse climate follows the sun. With only 11 training days, the trained models did not learn more than that daily pattern.

### 3. Why-did-you-choose-this questions

**Q13. Why did you use LSTM and GRU?**
They read a sequence of recent hours, which suits time series; literature on greenhouse forecasting (Liu et al., in our report) found GRU accurate. We compared them fairly with simpler models on the same test moments.

**Q14. Why not use only the deep models?**
With about 11 training days, deep models are not guaranteed to win. They did not consistently beat the trees. Keeping baselines and simple models shows whether complexity is justified.

**Q15. Why random forest for air temperature?**
We did not pick it by hand. All models were tested, and the forest had the lowest MAE at 1 h (1.14 °C). Midday heating inside polycarbonate is non-linear, which trees handle well.

**Q16. Why ridge for CO2?**
It had the lowest 1 h error (19.1 ppm). CO2 is noisy, and a smooth weighted trend generalised better than more flexible models.

**Q17. Why is the plant model rule-based and not ML?**
We have no plant measurements (no height, leaf count or biomass), so there is no target to learn from. ML is used where measured targets exist, which is the sensor values.

### 4. Implementation-specific questions

**Q18. Show me the LSTM architecture.**
`ml/models.py`, class `Network` inside `fit_deep`: `torch.nn.LSTM(9, 32, batch_first=True)` then `torch.nn.Linear(32, 1)`, using only the last time step. Input 24 × 9. 5,537 parameters. Adam (lr 0.001), MSE loss, batch 64, up to 300 epochs, early stopping with patience 25.

**Q19. Where are the trained weights?**
The app does not save weights; it retrains in memory and saves results in SQLite. For evidence, the same models were saved on 24 October in `models\` (`.joblib` for scikit-learn, `.pt` for PyTorch), and `models\load_example.py` reloads them.

**Q20. Are results reproducible?**
Ridge, forest and the baselines are deterministic with seed 0 and reproduced exactly. LSTM/GRU also reproduced exactly when saved. Boosted trees can differ slightly between computers (CO2 1 h: 19.82 vs 20.23 ppm).

**Q21. How does the app show uncertainty?**
Each forecast is shown with ± the model's average test error (MAE), and the page says whether the model beat a simple guess by at least 5 %.

**Q22. How is the 3D bed chosen for a day?**
The rules simulate that day. If an exactly built library exists for these conditions it is used; otherwise the closest exported state by growth, health and stress type is shown, and the difference is reported.

### 5. Challenging follow-up questions

**Q23. Your test set is only 3 days. Can you trust the results?**
Only partly. Three days give a fair first check on unseen data, but differences of a few per cent are not meaningful, and the app and report say so. A longer recording is needed.

**Q24. Your LSTM is worse than a random forest. Did you train it badly?**
Not necessarily. With little data, simpler models often generalise better. The LSTM used early stopping and the same test moments. It is an honest result.

**Q25. Can your model generalise to another greenhouse?**
Not verified. It was trained and tested on one bed in one greenhouse in September. A new site would need retraining; the split date is a setting (`DEFAULT_TEST_START`).

**Q26. Is the 3D Digital Twin AI-based?**
No. The 3D bed comes from a rule-based simulation with assumed parameters, labelled Simulated. AI (ML) is used for the climate forecasts.

**Q27. Then is it really a digital twin?**
It is a digital twin in the decision-support sense: it mirrors the recorded greenhouse conditions day by day, shows live readings, forecasts and lets you explore changes safely. It is not fully synchronised: live readings do not drive the 3D bed, and plant state is simulated, not measured. Our report mentions this distinction (Tsaousidis et al.).

**Q28. Why didn't you use R², ROC or a confusion matrix?**
R² is valid for regression and we calculated it for the evidence (for example soil temperature 1 h, R² 0.92), but the app reports MAE and RMSE because they are in real units. ROC and confusion matrices need categories, and we have no classifier, so they do not apply.

**Q29. The plant model says the bed has "low light" stress. Is that true?**
That is what the rules conclude with an assumed optimum of 750 µmol/m²/s against a recorded daylight average of 352. It has not been checked against measured plants. Confirm before the evaluation whether you want to present this as anything more than an illustration.

**Q30. What would you improve with more data?**
A longer test period, a new split date for the new run, retraining and re-comparing models (including TCN from the proposal), calibrating soil moisture, measuring plant height/leaf count to fit or replace the rule parameters, and recording live readings so forecasts start from now.

---
*Cross-references:* where the forecast and scenario charts appear → Document 4; test cases TC-09 to TC-13 → Document 5; open items → *Things to Confirm Before Evaluation*.
