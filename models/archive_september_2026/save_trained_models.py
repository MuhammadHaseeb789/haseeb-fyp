"""Save the trained forecasting models of the Buckwheat Twin as files.

The application trains its models in memory each time "Train and evaluate" is
pressed and stores only their results. This script trains the SAME models, with
the SAME code, settings, seed and training days (everything before 23 Sep 2026),
and writes them to disk so they can be inspected and reloaded:

  models/sklearn/<target>_<h>h_<model>.joblib   ridge, random forest, boosted trees
  models/deep/<target>_<h>h_<model>.pt          LSTM and GRU (weights + scaling)
  models/baselines/<target>_<h>h_hour_average.json
  models/manifest.json                          what each file is, and its test error

Every saved model is reloaded from disk and scored on the held-out test days.
Its error is compared with the error stored by the app in app_data/twin.sqlite3.

Run from the project folder (nothing else in the project is changed):
    python models/save_trained_models.py
"""
from __future__ import annotations

import hashlib, inspect, json, sqlite3, sys
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
OUT = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else ROOT / "models"
DB = Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else ROOT / "app_data" / "twin.sqlite3"
sys.path.insert(0, str(ROOT / "src"))

from buckwheat_twin.config import load_settings          # noqa: E402
from buckwheat_twin.data import load_sensor_data          # noqa: E402
from buckwheat_twin.ml import dataset, models             # noqa: E402

import torch                                               # noqa: E402
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor  # noqa: E402
from sklearn.linear_model import Ridge                     # noqa: E402
from sklearn.pipeline import make_pipeline                 # noqa: E402
from sklearn.preprocessing import StandardScaler          # noqa: E402

TEST_START = dataset.DEFAULT_TEST_START
SKLEARN = {  # identical to ml/models.py, predict_tabular
    "linear": lambda: make_pipeline(StandardScaler(), Ridge(alpha=1.0)),
    "forest": lambda: RandomForestRegressor(n_estimators=300, min_samples_leaf=3, random_state=models.SEED, n_jobs=-1),
    "boosted": lambda: HistGradientBoostingRegressor(random_state=models.SEED),
}


