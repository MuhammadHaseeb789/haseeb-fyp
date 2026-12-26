"""The application's own SQLite database (app_data/twin.sqlite3).

It holds what the application adds: photo and flower measurements, camera
positions and their labels, forecasts, and every live reading received from
the greenhouse (live_readings). Recorded sensor values stay in the CSV files.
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
CREATE TABLE IF NOT EXISTS flower_measures (
    path        TEXT PRIMARY KEY,
    kind        TEXT NOT NULL,          -- 'top' camera or 'side' photo
    date        TEXT NOT NULL,          -- YYYY-MM-DD
    time        TEXT,                   -- HH:MM:SS for camera photos
    side        TEXT NOT NULL DEFAULT '',
    clusters    INTEGER, flower_px INTEGER, canopy_px INTEGER,
    white_share REAL, green_share REAL, brightness REAL,
    ok          INTEGER NOT NULL,
    mtime       REAL
);
CREATE INDEX IF NOT EXISTS flower_measures_date ON flower_measures (date);
CREATE TABLE IF NOT EXISTS decision_actions (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    key     TEXT NOT NULL,              -- the rule behind the decision (analysis/decisions.py)
    title   TEXT NOT NULL,              -- its wording when the grower acted
    level   TEXT NOT NULL,              -- its urgency then
    action  TEXT NOT NULL,              -- done, snoozed or dismissed
    at      TEXT NOT NULL,
    until   TEXT NOT NULL,              -- set aside until then
    undone  INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS decision_actions_at ON decision_actions (at);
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
FLOWER_COLUMNS = ["path", "kind", "date", "time", "side", "clusters", "flower_px", "canopy_px",
                  "white_share", "green_share", "brightness", "ok", "mtime"]


def _live_schema() -> str:
    from .schema import SENSORS
    columns = ", ".join(f"{sensor.name} REAL" for sensor in SENSORS)
    return (f"CREATE TABLE IF NOT EXISTS live_readings (timestamp TEXT PRIMARY KEY, {columns});\n"
            "CREATE INDEX IF NOT EXISTS live_readings_time ON live_readings (timestamp);")


class Store:
    def __init__(self, app_data: Path):
        self.path = Path(app_data) / DATABASE_NAME
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(SCHEMA)
            connection.executescript(_live_schema())
            known = {row[1] for row in connection.execute("PRAGMA table_info(live_readings)")}
            from .schema import SENSORS
            for sensor in SENSORS:                     # sensors added after the table was made
                if sensor.name not in known:
                    connection.execute(f"ALTER TABLE live_readings ADD COLUMN {sensor.name} REAL")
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

    def has_forecasts(self) -> bool:
        """Whether a forecast run is stored (load_forecasts() would not give None),
        without reading the results."""
        with self._connect() as connection:
            return connection.execute("SELECT 1 FROM forecast_runs WHERE key = 'latest'").fetchone() is not None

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


    # ---- live readings from the greenhouse --------------------------------------

    def save_live(self, timestamp, values: dict[str, float]) -> None:
        """Keep one live reading (sensor name -> number)."""
        from .schema import SENSOR_NAMES
        names = [name for name in SENSOR_NAMES if name in values]
        if not names:
            return
        text = pd.Timestamp(timestamp).strftime(TIME_FORMAT)
        with self._connect() as connection:
            connection.execute(
                f"INSERT OR REPLACE INTO live_readings (timestamp, {', '.join(names)}) "
                f"VALUES (?, {', '.join('?' for _ in names)})",
                (text, *(float(values[name]) for name in names)))

    def load_live(self, since=None) -> pd.DataFrame:
        """Stored live readings in time order, as the recorded readings' columns."""
        query, arguments = "SELECT * FROM live_readings", ()
        if since is not None:
            query += " WHERE timestamp >= ?"
            arguments = (pd.Timestamp(since).strftime(TIME_FORMAT),)
        with self._connect() as connection:
            frame = pd.read_sql_query(query + " ORDER BY timestamp", connection, params=arguments)
        frame["timestamp"] = pd.to_datetime(frame["timestamp"], format=TIME_FORMAT)
        return frame

    def count_live(self) -> tuple[int, str | None, str | None]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*), MIN(timestamp), MAX(timestamp) FROM live_readings").fetchone()
        return int(row[0]), row[1], row[2]

    # ---- flowers in the photos ----------------------------------------------------

    # ---- what the grower did about the decisions (manual data) ----------------

    def save_decision_action(self, key: str, title: str, level: str, action: str,
                             at, until) -> int:
        with self._connect() as connection:
            cursor = connection.execute(
                "INSERT INTO decision_actions (key, title, level, action, at, until) VALUES (?, ?, ?, ?, ?, ?)",
                (key, title, level, action, pd.Timestamp(at).strftime(TIME_FORMAT),
                 pd.Timestamp(until).strftime(TIME_FORMAT)))
            return int(cursor.lastrowid)

    def load_decision_actions(self, since=None) -> list[tuple]:
        """(id, key, title, level, action, at, until, undone) rows, oldest first."""
        query = "SELECT id, key, title, level, action, at, until, undone FROM decision_actions"
        params: tuple = ()
        if since is not None:
            query += " WHERE at >= ? OR until > ?"
            text = pd.Timestamp(since).strftime(TIME_FORMAT)
            params = (text, text)
        with self._connect() as connection:
            return list(connection.execute(query + " ORDER BY at, id", params))

    def undo_decision_action(self, action_id: int) -> None:
        with self._connect() as connection:
            connection.execute("UPDATE decision_actions SET undone = 1 WHERE id = ?", (int(action_id),))

    def save_flowers(self, rows: list[tuple]) -> None:
        if not rows:
            return
        with self._connect() as connection:
            connection.executemany(
                f"INSERT OR REPLACE INTO flower_measures VALUES ({', '.join('?' for _ in FLOWER_COLUMNS)})", rows)

    def load_flowers(self) -> pd.DataFrame:
        with self._connect() as connection:
            return pd.read_sql_query("SELECT * FROM flower_measures ORDER BY date, time", connection)

    def flower_paths(self) -> dict[str, float]:
        with self._connect() as connection:
            return dict(connection.execute("SELECT path, mtime FROM flower_measures").fetchall())
