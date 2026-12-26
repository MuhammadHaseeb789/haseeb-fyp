"""Link sensor readings to their photographs and measure each photograph.

Photographs are only read. Measurements are simple and transparent:

  brightness      mean pixel brightness, 0 (black) to 255 (white)
  green_fraction  share of pixels that look like green vegetation, 0 to 1.
                  It counts weeds and grass as well as the crop.
  signature       a tiny normalised grey copy of the frame, used to tell
                  whether two frames were taken from the same camera position
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

# Photo file status
PHOTO_OK = "OK"
PHOTO_MISSING = "MISSING"        # the reading names a photo that is not on disk
PHOTO_EMPTY = "EMPTY"            # the file exists but has no content
PHOTO_UNREADABLE = "UNREADABLE"  # the file exists but cannot be decoded
PHOTO_IN_CLOUD = "IN_CLOUD"      # not on this computer, but kept in the cloud copy (data/cloud.py)

# Light in the frame
LIGHT_DARK = "DARK"              # nothing visible (night, no lamp)
LIGHT_NO_PAR = "LIT_NO_PAR"      # scene visible but the light sensor reads zero:
                                 # a lamp at night, or dawn and dusk
LIGHT_DAY = "DAYLIGHT"           # scene visible and the light sensor reads above zero

DARK_BRIGHTNESS = 20.0
GREEN_THRESHOLD = 0.10           # excess-green index above this counts as vegetation
MEASURE_SIZE = (240, 135)
SIGNATURE_SIZE = (32, 18)
SIGNATURE_LENGTH = SIGNATURE_SIZE[0] * SIGNATURE_SIZE[1]

LINK_COLUMNS = ["timestamp", "image", "path", "photo_status", "size_bytes", "par"]


def photo_path(image_root: Path, image: str) -> Path:
    """Where a reading's photo is. The CSV names it relative to the dataset
    folder ("images/2026/11/27/img_...jpg"); the image root may be that dataset
    folder or its images folder, so the leading folder name is dropped when the
    root already ends with it."""
    image_root = Path(image_root)
    path = image_root / image
    first, _, rest = str(image).replace("\\", "/").partition("/")
    if rest and first.lower() == image_root.name.lower() and not path.is_file():
        return image_root / rest
    return path


def link_photos(readings: pd.DataFrame, image_root: Path, extra_roots=(),
                in_cloud: set[str] | frozenset = frozenset()) -> pd.DataFrame:
    """One line per reading, saying whether its photograph is on disk. extra_roots
    are further folders laid out like the Pi's (the cloud copy); in_cloud names
    photos that the cloud keeps but this computer has not downloaded."""
    image_root = Path(image_root)
    extra_roots = [Path(r) for r in extra_roots]
    folders = _Folders()
    rows = []
    for timestamp, image, par in zip(readings["timestamp"], readings["image"],
                                     readings["par"]):
        named = isinstance(image, str) and bool(image)
        found = folders.find(image_root, extra_roots, image) if named else None
        if found is not None:
            path, size = found
        else:
            path = photo_path(image_root, image) if named else image_root / "-"
            if named and not path.is_file():
                for root in extra_roots:
                    other = photo_path(root, image)
                    if other.is_file():
                        path = other
                        break
            size = path.stat().st_size if path.is_file() else None
            path = str(path)
        if size is None:
            cloud = named and image.replace("\\", "/") in in_cloud
            status, size = (PHOTO_IN_CLOUD if cloud else PHOTO_MISSING), 0
        else:
            status = PHOTO_OK if size > 0 else PHOTO_EMPTY
        rows.append((timestamp, image, path, status, size, par))
    return pd.DataFrame(rows, columns=LINK_COLUMNS)


class _Folders:
    """The same answers as photo_path() and is_file(), read from one listing per
    folder instead of one disk check per photo (thousands of photos a season, and
    each check is slow on Windows). find() returns (path, size or None), or None
    for a name it leaves to the slow way (anything but a plain a/b/c.jpg)."""

    def __init__(self):
        self._listings: dict[str, dict] = {}
        self._parents: dict[tuple[str, str], str] = {}

    def find(self, image_root: Path, extra_roots: list[Path], image: str):
        if "\\" in image or ":" in image or image.startswith("/") or image.endswith("/"):
            return None
        parts = image.split("/")
        if any(part in ("", ".", "..") for part in parts):
            return None
        first = None
        for root in [image_root, *extra_roots]:
            path, size = self._look(root, parts)
            if size is None and len(parts) > 1 and parts[0].lower() == root.name.lower():
                path, size = self._look(root, parts[1:])      # photo_path()'s rule
            if first is None:
                first = path
            if size is not None:
                return path, size
        return first, None

    def _look(self, root: Path, parts: list[str]) -> tuple[str, int | None]:
        folder = "/".join(parts[:-1])
        key = (str(root), folder)
        parent = self._parents.get(key)
        if parent is None:
            parent = self._parents[key] = str(root / folder) if folder else str(root)
        name = parts[-1]
        if parent in ("", ".") or parent.endswith(os.sep):
            path = str(Path(parent) / name)
        else:
            path = parent + os.sep + name
        listing = self._listings.get(parent)
        if listing is None:
            listing = self._listings[parent] = self._list(parent)
        entry = listing.get(os.path.normcase(name))
        if entry is None:
            return path, None
        try:
            if not entry.is_file():
                return path, None
            return path, entry.stat().st_size
        except OSError:
            return path, None

    @staticmethod
    def _list(folder: str) -> dict:
        try:
            with os.scandir(folder) as entries:
                return {os.path.normcase(entry.name): entry for entry in entries}
        except OSError:
            return {}


def load_small(path: Path, size: tuple[int, int]) -> Image.Image:
    """Open a photo at reduced size without decoding it at full resolution."""
    image = Image.open(path)
    image.draft("RGB", (size[0] * 2, size[1] * 2))
    return image.convert("RGB").resize(size)


def measure_image(image: Image.Image) -> tuple[float, float, np.ndarray]:
    """Return (brightness, green_fraction, signature) for an opened photo."""
    pixels = np.asarray(image.resize(MEASURE_SIZE), dtype=np.float32)
    brightness = pixels.mean(axis=2)
    total = pixels.sum(axis=2) + 1e-6
    excess_green = (2 * pixels[..., 1] - pixels[..., 0] - pixels[..., 2]) / total
    green = (excess_green > GREEN_THRESHOLD) & (brightness > 30)
    grey = np.asarray(image.convert("L").resize(SIGNATURE_SIZE), dtype=np.float32)
    signature = ((grey - grey.mean()) / (grey.std() + 1e-6)).ravel()
    return float(brightness.mean()), float(green.mean()), signature.astype(np.float32)


def measure_photo(path: Path) -> tuple[float, float, np.ndarray]:
    return measure_image(load_small(Path(path), MEASURE_SIZE))


def classify_light(brightness: float, par: float) -> str:
    if brightness < DARK_BRIGHTNESS:
        return LIGHT_DARK
    if par is None or np.isnan(par) or par <= 0:
        return LIGHT_NO_PAR
    return LIGHT_DAY
