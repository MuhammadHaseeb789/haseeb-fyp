"""The application's own SQLite database (app_data/twin.sqlite3).

It holds only what the application adds: photo measurements, camera
positions and their labels. Recorded sensor values stay in the CSV files.
Deleting the database loses manual labels but no recorded data; the
measurements can be rebuilt with:  python -m buckwheat_twin photos
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pandas as pd

SCHEMA_VERSION = 1
DATABASE_NAME = "twin.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS photo_analysis (
    image           TEXT PRIMARY KEY,
    timestamp       TEXT NOT NULL,
    photo_status    TEXT NOT NULL,
    size_bytes      INTEGER NOT NULL,
    par             REAL,
    brightness      REAL,
    green_fraction  REAL,
    light           TEXT,
    similarity_prev REAL,
    position_id     INTEGER,
    signature       BLOB
);
CREATE INDEX IF NOT EXISTS photo_analysis_time ON photo_analysis (timestamp);
CREATE TABLE IF NOT EXISTS forecast_runs (
    key   TEXT PRIMARY KEY,               -- one stored run: key 'latest'
    created TEXT NOT NULL,
    test_start TEXT NOT NULL,
    deep_learning INTEGER NOT NULL,
    notes TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS forecast_metrics (
    target TEXT, horizon_hours INTEGER, model TEXT, kind TEXT, mae REAL, rmse REAL,
    skill_vs_last_value REAL, skill_vs_hour_average REAL, n_train INTEGER, n_test INTEGER
);
CREATE TABLE IF NOT EXISTS forecast_predictions (
    target TEXT, horizon_hours INTEGER, model TEXT, time TEXT, actual REAL, predicted REAL
);
CREATE TABLE IF NOT EXISTS forward_runs (
    key TEXT PRIMARY KEY,                 -- one stored forecast: key 'latest'
    origin TEXT,
    last_reading TEXT,
    notes TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS forward_values (
    target TEXT, part TEXT, horizon_hours INTEGER, model TEXT, time TEXT,
    value REAL, error REAL, actual REAL
);
CREATE TABLE IF NOT EXISTS camera_positions (
    position_id     INTEGER PRIMARY KEY,
    first_timestamp TEXT NOT NULL,
    last_timestamp  TEXT NOT NULL,
    frames          INTEGER NOT NULL,
    daylight_frames INTEGER NOT NULL,
    median_green    REAL,
    label           TEXT NOT NULL DEFAULT '',
    shows_bed       INTEGER,            -- 1 yes, 0 no, NULL not yet labelled
    labelled_by     TEXT NOT NULL DEFAULT ''   -- '' or 'manual'
);
"""

PHOTO_COLUMNS = ["image", "timestamp", "photo_status", "size_bytes", "par",
                 "brightness", "green_fraction", "light", "similarity_prev",
                 "position_id"]
POSITION_COLUMNS = ["position_id", "first_timestamp", "last_timestamp", "frames",
                    "daylight_frames", "median_green", "label", "shows_bed",
                    "labelled_by"]
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


