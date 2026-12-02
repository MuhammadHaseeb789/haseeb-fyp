"""Train every model on the earlier days and measure it on the later days.

All models are scored on the same test moments (those every model could
forecast), so their errors can be compared directly. The test period is
short, so small differences between models should not be over-read.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import dataset, models

METRIC_COLUMNS = ["target", "horizon_hours", "model", "kind", "mae", "rmse",
                  "skill_vs_last_value", "skill_vs_hour_average", "n_train", "n_test"]
PREDICTION_COLUMNS = ["target", "horizon_hours", "model", "time", "actual", "predicted"]


@dataclass(frozen=True)
class Evaluation:
    metrics: pd.DataFrame
    predictions: pd.DataFrame
    test_start: pd.Timestamp
    deep_learning: bool
    notes: tuple[str, ...]


def evaluate(clean: pd.DataFrame,
             targets: tuple[str, ...] = tuple(dataset.TARGETS),
             horizons: tuple[int, ...] = dataset.HORIZONS_HOURS,
             test_start: pd.Timestamp | None = None,
             include_deep: bool = True,
             progress: Callable[[int, int, str], None] | None = None) -> Evaluation:
    series = dataset.regular_series(clean)
    if test_start is None:
        test_start = dataset.default_test_start(series)
    deep = include_deep and models.deep_learning_available()
    keys = [m.key for m in models.MODELS if deep or m.kind != "Deep learning"]
    jobs = [(t, h) for t in targets for h in horizons]
    metric_rows, prediction_parts, notes = [], [], []
    if include_deep and not deep:
        notes.append("PyTorch is not installed, so the LSTM and GRU networks were not trained.")
    for number, (target, hours) in enumerate(jobs, start=1):
        if progress:
            progress(number - 1, len(jobs), f"{dataset.TARGETS[target][0]}, {hours} h ahead")
        steps = hours * dataset.STEPS_PER_HOUR
        split = dataset.split_by_time(dataset.build_examples(series, target, steps), test_start)
        if split.train.empty or split.test.empty:
            notes.append(f"{target} {hours} h: not enough data before or after {test_start:%d %b}.")
            continue
        windows = dataset.build_windows(series, target, steps) if deep else None
        predictions = {}
        for key in keys:
            if models.MODEL_BY_KEY[key].kind == "Deep learning":
                predictions[key] = models.predict_deep(key, windows, test_start)
            else:
                predictions[key] = models.predict_tabular(key, split, target)
        actual = split.test["target"]
        common = actual.index
        for values in predictions.values():
            common = common.intersection(values.dropna().index)
        if len(common) == 0:
            notes.append(f"{target} {hours} h: no test moment could be forecast by every model.")
            continue
        truth = actual.loc[common]
        errors = {key: (values.loc[common] - truth).to_numpy() for key, values in predictions.items()}
        mae = {key: float(np.mean(np.abs(e))) for key, e in errors.items()}
        for key, error in errors.items():
            info = models.MODEL_BY_KEY[key]
            metric_rows.append({
                "target": target, "horizon_hours": hours, "model": key, "kind": info.kind,
                "mae": mae[key], "rmse": float(np.sqrt(np.mean(error ** 2))),
                "skill_vs_last_value": 1 - mae[key] / mae["last_value"] if mae["last_value"] else np.nan,
                "skill_vs_hour_average": 1 - mae[key] / mae["hour_average"] if mae["hour_average"] else np.nan,
                "n_train": len(split.train), "n_test": len(common)})
            prediction_parts.append(pd.DataFrame({
                "target": target, "horizon_hours": hours, "model": key,
                "time": common + pd.Timedelta(dataset.STEP) * steps,
                "actual": truth.to_numpy(), "predicted": predictions[key].loc[common].to_numpy()}))
    if progress:
        progress(len(jobs), len(jobs), "done")
    metrics = pd.DataFrame(metric_rows, columns=METRIC_COLUMNS)
    predictions = (pd.concat(prediction_parts, ignore_index=True) if prediction_parts
                   else pd.DataFrame(columns=PREDICTION_COLUMNS))
    return Evaluation(metrics, predictions, test_start, deep, tuple(notes))


def summary_sentence(metrics: pd.DataFrame, target: str, hours: int) -> str:
    """Plain-language result for one target and horizon."""
    rows = metrics[(metrics["target"] == target) & (metrics["horizon_hours"] == hours)]
    if rows.empty:
        return "No results for this choice."
    unit = dataset.TARGETS[target][1]
    best = rows.sort_values("mae").iloc[0]
    baseline = rows[rows["kind"] == "Baseline"].sort_values("mae").iloc[0]
    best_phrase = models.MODEL_BY_KEY[best["model"]].phrase
    base_phrase = models.MODEL_BY_KEY[baseline["model"]].phrase
    moments = f"measured on {int(best['n_test'])} test moments"
    if best["kind"] == "Baseline":
        return (f"{hours} h ahead, no trained model beat the simple forecasts. Best was "
                f"{best_phrase}, with an average error of {best['mae']:.2f} {unit}, {moments}.")
    gain = 1 - best["mae"] / baseline["mae"]
    text = (f"{hours} h ahead, {best_phrase} had the lowest average error, {best['mae']:.2f} {unit}: "
            f"{gain:.0%} below the best simple forecast ({base_phrase}, {baseline['mae']:.2f} {unit}), "
            f"{moments}.")
    if gain < 0.05:
        text += " A difference this small is within what a short test period can produce by chance."
    return text
