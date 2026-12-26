"""Read the greenhouse sensor files. The files are opened read-only.

    result = load_sensor_data(settings.sensor_root)
    result.readings      every valid reading exactly as recorded
    result.clean()       the same, with impossible values blanked out
    result.issues        what was found wrong, row by row
    result.gaps          periods with no readings
    result.files         one line per CSV file
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from . import quality
from .schema import (IMAGE_SOURCE, REQUIRED_SOURCES, SENSORS, STATUS_SOURCE,
                     TIMESTAMP_FORMAT, TIMESTAMP_SOURCE)

SENSOR_FILE_NAME = "sensor_data.csv"
FILE_COLUMNS = ["file", "rows", "skipped_lines", "nul_bytes"]


class DatasetError(Exception):
    """The dataset cannot be read as a greenhouse sensor dataset."""


@dataclass(frozen=True)
class ImportResult:
    readings: pd.DataFrame
    issues: pd.DataFrame
    gaps: pd.DataFrame
    files: pd.DataFrame

    def clean(self) -> pd.DataFrame:
        """Readings with physically impossible values replaced by NaN."""
        return quality.mask_impossible_values(self.readings, self.issues)


def read_sensor_file(path: Path) -> tuple[pd.DataFrame, dict]:
    """Parse one sensor_data.csv into text columns plus facts about the file."""
    raw = path.read_bytes()
    nul_bytes = raw.count(b"\x00")
    text = raw.replace(b"\x00", b"").decode("utf-8-sig", errors="replace")
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        raise DatasetError(f"{path} is empty")

    rows = csv.reader(lines)
    header = [name.strip() for name in next(rows)]
    missing = [name for name in REQUIRED_SOURCES if name not in header]
    if missing:
        raise DatasetError(f"{path} has no column(s) {missing}. Found: {header}")

    good, skipped = [], 0
    for fields in rows:
        if len(fields) != len(header):
            skipped += 1
            continue
        good.append(fields)
    frame = pd.DataFrame(good, columns=header, dtype="object")
    info = {"file": str(path), "rows": len(frame),
            "skipped_lines": skipped, "nul_bytes": nul_bytes}
    return frame, info


def _to_readings(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    """Convert text columns to typed columns. Returns readings, issues, dropped."""
    timestamps = pd.to_datetime(frame[TIMESTAMP_SOURCE].str.strip(),
                                format=TIMESTAMP_FORMAT, errors="coerce")
    valid = timestamps.notna()
    dropped = int((~valid).sum())
    frame = frame[valid]
    readings = pd.DataFrame({"timestamp": timestamps[valid]})
    issue_parts = []
    for sensor in SENSORS:
        if sensor.source not in frame:
            readings[sensor.name] = np.nan
            continue
        text = frame[sensor.source].str.strip()
        numbers = pd.to_numeric(text, errors="coerce")
        unreadable = numbers.isna() & (text != "")
        if unreadable.any():
            issue_parts.append(pd.DataFrame({
                "timestamp": readings.loc[unreadable, "timestamp"],
                "column": sensor.name, "code": quality.NOT_A_NUMBER,
                "value": float("nan"), "detail": text[unreadable]}))
        readings[sensor.name] = numbers.astype("float64")
    readings["image"] = frame[IMAGE_SOURCE].str.strip().str.replace("\\", "/", regex=False)
    readings["status"] = frame[STATUS_SOURCE].str.strip()
    issues = (pd.concat(issue_parts, ignore_index=True)[quality.ISSUE_COLUMNS]
              if issue_parts else quality.empty_issues())
    return readings, issues, dropped


def find_sensor_files(sensor_root: Path, extra_roots=()) -> list[tuple[Path, Path]]:
    """(root, file) for every day file. A day can be in more than one folder (the
    local dataset and the copy brought down from the cloud); the larger copy is
    read, since the Pi only ever adds lines to a day file."""
    chosen: dict[str, tuple[int, Path, Path]] = {}
    for root in [Path(sensor_root), *map(Path, extra_roots)]:
        if not root.is_dir():
            continue
        for path in root.rglob(SENSOR_FILE_NAME):
            relative = path.relative_to(root).as_posix()
            size = path.stat().st_size
            if relative not in chosen or size > chosen[relative][0]:
                chosen[relative] = (size, root, path)
    return [(root, path) for _, (_, root, path) in sorted(chosen.items())]


def load_sensor_data(sensor_root: Path, extra_roots=()) -> ImportResult:
    """Load every sensor_data.csv found under sensor_root (and under extra_roots,
    such as the application's copy of the cloud data)."""
    sensor_root = Path(sensor_root)
    extra_roots = [Path(r) for r in extra_roots if Path(r).is_dir()]
    if not sensor_root.is_dir() and not extra_roots:
        raise DatasetError(f"Sensor folder not found: {sensor_root}")
    found = find_sensor_files(sensor_root, extra_roots)
    if not found:
        raise DatasetError(f"No {SENSOR_FILE_NAME} files under {sensor_root}")

    reading_parts, issue_parts, file_rows = [], [], []
    for root, path in found:
        frame, info = read_sensor_file(path)
        readings, issues, dropped = _to_readings(frame)
        info["skipped_lines"] += dropped
        info["rows"] = len(readings)
        info["file"] = path.relative_to(root).as_posix()
        file_rows.append(info)
        reading_parts.append(readings)
        issue_parts.append(issues)
        if info["nul_bytes"]:
            issue_parts.append(pd.DataFrame([{
                "timestamp": readings["timestamp"].max(), "column": "(file)",
                "code": quality.DAMAGED_FILE, "value": float(info["nul_bytes"]),
                "detail": f"{info['file']} contains {info['nul_bytes']} NUL bytes"}]))

    readings = pd.concat(reading_parts, ignore_index=True)
    readings = readings.sort_values("timestamp", kind="stable").reset_index(drop=True)

    duplicated = readings["timestamp"].duplicated(keep="first")
    if duplicated.any():
        issue_parts.append(pd.DataFrame({
            "timestamp": readings.loc[duplicated, "timestamp"], "column": "timestamp",
            "code": quality.DUPLICATE_TIMESTAMP, "value": float("nan"),
            "detail": "later copy of this timestamp was dropped"}))
        readings = readings[~duplicated].reset_index(drop=True)

    issue_parts.append(quality.find_value_issues(readings))
    issue_parts = [part for part in issue_parts if not part.empty]
    issues = (pd.concat(issue_parts, ignore_index=True)
              .sort_values(["timestamp", "column"], kind="stable")
              .reset_index(drop=True)[quality.ISSUE_COLUMNS]
              if issue_parts else quality.empty_issues())

    return ImportResult(readings=readings, issues=issues,
                        gaps=quality.find_gaps(readings["timestamp"]),
                        files=pd.DataFrame(file_rows, columns=FILE_COLUMNS))
