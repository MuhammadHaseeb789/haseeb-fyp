"""Turn the readings into a regular time series and into training examples.

Rules that keep the evaluation honest:
  * Readings are averaged into 15-minute steps. Logging gaps stay empty and
    are never filled in, so no example is built from invented values.
  * Every input of an example comes from its own moment or earlier; the
    target lies `horizon` steps later.
  * Days are split in time order: earlier days for training, later days for
    testing. Nothing computed from the test days is used in training.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

STEP = "15min"
STEPS_PER_HOUR = 4
FEATURE_SENSORS = ("air_temp", "humidity", "soil_temp_1", "soil_moisture_1", "co2", "par",
                   "nitrogen")            # nitrogen stands for the whole NPK probe (one signal)
TARGETS = {                                # target column: label and unit for the interface
    "air_temp": ("Air temperature", "°C"),
    "humidity": ("Relative humidity", "% RH"),
    "soil_temp_1": ("Soil temperature", "°C"),
    "co2": ("Carbon dioxide", "ppm"),
}
HORIZONS_HOURS = (1, 3)
TARGET_LAGS = (1, 2, 4, 12)               # steps back: 15 min, 30 min, 1 h, 3 h
DEFAULT_TEST_START = pd.Timestamp("2026-09-23")


def regular_series(clean: pd.DataFrame) -> pd.DataFrame:
    """Readings averaged into 15-minute steps; steps with no reading stay empty."""
    frame = clean.set_index("timestamp")[list(FEATURE_SENSORS)]
    return frame.resample(STEP).mean()


def time_of_day(index: pd.DatetimeIndex) -> pd.DataFrame:
    hours = index.hour + index.minute / 60
    angle = 2 * np.pi * hours / 24
    return pd.DataFrame({"hour_sin": np.sin(angle), "hour_cos": np.cos(angle)}, index=index)


def build_examples(series: pd.DataFrame, target: str, horizon_steps: int) -> pd.DataFrame:
    """One row per moment t: inputs known at t, and the target at t + horizon.

    Rows with any missing input or a missing target are dropped."""
    return build_features(series, target, horizon_steps).dropna()


def build_features(series: pd.DataFrame, target: str, horizon_steps: int) -> pd.DataFrame:
    """Like build_examples, but every moment is kept, so the inputs of a moment
    whose future is unknown (the end of the recording) can be used to forecast."""
    columns = {}
    for sensor in FEATURE_SENSORS:
        columns[f"{sensor}_now"] = series[sensor]
    for lag in TARGET_LAGS:
        columns[f"{target}_lag{lag}"] = series[target].shift(lag)
    columns[f"{target}_mean_1h"] = series[target].rolling(STEPS_PER_HOUR, min_periods=STEPS_PER_HOUR).mean()
    examples = pd.DataFrame(columns, index=series.index)
    future_index = series.index + pd.Timedelta(STEP) * horizon_steps
    clock = time_of_day(pd.DatetimeIndex(future_index))
    examples["target_hour_sin"] = clock["hour_sin"].to_numpy()
    examples["target_hour_cos"] = clock["hour_cos"].to_numpy()
    examples["target"] = series[target].shift(-horizon_steps)
    examples["target_time"] = future_index
    return examples


@dataclass(frozen=True)
class Split:
    train: pd.DataFrame
    test: pd.DataFrame
    test_start: pd.Timestamp

    @property
    def feature_columns(self) -> list[str]:
        return [c for c in self.train.columns if c not in ("target", "target_time")]


def default_test_start(series: pd.DataFrame, share: float = 0.75) -> pd.Timestamp:
    """The day that splits the recording: the last quarter of the days is for testing."""
    days = pd.DatetimeIndex(series.index).normalize().unique().sort_values()
    if len(days) < 4:
        return DEFAULT_TEST_START
    return days[min(len(days) - 1, int(len(days) * share))]


def split_by_time(examples: pd.DataFrame, test_start: pd.Timestamp = DEFAULT_TEST_START) -> Split:
    """Training uses examples whose TARGET lies before test_start, so no
    training target falls inside the test period."""
    train = examples[examples["target_time"] < test_start]
    test = examples[examples.index >= test_start]
    return Split(train=train, test=test, test_start=test_start)


WINDOW_STEPS = 24                          # the deep models see the last 6 hours


@dataclass(frozen=True)
class Windows:
    """Sequences for the deep models: inputs (n, steps, features), the target
    value at t + horizon, the target's value at t, and the moments t."""
    inputs: np.ndarray
    targets: np.ndarray
    current: np.ndarray
    moments: pd.DatetimeIndex
    target_times: pd.DatetimeIndex


def _window_features(series: pd.DataFrame) -> np.ndarray:
    features = pd.concat([series[list(FEATURE_SENSORS)], time_of_day(series.index)], axis=1)
    return features.to_numpy(np.float32)


def complete_run_lengths(series: pd.DataFrame) -> np.ndarray:
    """For each step, how many steps in a row up to it have every input."""
    complete = ~np.isnan(_window_features(series)).any(axis=1)
    run = np.zeros(len(complete), dtype=int)
    for i, ok in enumerate(complete):
        run[i] = (run[i - 1] + 1 if i else 1) if ok else 0
    return run


def window_at(series: pd.DataFrame, target: str, moment: pd.Timestamp,
              steps: int = WINDOW_STEPS) -> tuple[np.ndarray, np.ndarray]:
    """The deep models' input window ending at `moment`, and the target's value then."""
    position = series.index.get_loc(moment)
    values = _window_features(series)[position - steps + 1:position + 1]
    current = series[target].to_numpy(np.float32)[position:position + 1]
    return values[np.newaxis], current


def build_windows(series: pd.DataFrame, target: str, horizon_steps: int,
                  steps: int = WINDOW_STEPS) -> Windows:
    """Every complete run of `steps` readings, paired with the target later on.
    A window that touches a logging gap is skipped."""
    values = _window_features(series)
    target_values = series[target].to_numpy(np.float32)
    run = complete_run_lengths(series)            # length of the complete run ending here
    picks = [t for t in range(steps - 1, len(values) - horizon_steps)
             if run[t] >= steps and not np.isnan(target_values[t + horizon_steps])]
    if not picks:
        empty = pd.DatetimeIndex([])
        return Windows(np.empty((0, steps, values.shape[1]), np.float32), np.empty(0, np.float32),
                       np.empty(0, np.float32), empty, empty)
    picks = np.array(picks)
    inputs = np.stack([values[t - steps + 1:t + 1] for t in picks])
    moments = series.index[picks]
    return Windows(inputs, target_values[picks + horizon_steps], target_values[picks],
                   moments, moments + pd.Timedelta(STEP) * horizon_steps)
