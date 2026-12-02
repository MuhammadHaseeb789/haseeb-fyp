"""Tests for photo linking and measurement, using synthetic images only."""

from __future__ import annotations

import numpy as np
import pandas as pd
from PIL import Image

from buckwheat_twin.data import photos

from conftest import synthetic_view


def test_link_reports_ok_missing_and_empty(tmp_path):
    (tmp_path / "images").mkdir()
    synthetic_view(1).save(tmp_path / "images" / "a.jpg")
    (tmp_path / "images" / "b.jpg").write_bytes(b"")
    readings = pd.DataFrame({
        "timestamp": pd.to_datetime(["2030-01-01 00:00", "2030-01-01 00:05", "2030-01-01 00:10"]),
        "image": ["images/a.jpg", "images/b.jpg", "images/c.jpg"],
        "par": [100.0, 0.0, 0.0]})
    links = photos.link_photos(readings, tmp_path)

    assert links["photo_status"].tolist() == ["OK", "EMPTY", "MISSING"]
    assert links.loc[0, "size_bytes"] > 0 and links.loc[2, "size_bytes"] == 0


def test_black_frame_is_dark_and_has_no_green():
    brightness, green, signature = photos.measure_image(Image.new("RGB", (160, 90), (2, 2, 2)))

    assert brightness < photos.DARK_BRIGHTNESS and green == 0.0
    assert signature.shape == (photos.SIGNATURE_LENGTH,)


def test_green_and_soil_colours_are_told_apart():
    _, leaf_green, _ = photos.measure_image(Image.new("RGB", (160, 90), (60, 140, 50)))
    _, soil_green, _ = photos.measure_image(Image.new("RGB", (160, 90), (120, 100, 85)))

    assert leaf_green == 1.0 and soil_green == 0.0


def test_signature_ignores_overall_brightness():
    _, _, normal = photos.measure_image(synthetic_view(5, shade=1.0))
    _, _, dimmer = photos.measure_image(synthetic_view(5, shade=0.7))
    _, _, other = photos.measure_image(synthetic_view(6))

    assert float(np.mean(normal * dimmer)) > 0.95
    assert abs(float(np.mean(normal * other))) < 0.5


def test_light_classes():
    assert photos.classify_light(3.0, 0.0) == photos.LIGHT_DARK
    assert photos.classify_light(110.0, 0.0) == photos.LIGHT_NO_PAR
    assert photos.classify_light(110.0, float("nan")) == photos.LIGHT_NO_PAR
    assert photos.classify_light(130.0, 400.0) == photos.LIGHT_DAY
