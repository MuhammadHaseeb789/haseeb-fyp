"""Measure every photograph, classify it, and find the camera positions.

Results go into the application's database. Photos already measured are not
measured again unless their file size has changed, so re-running is quick.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont

from ..config import Settings
from ..data import load_sensor_data
from ..data import photos as photo_tools
from ..data.store import Store
from . import camera

TILE = (320, 180)
LABEL_HEIGHT = 24


@dataclass(frozen=True)
class PhotoAnalysis:
    photos: pd.DataFrame       # one line per reading, with measurements
    positions: pd.DataFrame    # one line per camera position
    measured: int              # photos measured in this run
    reused: int                # photos whose stored measurement was reused


def analyse_photos(settings: Settings, store: Store | None = None,
                   progress: Callable[[int, int], None] | None = None) -> PhotoAnalysis:
    store = store or Store(settings.app_data)
    readings = load_sensor_data(settings.sensor_root, [settings.cloud_folder / "data"]).readings
    photos = photo_tools.link_photos(readings, settings.image_root, [settings.cloud_folder])

    earlier = store.load_photo_analysis().set_index("image")
    sizes = store.measured_sizes()
    signatures = store.load_signatures()

    brightness = np.full(len(photos), np.nan)
    green = np.full(len(photos), np.nan)
    status = photos["photo_status"].to_numpy(copy=True)
    todo = np.flatnonzero(status == photo_tools.PHOTO_OK)
    measured = reused = 0
    for done, index in enumerate(todo, start=1):
        image = photos.at[index, "image"]
        if sizes.get(image) == photos.at[index, "size_bytes"] and image in signatures:
            brightness[index] = earlier.at[image, "brightness"]
            green[index] = earlier.at[image, "green_fraction"]
            reused += 1
        else:
            try:
                brightness[index], green[index], signatures[image] = \
                    photo_tools.measure_photo(Path(photos.at[index, "path"]))
                measured += 1
            except Exception:                 # damaged photo: record and continue
                status[index] = photo_tools.PHOTO_UNREADABLE
                signatures.pop(image, None)
        if progress and (done % 100 == 0 or done == len(todo)):
            progress(done, len(todo))

    photos["photo_status"] = status
    photos["brightness"] = brightness
    photos["green_fraction"] = green
    usable = photos["photo_status"] == photo_tools.PHOTO_OK
    photos["light"] = None
    photos.loc[usable, "light"] = [
        photo_tools.classify_light(b, p)
        for b, p in zip(photos.loc[usable, "brightness"], photos.loc[usable, "par"])]

    visible = photos[usable & (photos["light"] != photo_tools.LIGHT_DARK)]
    photos["similarity_prev"] = np.nan
    photos["position_id"] = pd.array([pd.NA] * len(photos), dtype="Int64")
    if len(visible):
        stack = np.stack([signatures[image] for image in visible["image"]])
        ids, similar, positions = camera.assign_positions(visible["timestamp"], stack)
        photos.loc[visible.index, "similarity_prev"] = similar
        photos.loc[visible.index, "position_id"] = ids
    else:
        positions = pd.DataFrame(columns=camera.POSITION_COLUMNS)

    daylight = photos[photos["light"] == photo_tools.LIGHT_DAY]
    by_position = daylight.groupby("position_id")["green_fraction"]
    positions["daylight_frames"] = (positions["position_id"].map(by_position.size())
                                    .fillna(0).astype("int64"))
    positions["median_green"] = positions["position_id"].map(by_position.median())

    kept = {image: signatures[image] for image in photos.loc[usable, "image"]
            if image in signatures}
    store.save_photo_analysis(photos, kept)
    store.save_positions(positions)
    return PhotoAnalysis(photos=photos, positions=store.load_positions(),
                         measured=measured, reused=reused)


def _font() -> ImageFont.ImageFont:
    try:
        return ImageFont.load_default(size=15)
    except TypeError:                         # older Pillow
        return ImageFont.load_default()


def write_position_sheet(analysis: PhotoAnalysis, out_path: Path) -> Path | None:
    """A picture with one row per camera position: first, middle, last frame."""
    positions = analysis.positions
    if positions.empty:
        return None
    photos = analysis.photos
    sheet = Image.new("RGB", (TILE[0] * 3, len(positions) * (TILE[1] + LABEL_HEIGHT)),
                      (40, 40, 40))
    draw = ImageDraw.Draw(sheet)
    font = _font()
    for row, position in enumerate(positions.itertuples(index=False)):
        top = row * (TILE[1] + LABEL_HEIGHT)
        frames = photos[photos["position_id"] == position.position_id]
        daylight = frames[frames["light"] == photo_tools.LIGHT_DAY]
        frames = daylight if len(daylight) else frames
        green = "-" if pd.isna(position.median_green) else f"{position.median_green:.3f}"
        draw.text((6, top + 4),
                  f"Position {position.position_id}:  "
                  f"{position.first_timestamp:%d %b %H:%M} to "
                  f"{position.last_timestamp:%d %b %H:%M},  {position.frames} frames,  "
                  f"daylight {position.daylight_frames},  median green {green}",
                  fill=(255, 255, 255), font=font)
        picks = sorted({0, len(frames) // 2, len(frames) - 1})
        for column, pick in enumerate(picks):
            frame = frames.iloc[pick]
            try:
                tile = photo_tools.load_small(Path(frame["path"]), TILE)
            except Exception:
                continue
            sheet.paste(tile, (column * TILE[0], top + LABEL_HEIGHT))
            draw.text((column * TILE[0] + 6, top + LABEL_HEIGHT + 4),
                      f"{frame['timestamp']:%d %b %H:%M}", fill=(255, 255, 0), font=font)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, quality=85)
    return out_path
