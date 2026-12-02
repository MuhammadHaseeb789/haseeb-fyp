# Saved forecasting models

The Buckwheat Twin trains its forecasting models in memory when **Train and evaluate**
is pressed and stores only their results in `app_data/twin.sqlite3`. This folder holds
the same trained models as files, so they can be opened, inspected and reloaded.

They were trained with the project's own code (`src/buckwheat_twin/ml`), the same
settings and seed (0), on the same data: the September 2026 recording in
`dataset/data/data`, training on the days before **23 Sep 2026** and testing on the
held-out days 23–25 Sep 2026 (183 test moments at 1 h, 160 at 3 h).

| Folder | Contents | Format |
|---|---|---|
| `sklearn/` | ridge regression, random forest, boosted trees: 4 measurements × 2 horizons = 24 files | joblib (model + input column names) |
| `deep/` | LSTM and GRU networks: 16 files | PyTorch `.pt` (weights, input scaling, settings) |
| `baselines/` | hour-of-day average tables: 8 files | JSON |
| `manifest.json` | every file with its training data, test error, SHA-256 checksum and library versions | JSON |
| `saved_models_test_errors.csv` | test MAE of each saved file next to the MAE stored by the app | CSV |
| `save_trained_models.py` | the script that trained and saved these files | Python |
| `load_example.py` | loads a random forest and a GRU from disk and scores them on the test days | Python |

File names: `<measurement>_<hours>h_<model>`, e.g. `air_temp_1h_forest.joblib`,
`humidity_1h_gru.pt`. Measurements: air_temp, humidity, soil_temp_1 (soil temperature,
probe 1) and co2.

## Check that the files are real trained models

From the project folder:

    python models\load_example.py

Expected output: random forest, air temperature 1 h: MAE 1.14 °C; GRU, humidity 1 h:
MAE 2.97 % RH. These are the results reported in Chapter 8.

## Agreement with the app's stored results

These files were produced on 24 Oct 2026 (Python 3.13, PyTorch 2.14.1,
scikit-learn 1.9.1) and load in the project environment. Each saved file was reloaded
from disk and scored on the test days: 43 of the 48 match the app's stored test error
(16 Oct 2026 run) to four decimal places, including all 16 LSTM and GRU networks.
Five boosted-trees files differ slightly (largest: CO₂ 1 h, 19.82 against 20.23 ppm),
because that algorithm's multi-threaded arithmetic is not bit-identical between
computers. The figures in the report are the app's stored ones; running
`save_trained_models.py` on the project computer regenerates the files there.

## Regenerate

    python models\save_trained_models.py

This rewrites only the files in this folder (about 1.5 minutes). It does not change
the dataset, the database or the application.
