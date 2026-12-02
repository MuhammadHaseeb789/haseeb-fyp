"""Load the saved models and use them on the held-out test days.

Run from the project folder:   python models/load_example.py
It loads a climate random forest and a GRU from disk, forecasts the test moments
(the last quarter of the recorded days) and prints the average error; then it
loads the growth model and runs the plants through the held-out days. This
shows that the saved files are real, working, trained models.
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
TEST_START = dataset.default_test_start(series)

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

# 3) growth model: plant height, leaves and branches, run day by day through the held-out days
import pandas as pd                                    # noqa: E402
from buckwheat_twin.analysis import science            # noqa: E402
from buckwheat_twin.ml import growth                   # noqa: E402

settings = load_settings(ROOT)
sheet = growth.load_sheet(growth.find_sheet(settings))
height = joblib.load(ROOT / "models" / "growth" / "growth_height.joblib")
sowing = pd.Timestamp(height["sowing_date"])
first, last = (pd.Timestamp(d) for d in height["holdout"])
conditions = science.with_totals(science.daily_table(load_sensor_data(settings.sensor_root).clean()), sowing)
model = growth.GrowthModel(models={name: joblib.load(ROOT / "models" / "growth" / f"growth_{name}.joblib")["model"]
                                   for name in growth.MEASURES})
start = first - pd.Timedelta(days=1)
state = {name: float(sheet.at[start, name]) for name in growth.MEASURES}
state["cum_gdd"] = float(conditions.at[start, "cum_gdd"])
path = model.run(state, conditions.loc[first:last])
for name in growth.MEASURES:
    mae = np.mean(np.abs(path[name] - sheet.loc[path.index, name]))
    saved = joblib.load(ROOT / "models" / "growth" / f"growth_{name}.joblib")
    print(f"Growth model, {name}: run from the saved files through {first:%d %b}-{last:%d %b}, MAE {mae:.2f} "
          f"(the saved model has seen every day; its test error on these days, trained without them, "
          f"was {saved['holdout_mae']:.2f})")