class Network(torch.nn.Module):
    """Same network as ml/models.py, fit_deep: one recurrent layer of 32 units and a linear output."""
    def __init__(self, kind: str, features: int, hidden: int = 32):
        super().__init__()
        layer = torch.nn.LSTM if kind == "lstm" else torch.nn.GRU
        self.recurrent = layer(features, hidden, batch_first=True)
        self.output = torch.nn.Linear(hidden, 1)

    def forward(self, x):
        sequence, _ = self.recurrent(x)
        return self.output(sequence[:, -1]).squeeze(-1)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    settings = load_settings(ROOT)
    clean = load_sensor_data(settings.sensor_root).clean()
    series = dataset.regular_series(clean)
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    stored = pd.read_sql_query("SELECT * FROM forecast_metrics", con)
    stored_pred = pd.read_sql_query("SELECT target, horizon_hours, model, time FROM forecast_predictions", con,
                                    parse_dates=["time"])
    run = pd.read_sql_query("SELECT * FROM forecast_runs", con).iloc[0]
    for sub in ("sklearn", "deep", "baselines"):
        (OUT / sub).mkdir(parents=True, exist_ok=True)

    entries = []
    for target in dataset.TARGETS:
        unit = dataset.TARGETS[target][1]
        for hours in dataset.HORIZONS_HOURS:
            steps = hours * dataset.STEPS_PER_HOUR
            split = dataset.split_by_time(dataset.build_examples(series, target, steps), TEST_START)
            cols = split.feature_columns
            # the test moments every model was scored on (same as the app's evaluation)
            times = stored_pred[(stored_pred.target == target) & (stored_pred.horizon_hours == hours)
                                & (stored_pred.model == "last_value")]["time"]
            moments = pd.DatetimeIndex(times) - pd.Timedelta(dataset.STEP) * steps
            truth = split.test.loc[moments, "target"].to_numpy()

            def record(key, path, predicted, extra):
                mae = float(np.mean(np.abs(predicted - truth)))
                rmse = float(np.sqrt(np.mean((predicted - truth) ** 2)))
                ref = stored[(stored.target == target) & (stored.horizon_hours == hours) & (stored.model == key)]
                entries.append({
                    "file": path.relative_to(OUT).as_posix(), "model": models.MODEL_BY_KEY[key].name,
                    "type": models.MODEL_BY_KEY[key].kind, "target": target,
                    "measurement": dataset.TARGETS[target][0], "unit": unit, "horizon_hours": hours,
                    "trained_on": f"examples with target time before {TEST_START:%Y-%m-%d}",
                    "test_moments": int(len(truth)),
                    "test_mae_saved_model": round(mae, 4), "test_rmse_saved_model": round(rmse, 4),
                    "test_mae_stored_by_app": round(float(ref["mae"].iloc[0]), 4) if len(ref) else None,
                    "sha256": sha256(path), **extra})

            # scikit-learn models
            for key, make in SKLEARN.items():
                model = make().fit(split.train[cols], split.train["target"])
                path = OUT / "sklearn" / f"{target}_{hours}h_{key}.joblib"
                joblib.dump({"model": model, "feature_columns": cols, "target": target, "horizon_hours": hours,
                             "unit": unit, "test_start": str(TEST_START.date())}, path, compress=3)
                reloaded = joblib.load(path)
                predicted = reloaded["model"].predict(split.test.loc[moments, cols])
                record(key, path, predicted, {"training_examples": int(len(split.train)), "features": cols})

            # hour-of-day average baseline: a 96-slot table learned from the training days
            slots = pd.to_datetime(split.train["target_time"])
            slots = slots.dt.hour * dataset.STEPS_PER_HOUR + slots.dt.minute // 15
            table = split.train.groupby(slots.to_numpy())["target"].mean()
            path = OUT / "baselines" / f"{target}_{hours}h_hour_average.json"
            path.write_text(json.dumps({"description": "average of the training days for each 15-minute slot of the day",
                                        "unit": unit, "slot_minutes": 15,
                                        "values": {int(k): float(v) for k, v in table.items()}}, indent=1))
            tt = pd.to_datetime(split.test.loc[moments, "target_time"])
            saved_table = {int(k): v for k, v in json.loads(path.read_text())["values"].items()}
            predicted = (tt.dt.hour * dataset.STEPS_PER_HOUR + tt.dt.minute // 15).map(saved_table).to_numpy()
            record("hour_average", path, predicted, {"training_examples": int(len(split.train))})

            # LSTM and GRU: trained by the app's own fit_deep, weights taken from the trained network
            windows = dataset.build_windows(series, target, steps)
            train = np.flatnonzero(windows.target_times < TEST_START)
            for key in ("lstm", "gru"):
                predict = models.fit_deep(key, windows, train)
                state = inspect.getclosurevars(predict).nonlocals
                net = state["network"]
                path = OUT / "deep" / f"{target}_{hours}h_{key}.pt"
                torch.save({"kind": key, "hidden_size": 32, "input_size": int(windows.inputs.shape[2]),
                            "window_steps": dataset.WINDOW_STEPS, "step": dataset.STEP,
                            "input_features": list(dataset.FEATURE_SENSORS) + ["hour_sin", "hour_cos"],
                            "state_dict": net.state_dict(),
                            "input_mean": state["mean"].tolist(), "input_scale": state["scale"].tolist(),
                            "change_mean": float(state["change_mean"]), "change_scale": float(state["change_scale"]),
                            "predicts": "change from the current value, scaled; see load_example.py",
                            "target": target, "horizon_hours": hours, "unit": unit,
                            "test_start": str(TEST_START.date())}, path)
                # reload from disk and predict the test moments
                saved = torch.load(path, weights_only=False)
                reloaded = Network(key, saved["input_size"], saved["hidden_size"])
                reloaded.load_state_dict(saved["state_dict"]); reloaded.eval()
                position = {m: i for i, m in enumerate(windows.moments)}
                idx = [position[m] for m in moments]
                x = (windows.inputs[idx] - np.array(saved["input_mean"])) / np.array(saved["input_scale"])
                with torch.no_grad():
                    change = reloaded(torch.tensor(x, dtype=torch.float32)).numpy()
                predicted = change * saved["change_scale"] + saved["change_mean"] + windows.current[idx]
                held_out = max(1, int(len(train) * 0.15))
                record(key, path, predicted.astype("float64"),
                       {"training_windows": int(len(train) - held_out), "validation_windows": int(held_out)})
            print(f"saved {target} {hours} h")

    manifest = {"created": datetime.now().isoformat(timespec="seconds"),
                "dataset": "dataset/data/data (September 2026 recording, 16 daily CSV files)",
                "split": f"chronological: training before {TEST_START:%d %b %Y}, test from {TEST_START:%d %b %Y}",
                "seed": models.SEED, "compared_with_app_run": str(run["created"]),
                "versions": {"python": sys.version.split()[0], "torch": torch.__version__,
                             "scikit-learn": __import__("sklearn").__version__, "numpy": np.__version__,
                             "pandas": pd.__version__},
                "models": entries}
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1))
    table = pd.DataFrame(entries)[["measurement", "horizon_hours", "model", "test_mae_saved_model",
                                   "test_mae_stored_by_app", "file"]]
    table.to_csv(OUT / "saved_models_test_errors.csv", index=False)
    print(table.to_string(index=False))


if __name__ == "__main__":
    main()
