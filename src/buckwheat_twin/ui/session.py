"""Everything the interface shows, loaded once from the dataset and database."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..config import Settings
from ..data import ImportResult, load_sensor_data
from ..data.photos import link_photos
from ..data.schema import EXPECTED_INTERVAL_SECONDS
from ..data.store import Store

EPOCH = pd.Timestamp("1970-01-01")
SOWING_DATE_KEY = "sowing_date"


@dataclass
class Session:
    settings: Settings
    store: Store
    result: ImportResult
    clean: pd.DataFrame          # readings with impossible values blanked
    photos: pd.DataFrame         # one line per reading: photo file, light, position
    positions: pd.DataFrame      # camera positions with any manual labels
    seconds: np.ndarray          # reading times as seconds, for the charts
    _cache: dict = field(default_factory=dict, repr=False)

    @property
    def readings(self) -> pd.DataFrame:
        return self.result.readings

    @property
    def photos_measured(self) -> bool:
        return bool(self.photos["light"].notna().any())

    @property
    def sowing_date(self) -> pd.Timestamp | None:
        """The day the crop was sown, as entered by a person (manual data)."""
        text = self.store.get_value(SOWING_DATE_KEY)
        return pd.Timestamp(text) if text else None

    def set_sowing_date(self, date: pd.Timestamp | None) -> None:
        self.store.set_value(SOWING_DATE_KEY, None if date is None
                             else pd.Timestamp(date).strftime("%Y-%m-%d"))

    def days_after_sowing(self, moment: pd.Timestamp) -> int | None:
        sown = self.sowing_date
        return None if sown is None else int((pd.Timestamp(moment).normalize() - sown).days)

    def recorded_conditions(self):
        """(RecordedConditions, "") for following the recorded greenhouse day by
        day, or (None, reason) when that is not possible. Cached per sowing date."""
        from ..simulation.recorded import recorded_conditions

        sown = self.sowing_date
        if sown is None:
            return None, "Enter the sowing date on the Live Monitoring page to follow the recorded greenhouse."
        key = ("recorded", sown)
        if key not in self._cache:
            try:
                self._cache[key] = (recorded_conditions(self.clean, sown), "")
            except ValueError as error:
                self._cache[key] = (None, str(error))
        return self._cache[key]

    def reload_photos(self) -> None:
        self.photos, self.positions = _load_photos(self.result.readings, self.settings, self.store)


def to_seconds(timestamps: pd.Series) -> np.ndarray:
    """Clock time as plain seconds, with no time-zone shift."""
    return ((timestamps - EPOCH) / pd.Timedelta(seconds=1)).to_numpy(dtype="float64")


def _load_photos(readings: pd.DataFrame, settings: Settings, store: Store):
    """Photo file status for every reading, joined with any stored measurements."""
    from ..data.cloud import images_in_cloud
    photos = link_photos(readings, settings.image_root, [settings.cloud_folder],
                         images_in_cloud(settings.app_data))
    measured = store.load_photo_analysis().set_index("image")
    for column in ("light", "position_id", "brightness", "green_fraction"):
        photos[column] = photos["image"].map(measured[column])
    unreadable = (photos["image"].map(measured["photo_status"]) == "UNREADABLE").to_numpy()
    photos.loc[unreadable, "photo_status"] = "UNREADABLE"
    return photos, store.load_positions()


def load_session(settings: Settings) -> Session:
    result = load_sensor_data(settings.sensor_root, [settings.cloud_folder / "data"])
    store = Store(settings.app_data)
    photos, positions = _load_photos(result.readings, settings, store)
    return Session(settings=settings, store=store, result=result, clean=result.clean(),
                   photos=photos, positions=positions,
                   seconds=to_seconds(result.readings["timestamp"]))


def with_breaks(seconds: np.ndarray, values: np.ndarray,
                interval: float = EXPECTED_INTERVAL_SECONDS) -> tuple[np.ndarray, np.ndarray]:
    """Insert a blank point inside every gap so lines are not drawn across it."""
    gap_after = np.flatnonzero(np.diff(seconds) > interval * 1.5)
    if len(gap_after) == 0:
        return seconds, values
    x = np.insert(seconds, gap_after + 1, seconds[gap_after] + 1.0)
    y = np.insert(values.astype("float64"), gap_after + 1, np.nan)
    return x, y
