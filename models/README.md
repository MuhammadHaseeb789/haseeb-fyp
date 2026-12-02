# Saved models

The Buckwheat Twin trains its models in memory and stores only their results in
`app_data/twin.sqlite3`. This folder holds the same trained models as files, so they can
be opened, inspected and reloaded. They were trained with the project's own code
(`src/buckwheat_twin`), the same settings and seed (0), on the recorded dataset
`dataset/data` (6 Oct – 27 Nov 2026) and the daily growth sheet
`dataset/buckwheat_daily_growth.csv`.

| Folder / file | Contents | Format |
|---|---|---|
| `sklearn/` | climate forecasts: ridge regression, random forest, boosted trees — 4 measurements × 2 horizons = 24 files | joblib (model + input column names) |
| `deep/` | climate forecasts: LSTM and GRU networks — 16 files | PyTorch `.pt` (weights, input scaling, settings) |
| `baselines/` | hour-of-day average tables — 8 files | JSON |
| `growth/growth_height.joblib`, `growth_leaves.joblib`, `growth_branches.joblib` | the growth model: one gradient-boosted tree ensemble per measure, predicting one day's growth from the morning state and the day's weather | joblib (model, feature names, monotonic constraints, held-out error) |
| `growth/training_days.csv` | the daily examples the growth model learnt from (state, weather, growth) | CSV |
| `yield/yield_parameters.json` | the yield estimate's parameters (plants, visibility, flowers per cluster, seed set, 1000-seed weight, fade, midday hours) | JSON |
| `yield/flower_detection.json` | the flower-counting settings for the top camera and the side photos | JSON |
| `manifest.json` | every file with its training data, test error, SHA-256 checksum and library versions | JSON |
| `saved_models_test_errors.csv` | climate: test MAE of each saved file next to the MAE the app stored | CSV |
| `growth_model_errors.csv` | growth: error on the 10 held-out days of the growth sheet | CSV |
| `save_trained_models.py` | the script that trained and saved these files | Python |
| `load_example.py` | loads a random forest, a GRU and the growth model from disk and scores them | Python |
| `archive_september_2026/` | the earlier files trained on the September 2026 recording (used in the report's Chapter 8), unchanged | as above |

File names: `<measurement>_<hours>h_<model>`, e.g. `air_temp_1h_forest.joblib`,
`humidity_1h_gru.pt`. Measurements: air_temp, humidity, soil_temp_1 (soil temperature,
probe 1) and co2.

## How the models were tested

* **Climate:** days in time order; the first three quarters train, the last quarter tests
  (days the models never saw). Each saved file is reloaded from disk and scored on the
  test moments.
* **Growth:** trained without the last 10 days of the growth sheet, then run day by day
  through them from the day before, using the recorded weather; the error is on those
  days. The saved files are then trained on every day.

## Check that the files are real trained models

From the project folder:

    python models\load_example.py

## Regenerate

    python models\save_trained_models.py

This rewrites only the files in this folder (a few minutes). It does not change the
dataset, the database or the application. Boosted-tree results can differ in the last
decimals between computers (multi-threaded arithmetic).
