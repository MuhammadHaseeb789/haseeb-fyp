"""Checks against the real September 2026 greenhouse dataset.

These confirm that the importer reproduces the audited facts. They are
skipped when that dataset is not in place (for example after switching to
the new collection run through config.toml).
"""

from __future__ import annotations

import pandas as pd
import pytest

from buckwheat_twin.config import load_settings
from buckwheat_twin.data import load_sensor_data
from buckwheat_twin.data.importer import SENSOR_FILE_NAME

FIRST_READING = pd.Timestamp("2026-09-12 17:41:18")


@pytest.fixture(scope="module")
def result():
    root = load_settings().sensor_root
    if not root.is_dir() or not any(root.rglob(SENSOR_FILE_NAME)):
        pytest.skip("greenhouse dataset not found")
    loaded = load_sensor_data(root)
    if loaded.readings["timestamp"].min() != FIRST_READING:
        pytest.skip("a different dataset is configured")
    return loaded


def test_audited_counts(result):
    assert len(result.files) == 16
    assert len(result.readings) == 3116
    assert result.readings["timestamp"].max() == pd.Timestamp("2026-09-28 11:57:40")
    assert (result.readings["status"] == "OK").all()


def test_audited_problems(result):
    counts = result.issues.groupby(["code", "column"]).size().to_dict()
    assert counts == {("DAMAGED_FILE", "(file)"): 1,
                      ("MISSING_VALUE", "soil_temp_2"): 37,
                      ("OUT_OF_RANGE", "par"): 6}
    assert result.files.set_index("file").loc["2026/09/21/sensor_data.csv", "nul_bytes"] == 124


def test_audited_gaps(result):
    assert len(result.gaps) == 11
    longest = result.gaps.sort_values("minutes").iloc[-1]
    assert longest["start"] == pd.Timestamp("2026-09-26 16:26:51")
    assert longest["end"] == pd.Timestamp("2026-09-28 11:52:38")


def test_light_glitches_are_blanked_only_in_the_clean_copy(result):
    assert result.readings["par"].max() == 54519
    assert result.clean()["par"].max() < 2500


def test_every_reading_points_to_a_photo(result):
    assert result.readings["image"].str.fullmatch(
        r"images/\d{4}/\d{2}/\d{2}/img_\d{8}_\d{6}\.jpg").all()
