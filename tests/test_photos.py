"""Tests for photo linking and measurement, using synthetic images only."""

from __future__ import annotations

from pathlib import Path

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


def _link_photos_one_by_one(readings, image_root, extra_roots=(), in_cloud=frozenset()):
    """The plain version of link_photos (one disk check per photo), kept to check the
    fast one against."""
    from buckwheat_twin.data.photos import (LINK_COLUMNS, PHOTO_EMPTY, PHOTO_IN_CLOUD,
                                            PHOTO_MISSING, PHOTO_OK, photo_path)
    image_root = Path(image_root)
    extra_roots = [Path(r) for r in extra_roots]
    rows = []
    for timestamp, image, par in zip(readings["timestamp"], readings["image"], readings["par"]):
        named = isinstance(image, str) and bool(image)
        path = photo_path(image_root, image) if named else image_root / "-"
        if named and not path.is_file():
            for root in extra_roots:
                other = photo_path(root, image)
                if other.is_file():
                    path = other
                    break
        if not path.is_file():
            cloud = named and image.replace("\\", "/") in in_cloud
            status, size = (PHOTO_IN_CLOUD if cloud else PHOTO_MISSING), 0
        else:
            size = path.stat().st_size
            status = PHOTO_OK if size > 0 else PHOTO_EMPTY
        rows.append((timestamp, image, str(path), status, size, par))
    return pd.DataFrame(rows, columns=LINK_COLUMNS)


def test_fast_photo_links_match_one_by_one_checks(tmp_path):
    from buckwheat_twin.data.photos import link_photos
    dataset = tmp_path / "dataset"
    images = dataset / "images"
    cloud = tmp_path / "cloud"
    (images / "2026" / "11" / "27").mkdir(parents=True)
    (cloud / "images" / "2026" / "11" / "28").mkdir(parents=True)
    (images / "2026" / "11" / "27" / "a.jpg").write_bytes(b"x" * 10)
    (images / "2026" / "11" / "27" / "empty.jpg").write_bytes(b"")
    (images / "2026" / "11" / "27" / "folder.jpg").mkdir()
    (images / "top.jpg").write_bytes(b"y" * 3)
    (cloud / "images" / "2026" / "11" / "28" / "b.jpg").write_bytes(b"z" * 7)
    names = ["images/2026/11/27/a.jpg", "images/2026/11/27/empty.jpg",
             "images/2026/11/27/folder.jpg", "images/2026/11/27/gone.jpg",
             "images/2026/11/28/b.jpg", "images/2026/11/28/kept.jpg", "images/top.jpg",
             "top.jpg", "2026/11/27/a.jpg", "images/nowhere/x.jpg", "./images/top.jpg",
             "images//top.jpg", "images\\2026\\11\\27\\a.jpg", "", None, "images/"]
    readings = pd.DataFrame({"timestamp": pd.date_range("2026-11-27", periods=len(names), freq="5min"),
                             "image": names, "par": range(len(names))})
    in_cloud = frozenset({"images/2026/11/28/kept.jpg"})
    for root in (dataset, images):
        fast = link_photos(readings, root, [cloud], in_cloud)
        plain = _link_photos_one_by_one(readings, root, [cloud], in_cloud)
        pd.testing.assert_frame_equal(fast, plain)
    assert set(link_photos(readings, images, [cloud], in_cloud)["photo_status"]) == \
        {"OK", "EMPTY", "MISSING", "IN_CLOUD"}
