"""Load the saved models and use them on the held-out test days.

Run from the project folder:   python models/load_example.py
It loads one scikit-learn model and one deep model from disk, forecasts the
test moments (23–25 Sep 2026) and prints the average error, so you can show
that the saved files are real, working, trained models.
"""
import sys
from pathlib import Path

import joblib
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "models"))
from buckwheat_twin.config import load_settings      # noqa: E402
from buckwheat_twin.data import load_sensor_data     # noqa: E402
from buckwheat_twin.ml import dataset                # noqa: E402
from save_trained_models import Network              # noqa: E402

series = dataset.regular_series(load_sensor_data(load_settings(ROOT).sensor_root).clean())
TEST_START = dataset.DEFAULT_TEST_START

# 1) random forest, air temperature, 1 hour ahead
saved = joblib.load(ROOT / "models" / "sklearn" / "air_temp_1h_forest.joblib")
split = dataset.split_by_time(dataset.build_examples(series, "air_temp", 4), TEST_START)
# score on the same moments as the report: those the deep models could also forecast
common = split.test.index.intersection(dataset.build_windows(series, "air_temp", 4).moments)
test_rows = split.test.loc[common]
predicted = saved["model"].predict(test_rows[saved["feature_columns"]])
mae = np.mean(np.abs(predicted - test_rows["target"].to_numpy()))
print(f"Random forest, air temperature 1 h: {len(predicted)} test moments, MAE {mae:.2f} °C")
print(f"  trees in the forest: {len(saved['model'].estimators_)}, inputs: {saved['feature_columns']}")

# 2) GRU network, humidity, 1 hour ahead
saved = torch.load(ROOT / "models" / "deep" / "humidity_1h_gru.pt", weights_only=False)
net = Network(saved["kind"], saved["input_size"], saved["hidden_size"])
net.load_state_dict(saved["state_dict"])
net.eval()
windows = dataset.build_windows(series, "humidity", 4)
test = np.flatnonzero(windows.moments >= TEST_START)
x = (windows.inputs[test] - np.array(saved["input_mean"])) / np.array(saved["input_scale"])
with torch.no_grad():
    change = net(torch.tensor(x, dtype=torch.float32)).numpy()
predicted = change * saved["change_scale"] + saved["change_mean"] + windows.current[test]
mae = np.mean(np.abs(predicted - windows.targets[test]))
print(f"GRU network, humidity 1 h: {len(test)} test windows, MAE {mae:.2f} % RH")
print(f"  weights: {sum(p.numel() for p in net.parameters())} parameters, "
      f"layers: {[name for name, _ in net.named_children()]}")
