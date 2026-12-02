# Crop models, live forecasting, yield and the walk-in 3D twin (29 Nov 2026)

## New pages

| Page | What it shows |
|---|---|
| **AI Decisions** (Monitor) | What to do now (fans, shading, watering, grow light, pollination, harvest date), each with its reasons, expected effect and confidence. Recomputed with every live reading. |
| **Plant Science** (Analyse) | VPD now, DLI, growing degree days since sowing, crop stage; season charts with comfort bands. |
| **Crop Timeline** (Predict) | Sowing → today → 30 days ahead on one slider: plants, climate, flowers and the camera photo of any day. |
| **Scenario Lab** (Predict) | Three parts on one page: *What-if from today* (change temperature, humidity, daylight, grow-light hours or soil moisture from today; the growth model compares plants, harvest date and yield with and without the change), *Scenario simulation* (the original rule-based scenario engine, unchanged) and *3D scenario bed* (the bed that engine produces, with playback). |
| **Flowers & Yield** (Predict) | Flower clusters counted in every photo (camera + front/back/left/right side photos), the seed-yield estimate and its settings. |
| **3D Digital Twin** | The full walk-in greenhouse (`web_twin3d`) inside the app: fans, grow light and sensor cards follow the live readings; the plants grow as the growth model predicts for the chosen day. |

Live Monitoring also shows **soil pH and EC** (µS/cm) beside N, P and K; both are stored with every live reading.

A full page-by-page guide is in the Docs artifact "Buckwheat Twin — How Each Page Works". Saved model files are in `models/` (see `models/README.md`).

## Formulas

* **VPD** (kPa) = 0.6108·e^(17.27T/(T+237.3)) × (1 − RH/100)
* **DLI** (mol/m²/day) = mean PAR (µmol/m²/s) × 86 400 / 1 000 000
* **GDD** (°C·day) = Σ (min(max(T, 7), 30) − 7) × share of the day; summed from sowing.
  Stages: emergence < 80, vegetative < 250, branching < 450, flowering < 900, seed filling < 1250, ripening.

## Growth model (`ml/growth.py`)

Trained on `dataset/buckwheat_daily_growth.csv` and the daily weather from the sensors. For each day it
learns the growth of height, leaves and branches from the plants' state that morning and the day's
GDD, DLI, VPD, soil moisture and top temperature (gradient-boosted trees with monotonic constraints:
more heat or light never means less growth; drier air or soil never means more). Run day by day it
follows the crop through recorded, forecast or what-if weather. Accuracy is measured on the last 10
days of the sheet, which the model does not train on.

## Live values and forecasting

Every live reading is now stored in `app_data/twin.sqlite3` (table `live_readings`). The climate
forecasts start from the newest readings, live ones included, and are refreshed every five minutes
while live readings arrive. The test period of the model evaluation is now the last quarter of the
recorded days.

## Yield (`analysis/flowers.py`, `analysis/yield_model.py`)

Clusters on the bed (camera count ÷ share visible from above; side photos fill days without a camera
count) → flowers opened (× flowers per cluster per day) → seeds (× seed set, lowered above 30 °C) →
grams (× 1000-seed weight 29 g / 1000). All parameters can be changed on the Flowers & Yield page.
Photos are read once in the background and the counts are kept in the database.

## Settings

`config.toml` may set `side_image_root` under `[paths]`; by default the app uses
`dataset/side angle images`. `sensor_root` now defaults to `dataset/data`.
