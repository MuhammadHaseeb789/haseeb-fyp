"""Read-only overview of the photographs.

Produces two files in the reports folder (never in the dataset):

  photo_contact_sheet.jpg  three daytime thumbnails per day, in date order
  photo_stats.csv          one line per photograph with simple measurements

Columns in photo_stats.csv:
  brightness      mean pixel brightness, 0 (black) to 255 (white)
  green_fraction  share of pixels that look like green vegetation, 0 to 1.
                  This counts weeds and grass as well as the crop.
  similarity_prev how alike this photo is to the previous daylight photo,
                  -1 to 1. A sharp drop suggests the camera was moved.

Usage (from the project root):
    python scripts\\photo_overview.py
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from audit_dataset import DEFAULT_DATA, DEFAULT_IMAGES, PROJECT_ROOT, read_rows

DARK_BRIGHTNESS = 20.0        # below this a frame is treated as a night frame
GREEN_THRESHOLD = 0.10        # excess-green index above this counts as vegetation
SHEET_HOURS = (9, 12, 15)     # target times of day for the contact sheet
SHEET_TOLERANCE_MIN = 90      # how far from the target time a photo may be
TILE_W, TILE_H, LABEL_H = 320, 180, 22
SHEET_COLUMNS = 6


def load_small(path: Path, size: tuple[int, int]) -> Image.Image:
    """Open a JPEG at reduced size without decoding it at full resolution."""
    image = Image.open(path)
    image.draft("RGB", (size[0] * 2, size[1] * 2))
    return image.convert("RGB").resize(size)


def measure(image: Image.Image) -> tuple[float, float, np.ndarray]:
    """Return (brightness, green fraction, normalised signature) for a photo."""
    pixels = np.asarray(image, dtype=np.float32)
    brightness = pixels.mean(axis=2)
    total = pixels.sum(axis=2) + 1e-6
    excess_green = (2 * pixels[..., 1] - pixels[..., 0] - pixels[..., 2]) / total
    green = (excess_green > GREEN_THRESHOLD) & (brightness > 30)
    grey = np.asarray(image.convert("L").resize((32, 18)), dtype=np.float32)
    signature = (grey - grey.mean()) / (grey.std() + 1e-6)
    return float(brightness.mean()), float(green.mean()), signature


def label_font() -> ImageFont.ImageFont:
    try:
        return ImageFont.load_default(size=14)
    except TypeError:            # older Pillow versions
        return ImageFont.load_default()


def main() -> None:
    parser = argparse.ArgumentParser(description="Read-only photo overview")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--images", type=Path, default=DEFAULT_IMAGES)
    parser.add_argument("--out", type=Path, default=PROJECT_ROOT / "reports")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    # 1. Every sensor row that has a readable photograph on disk.
    records: list[tuple[datetime, str, Path]] = []
    for csv_path in sorted(args.data.rglob("sensor_data.csv")):
        rows, _, _ = read_rows(csv_path)
        for row in rows:
            relative = row["image"].strip().replace("\\", "/")
            path = args.images / relative
            if path.is_file() and path.stat().st_size > 0:
                taken = datetime.strptime(row["timestamp"].strip(), "%Y-%m-%d %H:%M:%S")
                records.append((taken, relative, path))
    records.sort()
    print(f"photos to read: {len(records)}")

    # 2. Measurements for every photograph.
    stats_path = args.out / "photo_stats.csv"
    previous_signature = None
    dark = failed = 0
    with stats_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["timestamp", "image", "brightness",
                         "green_fraction", "similarity_prev"])
        for index, (taken, relative, path) in enumerate(records, start=1):
            try:
                brightness, green, signature = measure(load_small(path, (240, 135)))
            except Exception as error:          # damaged file: report and move on
                failed += 1
                print(f"  could not read {relative}: {error}")
                continue
            similarity = ""
            if brightness < DARK_BRIGHTNESS:
                dark += 1
            else:
                if previous_signature is not None:
                    similarity = f"{float((signature * previous_signature).mean()):.3f}"
                previous_signature = signature
            writer.writerow([taken.strftime("%Y-%m-%d %H:%M:%S"), relative,
                             f"{brightness:.1f}", f"{green:.4f}", similarity])
            if index % 500 == 0:
                print(f"  {index} done")

    # 3. Contact sheet: one row of slots per day, nearest photo to each target time.
    days = sorted({taken.date() for taken, _, _ in records})
    slots = [(day, hour) for day in days for hour in SHEET_HOURS]
    rows_needed = -(-len(slots) // SHEET_COLUMNS)
    sheet = Image.new("RGB", (SHEET_COLUMNS * TILE_W,
                              rows_needed * (TILE_H + LABEL_H)), (40, 40, 40))
    draw = ImageDraw.Draw(sheet)
    font = label_font()
    for number, (day, hour) in enumerate(slots):
        x = (number % SHEET_COLUMNS) * TILE_W
        y = (number // SHEET_COLUMNS) * (TILE_H + LABEL_H)
        target = datetime(day.year, day.month, day.day, hour)
        candidates = [(abs((taken - target).total_seconds()), taken, path)
                      for taken, _, path in records if taken.date() == day]
        candidates = [c for c in candidates if c[0] <= SHEET_TOLERANCE_MIN * 60]
        if candidates:
            _, taken, path = min(candidates)
            try:
                sheet.paste(load_small(path, (TILE_W, TILE_H)), (x, y + LABEL_H))
                label = taken.strftime("%d %b %H:%M")
            except Exception:
                label = f"{day:%d %b} {hour:02d}:00 unreadable"
        else:
            label = f"{day:%d %b} {hour:02d}:00 no photo"
        draw.text((x + 6, y + 3), label, fill=(255, 255, 255), font=font)
    sheet_path = args.out / "photo_contact_sheet.jpg"
    sheet.save(sheet_path, quality=85)

    print(f"night (dark) frames: {dark}   unreadable: {failed}")
    print(f"wrote {stats_path}")
    print(f"wrote {sheet_path}  ({sheet.width}x{sheet.height})")


if __name__ == "__main__":
    main()
