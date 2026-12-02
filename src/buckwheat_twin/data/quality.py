"""Checks that describe problems in the readings without changing them."""

from __future__ import annotations

import pandas as pd

from .schema import EXPECTED_INTERVAL_SECONDS, SENSORS

ISSUE_COLUMNS = ["timestamp", "column", "code", "value", "detail"]
GAP_COLUMNS = ["start", "end", "minutes", "missing_readings"]

MISSING_VALUE = "MISSING_VALUE"
OUT_OF_RANGE = "OUT_OF_RANGE"
NOT_A_NUMBER = "NOT_A_NUMBER"
DUPLICATE_TIMESTAMP = "DUPLICATE_TIMESTAMP"
DAMAGED_FILE = "DAMAGED_FILE"


def empty_issues() -> pd.DataFrame:
    return pd.DataFrame(columns=ISSUE_COLUMNS)


def find_value_issues(readings: pd.DataFrame) -> pd.DataFrame:
    """Missing values and values outside each sensor's possible range."""
    parts = []
    for sensor in SENSORS:
        values = readings[sensor.name]
        missing = values.isna()
        if missing.any() and not sensor.optional:        # pH and EC came with the newer probe
            parts.append(pd.DataFrame({
                "timestamp": readings.loc[missing, "timestamp"],
                "column": sensor.name, "code": MISSING_VALUE,
                "value": float("nan"), "detail": "no value recorded"}))
        outside = pd.Series(False, index=readings.index)
        if sensor.minimum is not None:
            outside |= values < sensor.minimum
        if sensor.maximum is not None:
            outside |= values > sensor.maximum
        if outside.any():
            limits = f"{sensor.minimum} to {sensor.maximum} {sensor.unit}"
            parts.append(pd.DataFrame({
                "timestamp": readings.loc[outside, "timestamp"],
                "column": sensor.name, "code": OUT_OF_RANGE,
                "value": values[outside], "detail": f"outside {limits}"}))
    if not parts:
        return empty_issues()
    return pd.concat(parts, ignore_index=True)[ISSUE_COLUMNS]


def find_gaps(timestamps: pd.Series,
              expected_seconds: int = EXPECTED_INTERVAL_SECONDS) -> pd.DataFrame:
    """Stretches where the logger recorded nothing for longer than expected."""
    ordered = timestamps.sort_values().reset_index(drop=True)
    seconds = ordered.diff().dt.total_seconds()
    is_gap = seconds > expected_seconds * 1.5
    gaps = pd.DataFrame({
        "start": ordered.shift(1)[is_gap],
        "end": ordered[is_gap],
        "minutes": (seconds[is_gap] / 60).round(1),
        "missing_readings": (seconds[is_gap] / expected_seconds).round().astype("int64") - 1,
    })
    return gaps.reset_index(drop=True)[GAP_COLUMNS]


def mask_impossible_values(readings: pd.DataFrame, issues: pd.DataFrame) -> pd.DataFrame:
    """A copy of the readings with out-of-range values replaced by NaN."""
    clean = readings.copy()
    bad = issues[issues["code"] == OUT_OF_RANGE]
    for column, group in bad.groupby("column"):
        clean.loc[clean["timestamp"].isin(group["timestamp"]), column] = float("nan")
    return clean
