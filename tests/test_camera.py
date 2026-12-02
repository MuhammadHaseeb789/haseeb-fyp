"""Tests for camera position detection, using synthetic signatures only."""

from __future__ import annotations

import numpy as np
import pandas as pd

from buckwheat_twin.analysis.camera import assign_positions
from buckwheat_twin.data import photos

from conftest import synthetic_view


def signatures_for(views: list[int]) -> tuple[pd.Series, np.ndarray]:
    stack = np.stack([photos.measure_image(synthetic_view(view, noise_seed=i))[2]
                      for i, view in enumerate(views)])
    stamps = pd.Series(pd.date_range("2030-01-01", periods=len(views), freq="5min"))
    return stamps, stack


def test_two_views_give_two_positions():
    stamps, stack = signatures_for([1] * 8 + [2] * 8)
    ids, similar, positions = assign_positions(stamps, stack)

    assert ids.tolist() == [1] * 8 + [2] * 8
    assert positions["frames"].tolist() == [8, 8]
    assert positions.loc[1, "first_timestamp"] == stamps[8]
    assert np.isnan(similar[0]) and similar[1] > 0.9 and similar[8] < 0.6


def test_brief_disturbance_does_not_split_a_position():
    stamps, stack = signatures_for([1] * 8 + [9, 10] + [1] * 8)
    ids, _, positions = assign_positions(stamps, stack)

    assert ids.tolist() == [1] * 8 + [0, 0] + [1] * 8
    assert len(positions) == 1 and positions.loc[0, "frames"] == 16


def test_short_series_is_unsettled():
    stamps, stack = signatures_for([1, 1, 1])
    ids, _, positions = assign_positions(stamps, stack)

    assert ids.tolist() == [0, 0, 0] and positions.empty


def test_no_frames():
    ids, similar, positions = assign_positions(pd.Series([], dtype="datetime64[ns]"),
                                               np.empty((0, photos.SIGNATURE_LENGTH)))

    assert len(ids) == 0 and len(similar) == 0 and positions.empty
