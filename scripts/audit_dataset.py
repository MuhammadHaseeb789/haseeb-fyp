"""Read-only audit of the greenhouse dataset.

Checks every sensor row against the photographs on disk and prints a
summary. It never writes, renames, or deletes anything in the dataset.

Usage (from the project root):
    python scripts\\audit_dataset.py
    python scripts\\audit_dataset.py --data <folder> --images <folder>

--data    folder that contains the year folders with sensor_data.csv files
--images  folder that the "image" column is relative to
"""

from __future__ import annotations

import argparse
import csv
import statistics
from collections import Counter, defaultdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA = PROJECT_ROOT / "dataset" / "data" / "data"
DEFAULT_IMAGES = PROJECT_ROOT / "dataset" / "images"
PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png"}
SOF_MARKERS = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
               0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


def read_rows(csv_path: Path) -> tuple[list[dict], int, int]:
    """Return (valid rows, incomplete rows, NUL byte count) for one CSV file."""
    raw = csv_path.read_bytes()
    nul_bytes = raw.count(b"\x00")
    text = raw.replace(b"\x00", b"").decode("utf-8", errors="replace")
    rows, incomplete = [], 0
    for row in csv.DictReader(text.splitlines()):
        if (row.get("timestamp") or "").strip() and (row.get("image") or "").strip():
            rows.append(row)
        else:
            incomplete += 1
    return rows, incomplete, nul_bytes


def jpeg_size(path: Path) -> tuple[int, int] | None:
    """Return (width, height) from the JPEG header, or None if unreadable."""
    try:
        with path.open("rb") as f:
            if f.read(2) != b"\xff\xd8":
                return None
            while True:
                byte = f.read(1)
                if not byte:
                    return None
                if byte != b"\xff":
                    continue
                marker = f.read(1)
                while marker == b"\xff":
                    marker = f.read(1)
                if not marker:
                    return None
                code = marker[0]
                if code in (0x01, 0xD8) or 0xD0 <= code <= 0xD7:
                    continue
                if code in (0xD9, 0xDA):
                    return None
                length_bytes = f.read(2)
                if len(length_bytes) < 2:
                    return None
                length = int.from_bytes(length_bytes, "big")
                if code in SOF_MARKERS:
                    data = f.read(5)
                    if len(data) < 5:
                        return None
                    return (int.from_bytes(data[3:5], "big"),
                            int.from_bytes(data[1:3], "big"))
                f.seek(length - 2, 1)
    except OSError:
        return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Read-only dataset audit")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--images", type=Path, default=DEFAULT_IMAGES)
    args = parser.parse_args()

    print("DATASET AUDIT (read-only)")
    print(f"data root   : {args.data}")
    print(f"images root : {args.images}")
    for folder in (args.data, args.images):
        if not folder.is_dir():
            print(f"ERROR: folder not found: {folder}")
            return

    # 1. Photographs that exist on disk, keyed by lower-case relative path.
    on_disk: dict[str, Path] = {}
    other_files = Counter()
    for path in args.images.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() in PHOTO_EXTENSIONS:
            on_disk[path.relative_to(args.images).as_posix().lower()] = path
        else:
            other_files[path.suffix.lower() or "(none)"] += 1

    # 2. Sensor rows and the photograph each one points to.
    csv_files = sorted(args.data.rglob("sensor_data.csv"))
    per_day: dict[str, list[tuple[str, str]]] = defaultdict(list)
    total_rows = total_incomplete = 0
    damaged: list[str] = []
    for csv_path in csv_files:
        rows, incomplete, nul_bytes = read_rows(csv_path)
        total_rows += len(rows)
        total_incomplete += incomplete
        if nul_bytes:
            damaged.append(f"{csv_path.relative_to(args.data)} ({nul_bytes} NUL bytes)")
        for row in rows:
            image = row["image"].strip().replace("\\", "/").lower()
            day = image.rsplit("/", 1)[0]
            per_day[day].append((row["timestamp"].strip(), image))

    print(f"csv files: {len(csv_files)}   valid rows: {total_rows}   "
          f"incomplete rows: {total_incomplete}")
    for item in damaged:
        print(f"csv file with NUL bytes: {item}")
    print()
    print(f"{'day folder':<20}{'rows':>6}{'on disk':>9}{'linked':>8}"
          f"{'missing':>9}{'orphans':>9}  missing rows (time span, runs)")

    totals = Counter()
    disk_by_day = Counter(key.rsplit("/", 1)[0] for key in on_disk)
    orphan_list: list[str] = []
    for day in sorted(set(per_day) | set(disk_by_day)):
        rows = per_day.get(day, [])
        missing_times, runs, previous_missing = [], 0, False
        linked = 0
        for timestamp, image in rows:
            if image in on_disk:
                linked += 1
                previous_missing = False
            else:
                missing_times.append(timestamp[11:16])
                if not previous_missing:
                    runs += 1
                previous_missing = True
        day_images = {image for _, image in rows}
        day_orphans = sorted(key for key in on_disk
                             if key.rsplit("/", 1)[0] == day
                             and key not in day_images)
        orphan_list.extend(day_orphans)
        span = (f"{missing_times[0]} to {missing_times[-1]}, {runs} run(s)"
                if missing_times else "-")
        print(f"{day:<20}{len(rows):>6}{disk_by_day.get(day, 0):>9}{linked:>8}"
              f"{len(missing_times):>9}{len(day_orphans):>9}  {span}")
        totals.update(rows=len(rows), disk=disk_by_day.get(day, 0), linked=linked,
                      missing=len(missing_times), orphans=len(day_orphans))
    print(f"{'TOTAL':<20}{totals['rows']:>6}{totals['disk']:>9}{totals['linked']:>8}"
          f"{totals['missing']:>9}{totals['orphans']:>9}")

    # 3. Basic checks on the photograph files themselves.
    print()
    extensions = Counter(path.suffix.lower() for path in on_disk.values())
    print(f"photo files: {len(on_disk)}   by extension: {dict(extensions)}")
    if other_files:
        print(f"non-photo files in images folder: {dict(other_files)}")
    sizes = [path.stat().st_size for path in on_disk.values()]
    if sizes:
        print(f"file size in bytes: min {min(sizes):,}   "
              f"median {int(statistics.median(sizes)):,}   max {max(sizes):,}   "
              f"total {sum(sizes) / 1_048_576:,.1f} MB")
        print(f"zero-byte files: {sum(1 for s in sizes if s == 0)}")
    dimensions = Counter()
    unreadable = []
    for key, path in on_disk.items():
        if path.suffix.lower() in {".jpg", ".jpeg"}:
            size = jpeg_size(path)
            if size is None:
                unreadable.append(key)
            else:
                dimensions[f"{size[0]}x{size[1]}"] += 1
    print(f"JPEG dimensions (width x height): {dict(dimensions)}")
    print(f"JPEG files with unreadable header: {len(unreadable)}")
    for key in unreadable[:10]:
        print(f"    {key}")
    if orphan_list:
        print("photos on disk that no sensor row points to (first 10):")
        for key in orphan_list[:10]:
            print(f"    {key}")


if __name__ == "__main__":
    main()
