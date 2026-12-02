"""Forecasts past the end of the recording.

The evaluation (evaluate.py) measures every model on test days it never saw.
This module uses that result: for each measurement and horizon, the model
with the lowest measured error is trained again on every recorded day and
asked to forecast from the latest moment that has six hours of unbroken
readings before it. Each forecast carries the error that model had on the
test days, so the uncertainty shown is measured, not guessed.

A "typical day" is also given for the next 24 hours: the average of all
recorded days at each time of day. It does not use the latest readings, so
its error does not grow with time ahead; its band is the error the
hour-of-day average had on the test days.

Nothing here is checked against later readings unless they exist. When the
forecast falls in a period the logger did not record, it cannot be checked.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import dataset, models

TYPICAL_HOURS = 24
RECENT_HOURS = 24
VALUE_COLUMNS = ["target", "part", "horizon_hours", "model", "time", "value", "error", "actual"]


@dataclass(frozen=True)
class ForwardForecast:
    origin: pd.Timestamp | None       # the moment the forecasts start from
    last_reading: pd.Timestamp | None
    values: pd.DataFrame              # VALUE_COLUMNS; part is "recent", "model" or "typical"
    notes: tuple[str, ...]

    def part(self, target: str, part: str) -> pd.DataFrame:
        rows = self.values[(self.values["target"] == target) & (self.values["part"] == part)]
        return rows.sort_values(["time"]).reset_index(drop=True)


def latest_origin(series: pd.DataFrame, steps: int = dataset.WINDOW_STEPS) -> pd.Timestamp | None:
    """The latest moment with `steps` complete steps in a row up to it."""
    run = dataset.complete_run_lengths(series)
    ready = np.flatnonzero(run >= steps)
    return None if len(ready) == 0 else series.index[ready[-1]]


def _slot_means(values: pd.Series) -> pd.Series:
    slots = values.index.hour * dataset.STEPS_PER_HOUR + values.index.minute // 15
    return values.groupby(slots).mean()


def _best_model(metrics: pd.DataFrame, target: str, hours: int, deep: bool) -> pd.Series | None:
    rows = metrics[(metrics["target"] == target) & (metrics["horizon_hours"] == hours)]
    if not deep:
        rows = rows[rows["kind"] != "Deep learning"]
    return None if rows.empty else rows.sort_values("mae").iloc[0]


def _forecast_one(key: str, series: pd.DataFrame, target: str, steps: int,
                  origin: pd.Timestamp) -> float | None:
    """Train `key` on every recorded example and forecast `steps` ahead of origin."""
    if models.MODEL_BY_KEY[key].kind == "Deep learning":
        windows = dataset.build_windows(series, target, steps)
        train = np.flatnonzero(windows.target_times <= origin)
        if len(train) < 20:
            return None
        predict = models.fit_deep(key, windows, train)
        inputs, current = dataset.window_at(series, target, origin)
        return float(predict(inputs, current)[0])
    features = dataset.build_features(series, target, steps)
    examples = features.dropna()
    examples = examples[examples["target_time"] <= origin]
    row = features.loc[[origin]].drop(columns="target")
    if examples.empty or row.drop(columns="target_time").isna().any(axis=None):
        return None
    split = dataset.Split(train=examples, test=row, test_start=origin)
    return float(models.predict_tabular(key, split, target).iloc[0])


def forward_forecast(clean: pd.DataFrame, metrics: pd.DataFrame,
                     targets: tuple[str, ...] = tuple(dataset.TARGETS),
                     horizons: tuple[int, ...] = dataset.HORIZONS_HOURS,
                     include_deep: bool = True,
                     progress: Callable[[int, int, str], None] | None = None) -> ForwardForecast:
    series = dataset.regular_series(clean)
    # the tree models need the last 3 hours unbroken, the networks the last 6
    origin = latest_origin(series, max(dataset.TARGET_LAGS) + 1)
    last_reading = None if clean.empty else pd.Timestamp(clean["timestamp"].max())
    if origin is None or metrics.empty:
        return ForwardForecast(origin, last_reading, pd.DataFrame(columns=VALUE_COLUMNS),
                               ("No six-hour run of complete readings, or no evaluation, "
                                "so nothing could be forecast.",))
    deep = include_deep and models.deep_learning_available() and latest_origin(series) == origin
    step = pd.Timedelta(dataset.STEP)
    rows, notes = [], []
    if last_reading is not None and last_reading - origin > pd.Timedelta(hours=1):
        notes.append(f"The last reading is at {last_reading:%d %B %H:%M}, but too few unbroken "
                     f"readings lead up to it, so forecasts start from {origin:%d %B %H:%M}.")
    for number, target in enumerate(targets):
        if progress:
            progress(number, len(targets), dataset.TARGETS[target][0])
        values = series[target]

        recent = values[(values.index > origin - pd.Timedelta(hours=RECENT_HOURS))
                        & (values.index <= origin)].dropna()
        rows += [{"target": target, "part": "recent", "horizon_hours": 0, "model": "",
                  "time": time, "value": float(value), "error": np.nan, "actual": float(value)}
                 for time, value in recent.items()]

        for hours in horizons:
            best = _best_model(metrics, target, hours, deep)
            if best is None:
                continue
            steps = hours * dataset.STEPS_PER_HOUR
            value = _forecast_one(best["model"], series, target, steps, origin)
            if value is None:
                notes.append(f"{dataset.TARGETS[target][0]} {hours} h: not enough data to forecast.")
                continue
            when = origin + step * steps
            actual = values.get(when, np.nan)
            rows.append({"target": target, "part": "model", "horizon_hours": hours,
                         "model": best["model"], "time": when, "value": value,
                         "error": float(best["mae"]), "actual": float(actual)})

        typical_rows = metrics[(metrics["target"] == target) & (metrics["model"] == "hour_average")]
        if not typical_rows.empty:
            error = float(typical_rows.sort_values("horizon_hours").iloc[-1]["mae"])
            table = _slot_means(values.dropna())
            times = pd.date_range(origin + step, periods=TYPICAL_HOURS * dataset.STEPS_PER_HOUR, freq=step)
            slots = times.hour * dataset.STEPS_PER_HOUR + times.minute // 15
            for time, slot in zip(times, slots):
                if slot in table.index:
                    rows.append({"target": target, "part": "typical", "horizon_hours": 0,
                                 "model": "hour_average", "time": time,
                                 "value": float(table[slot]), "error": error,
                                 "actual": float(values.get(time, np.nan))})
    if progress:
        progress(len(targets), len(targets), "done")
    frame = pd.DataFrame(rows, columns=VALUE_COLUMNS)
    return ForwardForecast(origin, last_reading, frame, tuple(notes))


def forward_sentence(forward: ForwardForecast, target: str) -> str:
    """Plain-language description of the forecasts for one measurement."""
    if forward.origin is None:
        return "No forecast has been made."
    label, unit = dataset.TARGETS[target]
    points = forward.part(target, "model")
    parts = []
    for point in points.itertuples():
        phrase = models.MODEL_BY_KEY[point.model].phrase
        parts.append(f"{point.horizon_hours} h ahead, {phrase} forecasts {point.value:.1f} {unit} "
                     f"(average error on the test days ±{point.error:.2f})")
    text = f"From {forward.origin:%d %B %H:%M}: " + "; ".join(parts) + "." if parts else \
        f"No model forecast could be made for {label.lower()}."
    if len(points) and points["actual"].isna().all():
        text += " The logger recorded nothing at those times, so they cannot be checked."
    elif len(points):
        checked = points.dropna(subset=["actual"])
        text += " Recorded: " + ", ".join(f"{row.actual:.1f} {unit} at {row.time:%H:%M}"
                                          for row in checked.itertuples()) + "."
    return text
