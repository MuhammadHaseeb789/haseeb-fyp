"""Tests for the application database, using synthetic records only."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from buckwheat_twin.data.store import Store


def photo_table() -> pd.DataFrame:
    return pd.DataFrame({
        "image": ["images/a.jpg", "images/b.jpg"],
        "timestamp": pd.to_datetime(["2030-01-01 12:00:00", "2030-01-01 12:05:00"]),
        "photo_status": ["OK", "MISSING"], "size_bytes": [1234, 0],
        "par": [400.0, 0.0], "brightness": [120.5, np.nan],
        "green_fraction": [0.25, np.nan], "light": ["DAYLIGHT", None],
        "similarity_prev": [np.nan, np.nan],
        "position_id": pd.array([1, pd.NA], dtype="Int64")})


def position_table(last: str = "2030-01-02 12:00:00") -> pd.DataFrame:
    return pd.DataFrame({
        "position_id": [1], "first_timestamp": pd.to_datetime(["2030-01-01 12:00:00"]),
        "last_timestamp": pd.to_datetime([last]), "frames": [10],
        "daylight_frames": [8], "median_green": [0.2]})


def test_photo_measurements_round_trip(tmp_path):
    store = Store(tmp_path / "app_data")
    signature = np.arange(576, dtype=np.float32)
    store.save_photo_analysis(photo_table(), {"images/a.jpg": signature})
    loaded = store.load_photo_analysis()

    assert loaded["image"].tolist() == ["images/a.jpg", "images/b.jpg"]
    assert loaded.loc[0, "timestamp"] == pd.Timestamp("2030-01-01 12:00:00")
    assert loaded.loc[0, "brightness"] == 120.5 and pd.isna(loaded.loc[1, "brightness"])
    assert store.measured_sizes() == {"images/a.jpg": 1234}
    assert np.array_equal(store.load_signatures()["images/a.jpg"], signature)


def test_manual_label_survives_a_rerun_with_the_same_position(tmp_path):
    store = Store(tmp_path / "app_data")
    store.save_positions(position_table())
    store.label_position(1, "bed, close view", shows_bed=True)
    store.save_positions(position_table())
    loaded = store.load_positions()

    assert loaded.loc[0, "label"] == "bed, close view"
    assert loaded.loc[0, "shows_bed"] == 1 and loaded.loc[0, "labelled_by"] == "manual"


def test_label_is_not_carried_to_a_position_that_changed(tmp_path):
    store = Store(tmp_path / "app_data")
    store.save_positions(position_table())
    store.label_position(1, "wall only", shows_bed=False)
    store.save_positions(position_table(last="2030-01-03 09:00:00"))

    assert store.load_positions().loc[0, "label"] == ""


def test_labelling_an_unknown_position_fails(tmp_path):
    store = Store(tmp_path / "app_data")
    with pytest.raises(KeyError):
        store.label_position(7, "nothing", shows_bed=None)