class Store:
    def __init__(self, app_data: Path):
        self.path = Path(app_data) / DATABASE_NAME
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(SCHEMA)
            connection.execute("INSERT OR IGNORE INTO meta VALUES ('schema_version', ?)",
                               (str(SCHEMA_VERSION),))

    @contextmanager
    def _connect(self):
        """Open the database, commit on success, and always close the file."""
        connection = sqlite3.connect(self.path)
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    # ---- single values entered by a person ----------------------------------

    def get_value(self, key: str) -> str | None:
        with self._connect() as connection:
            row = connection.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def set_value(self, key: str, value: str | None) -> None:
        with self._connect() as connection:
            if value is None:
                connection.execute("DELETE FROM meta WHERE key = ?", (key,))
            else:
                connection.execute("INSERT INTO meta VALUES (?, ?) ON CONFLICT(key) "
                                   "DO UPDATE SET value = excluded.value", (key, value))

    # ---- photo measurements -------------------------------------------------

    def save_photo_analysis(self, photos: pd.DataFrame, signatures: dict[str, np.ndarray]) -> None:
        """Replace the stored photo table with this one."""
        rows = []
        for record in photos[PHOTO_COLUMNS].itertuples(index=False):
            values = [None if pd.isna(v) else v for v in record]
            values[1] = pd.Timestamp(record.timestamp).strftime(TIME_FORMAT)
            values[3] = int(record.size_bytes)
            if values[9] is not None:
                values[9] = int(values[9])
            signature = signatures.get(record.image)
            blob = None if signature is None else signature.astype(np.float32).tobytes()
            rows.append((*values, blob))
        with self._connect() as connection:
            connection.execute("DELETE FROM photo_analysis")
            connection.executemany(
                "INSERT INTO photo_analysis VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)

    def load_photo_analysis(self) -> pd.DataFrame:
        with self._connect() as connection:
            photos = pd.read_sql_query(
                f"SELECT {', '.join(PHOTO_COLUMNS)} FROM photo_analysis ORDER BY timestamp",
                connection)
        photos["timestamp"] = pd.to_datetime(photos["timestamp"], format=TIME_FORMAT)
        return photos

    def load_signatures(self) -> dict[str, np.ndarray]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT image, size_bytes, signature FROM photo_analysis "
                "WHERE signature IS NOT NULL").fetchall()
        return {image: np.frombuffer(blob, dtype=np.float32) for image, _, blob in rows}

    def measured_sizes(self) -> dict[str, int]:
        """image -> file size at the time it was measured (to spot changed files)."""
        with self._connect() as connection:
            return dict(connection.execute(
                "SELECT image, size_bytes FROM photo_analysis WHERE brightness IS NOT NULL"))

    # ---- forecasting results (machine-learning predictions) ----------------------

    def save_forecasts(self, evaluation) -> None:
        """Replace the stored forecasting run with this one."""
        import json
        import time as clock

        predictions = evaluation.predictions.copy()
        if len(predictions):
            predictions["time"] = pd.to_datetime(predictions["time"]).dt.strftime(TIME_FORMAT)
        with self._connect() as connection:
            for table in ("forecast_runs", "forecast_metrics", "forecast_predictions",
                          "forward_runs", "forward_values"):
                connection.execute(f"DELETE FROM {table}")
            connection.execute("INSERT INTO forecast_runs VALUES ('latest', ?, ?, ?, ?)", (
                clock.strftime(TIME_FORMAT), pd.Timestamp(evaluation.test_start).strftime(TIME_FORMAT),
                int(evaluation.deep_learning), json.dumps(list(evaluation.notes))))
            evaluation.metrics.to_sql("forecast_metrics", connection, if_exists="append", index=False)
            predictions.to_sql("forecast_predictions", connection, if_exists="append", index=False)

    def load_forecasts(self):
        """(run details dict, metrics, predictions), or None if no run is stored."""
        import json

        with self._connect() as connection:
            run = connection.execute("SELECT created, test_start, deep_learning, notes "
                                     "FROM forecast_runs WHERE key = 'latest'").fetchone()
            if run is None:
                return None
            metrics = pd.read_sql_query("SELECT * FROM forecast_metrics", connection)
            predictions = pd.read_sql_query("SELECT * FROM forecast_predictions ORDER BY time", connection)
        predictions["time"] = pd.to_datetime(predictions["time"], format=TIME_FORMAT)
        details = {"created": pd.Timestamp(run[0]), "test_start": pd.Timestamp(run[1]),
                   "deep_learning": bool(run[2]), "notes": json.loads(run[3])}
        return details, metrics, predictions

    def save_forward(self, forward) -> None:
        """Replace the stored forecast past the end of the recording."""
        import json

        values = forward.values.copy()
        if len(values):
            values["time"] = pd.to_datetime(values["time"]).dt.strftime(TIME_FORMAT)

        def text(moment):
            return None if moment is None else pd.Timestamp(moment).strftime(TIME_FORMAT)

        with self._connect() as connection:
            connection.execute("DELETE FROM forward_runs")
            connection.execute("DELETE FROM forward_values")
            connection.execute("INSERT INTO forward_runs VALUES ('latest', ?, ?, ?)", (
                text(forward.origin), text(forward.last_reading), json.dumps(list(forward.notes))))
            values.to_sql("forward_values", connection, if_exists="append", index=False)

    def load_forward(self):
        """The stored ForwardForecast, or None."""
        import json

        from ..ml.forward import VALUE_COLUMNS, ForwardForecast

        with self._connect() as connection:
            run = connection.execute("SELECT origin, last_reading, notes FROM forward_runs "
                                     "WHERE key = 'latest'").fetchone()
            if run is None:
                return None
            values = pd.read_sql_query(f"SELECT {', '.join(VALUE_COLUMNS)} FROM forward_values "
                                       "ORDER BY target, part, time", connection)
        values["time"] = pd.to_datetime(values["time"], format=TIME_FORMAT)
        for column in ("value", "error", "actual"):
            values[column] = values[column].astype("float64")

        def moment(text):
            return None if text is None else pd.Timestamp(text)

        return ForwardForecast(moment(run[0]), moment(run[1]), values, tuple(json.loads(run[2])))

    # ---- camera positions ---------------------------------------------------

    def save_positions(self, positions: pd.DataFrame) -> None:
        """Replace the positions, keeping manual labels of unchanged positions."""
        with self._connect() as connection:
            kept = {(first, last): (label, shows_bed, labelled_by)
                    for first, last, label, shows_bed, labelled_by in connection.execute(
                        "SELECT first_timestamp, last_timestamp, label, shows_bed, "
                        "labelled_by FROM camera_positions WHERE labelled_by = 'manual'")}
            connection.execute("DELETE FROM camera_positions")
            for record in positions.itertuples(index=False):
                first = pd.Timestamp(record.first_timestamp).strftime(TIME_FORMAT)
                last = pd.Timestamp(record.last_timestamp).strftime(TIME_FORMAT)
                label, shows_bed, labelled_by = kept.get((first, last), ("", None, ""))
                green = None if pd.isna(record.median_green) else float(record.median_green)
                connection.execute(
                    "INSERT INTO camera_positions VALUES (?,?,?,?,?,?,?,?,?)",
                    (int(record.position_id), first, last, int(record.frames),
                     int(record.daylight_frames), green, label, shows_bed, labelled_by))

    def load_positions(self) -> pd.DataFrame:
        with self._connect() as connection:
            positions = pd.read_sql_query(
                f"SELECT {', '.join(POSITION_COLUMNS)} FROM camera_positions "
                "ORDER BY position_id", connection)
        for column in ("first_timestamp", "last_timestamp"):
            positions[column] = pd.to_datetime(positions[column], format=TIME_FORMAT)
        return positions

    def label_position(self, position_id: int, label: str, shows_bed: bool | None) -> None:
        """Record a person's description of a camera position."""
        flag = None if shows_bed is None else int(shows_bed)
        with self._connect() as connection:
            changed = connection.execute(
                "UPDATE camera_positions SET label = ?, shows_bed = ?, "
                "labelled_by = 'manual' WHERE position_id = ?",
                (label, flag, position_id)).rowcount
        if changed != 1:
            raise KeyError(f"No camera position {position_id}")
