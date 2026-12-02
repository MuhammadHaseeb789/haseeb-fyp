"""Buckwheat flowers in the photographs.

Buckwheat flowers are small white clusters (racemes) held among green leaves.
Two kinds of photograph are read:

  top    the fixed camera above the bed. The white basin rim is fitted as a
         circle; small bright, unsaturated blobs next to foliage inside and
         just around it are flower clusters. The rim itself, cable ties and
         the white stand are excluded by size, shape and position.
  side   hand-held photos from the front, back, left and right. Against the
         white wall a flower is found by its texture: a compact group of tiny
         bright florets (small blobs), while stems and edges are lines.

Per photo: flower clusters, flower pixels, canopy pixels (green + flower), the
white (flower) share of the canopy and the green share of the frame.

Only numpy, scipy and Pillow are used.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

WORK_WIDTH = 960             # photos are measured at this width
TOP, SIDE = "top", "side"


@dataclass
class FlowerMeasure:
    clusters: int            # separate white flower clusters
    flower_px: int           # white flower pixels
    canopy_px: int           # green + flower pixels (the plant canopy)
    white_share: float       # flower pixels / canopy pixels, 0..1
    green_share: float       # canopy pixels / measured area, 0..1
    brightness: float
    ok: bool                 # False when the frame shows nothing usable


EMPTY = FlowerMeasure(0, 0, 0, 0.0, 0.0, 0.0, False)


def _load(source, width: int = WORK_WIDTH) -> np.ndarray:
    """RGB array scaled to `width` (portrait photos are scaled on their long side)."""
    image = source if isinstance(source, Image.Image) else Image.open(source)
    long_side = max(image.size)
    image.draft("RGB", (image.size[0] * width // long_side, image.size[1] * width // long_side))
    image = image.convert("RGB")
    scale = width / max(image.size)
    if abs(scale - 1) > 0.01:
        image = image.resize((max(1, round(image.size[0] * scale)), max(1, round(image.size[1] * scale))),
                             Image.Resampling.BILINEAR)
    return np.asarray(image)


def _hsv(rgb: np.ndarray):
    hsv = np.asarray(Image.fromarray(rgb).convert("HSV"))
    return hsv[..., 0].astype(np.int16), hsv[..., 1].astype(np.int16), hsv[..., 2].astype(np.int16)


def _green(rgb: np.ndarray, h, s) -> np.ndarray:
    f = rgb.astype(np.float32)
    total = f.sum(2) + 1e-6
    exg = (2 * f[..., 1] - f[..., 0] - f[..., 2]) / total
    return (exg > 0.07) & (h > 42) & (h < 128) & (s > 55)


def _near(mask: np.ndarray, size: int) -> np.ndarray:
    return ndimage.maximum_filter(mask.astype(np.uint8), size=size) > 0


def _blobs(candidates: np.ndarray, near_green: np.ndarray, inside: np.ndarray | None,
           min_area: int, max_area: int, max_aspect: float = 4.5, min_fill: float = 0.25) -> np.ndarray:
    """Pixels of the candidate blobs that look like flower clusters."""
    labels, n = ndimage.label(candidates, structure=np.ones((3, 3)))
    if n == 0:
        return np.zeros_like(candidates, bool)
    areas = np.bincount(labels.ravel(), minlength=n + 1)
    touches_green = np.bincount(labels.ravel(), weights=near_green.ravel(), minlength=n + 1) > 0
    keep = np.zeros(n + 1, bool)
    for i, box in enumerate(ndimage.find_objects(labels), start=1):
        if box is None or not (min_area <= areas[i] <= max_area) or not touches_green[i]:
            continue
        bh, bw = box[0].stop - box[0].start, box[1].stop - box[1].start
        if max(bw, bh) > max_aspect * max(1, min(bw, bh)) or areas[i] / float(bw * bh) < min_fill:
            continue
        if inside is not None and not inside[(box[0].start + box[0].stop) // 2, (box[1].start + box[1].stop) // 2]:
            continue
        keep[i] = True
    return keep[labels]


def _clusters(flower: np.ndarray, merge: int) -> int:
    """Neighbouring florets belong to one cluster: merge blobs within a few pixels."""
    merged = ndimage.maximum_filter(flower.astype(np.uint8), size=merge) > 0
    return int(ndimage.label(merged, structure=np.ones((3, 3)))[1])


def _rim(white: np.ndarray):
    """Circle (cx, cy, r) fitted to the white basin rim (RANSAC), or None."""
    h, w = white.shape
    ys, xs = np.nonzero(white[::2, ::2])
    if len(xs) < 300:
        return None
    pts = np.stack([xs, ys], 1).astype(np.float64)
    if len(pts) > 20000:
        pts = pts[np.random.default_rng(1).choice(len(pts), 20000, replace=False)]
    rng = np.random.default_rng(0)
    best, best_n = None, 0
    triples = rng.integers(0, len(pts), size=(1500, 3))
    for i, j, k in triples:
        a, b, c = pts[i], pts[j], pts[k]
        d = 2 * (a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]))
        if abs(d) < 1e-6:
            continue
        ux = ((a @ a) * (b[1] - c[1]) + (b @ b) * (c[1] - a[1]) + (c @ c) * (a[1] - b[1])) / d
        uy = ((a @ a) * (c[0] - b[0]) + (b @ b) * (a[0] - c[0]) + (c @ c) * (b[0] - a[0])) / d
        r = np.hypot(a[0] - ux, a[1] - uy)
        if not (w * 0.09 < r < w * 0.16):
            continue
        n = int((np.abs(np.hypot(pts[:, 0] - ux, pts[:, 1] - uy) - r) < 3).sum())
        if n > best_n:
            best, best_n = (ux * 2, uy * 2, r * 2), n
    return best


def measure_top(source, masks: bool = False):
    """Flowers in one photo from the fixed camera above the bed."""
    rgb = _load(source)
    h, w = rgb.shape[:2]
    hue, sat, val = _hsv(rgb)
    brightness = float(val.mean())
    if brightness < 60:
        return FlowerMeasure(0, 0, 0, 0.0, 0.0, brightness, False)
    green = _green(rgb, hue, sat)
    v_hi = max(170, int(np.percentile(val, 97)) - 25)
    white = (sat < 60) & (val >= v_hi)

    yy, xx = np.mgrid[0:h, 0:w]
    rim = _rim(white)
    if rim is not None:
        cx, cy, r = rim
        dist = np.hypot(xx - cx, yy - cy)
        bed = dist < r * 1.8                              # the bed and the plants leaning over the rim
        rim_band = (dist > r * 0.9) & (dist < r * 1.06)
    else:
        bed = np.ones((h, w), bool)
        rim_band = np.zeros((h, w), bool)

    candidates = ndimage.binary_opening(white & ~rim_band, structure=np.ones((2, 2)))
    # on the rim, only blobs much brighter than the rim and clearly next to leaves count
    on_rim = white & rim_band & (val >= min(254, v_hi + 18))
    near_green = _near(green, 9)
    flower = _blobs(candidates, near_green, bed, 6, 900)
    flower |= _blobs(ndimage.binary_opening(on_rim, structure=np.ones((2, 2))), _near(green, 5), None, 6, 300,
                     max_aspect=3.0, min_fill=0.35)
    canopy = (green & bed) | flower
    canopy_px, flower_px = int(canopy.sum()), int(flower.sum())
    result = FlowerMeasure(_clusters(flower, 7), flower_px, canopy_px,
                           flower_px / canopy_px if canopy_px else 0.0,
                           canopy_px / max(1, int(bed.sum())), brightness, True)
    return (result, rgb, green & bed, flower) if masks else result


SIDE_SIGMA = 1.3            # floret size in the side photos, pixels at WORK_WIDTH
SIDE_STRENGTH = 50.0        # blob strength (scaled Hessian determinant) of one floret
SIDE_FLORETS = 4            # florets that make a flower cluster


def _side_flowers(val: np.ndarray, sat: np.ndarray) -> np.ndarray:
    """Flower clusters in a side photo. Against the white wall and basin a
    flower is not brighter than its background, but it is textured: a cluster
    is several tiny bright florets close together. Florets are found as small
    bright blobs (Hessian determinant), stems and edges drop out because they
    are lines, and only compact groups of several florets are kept."""
    v = val.astype(np.float32)
    sg = SIDE_SIGMA
    hxx = ndimage.gaussian_filter(v, sg, order=(0, 2))
    hyy = ndimage.gaussian_filter(v, sg, order=(2, 0))
    hxy = ndimage.gaussian_filter(v, sg, order=(1, 1))
    det = (hxx * hyy - hxy ** 2) * sg ** 4
    blob = (hxx < 0) & (hyy < 0) & (det > SIDE_STRENGTH) & (sat < 45) & (val > 170)
    peaks = (ndimage.maximum_filter(np.where(blob, det, 0), 5) == det) & blob
    groups, n = ndimage.label(ndimage.maximum_filter(peaks.astype(np.uint8), 9) > 0)
    if n == 0:
        return np.zeros_like(peaks)
    count = np.bincount(groups[peaks], minlength=n + 1)
    good = count >= SIDE_FLORETS
    good[0] = False
    for i, box in enumerate(ndimage.find_objects(groups), start=1):
        if box is None or not good[i]:
            continue
        hh, ww = box[0].stop - box[0].start, box[1].stop - box[1].start
        if max(hh, ww) > 2.2 * min(hh, ww) or max(hh, ww) > 45:     # stems, rims, edges
            good[i] = False
    return good[groups] & (ndimage.maximum_filter(peaks.astype(np.uint8), 3) > 0)


def measure_side(source, masks: bool = False):
    """Flowers in one hand-held side photo (front, back, left or right)."""
    rgb = _load(source)
    hue, sat, val = _hsv(rgb)
    brightness = float(val.mean())
    if brightness < 50:
        return FlowerMeasure(0, 0, 0, 0.0, 0.0, brightness, False)
    green = _green(rgb, hue, sat)
    flower = _side_flowers(val, sat)
    canopy = green | flower
    canopy_px, flower_px = int(canopy.sum()), int(flower.sum())
    result = FlowerMeasure(_clusters(flower, 9), flower_px, canopy_px,
                           flower_px / canopy_px if canopy_px else 0.0,
                           canopy_px / green.size, brightness, True)
    return (result, rgb, green, flower) if masks else result


def measure(path, kind: str = TOP) -> FlowerMeasure:
    try:
        return measure_side(path) if kind == SIDE else measure_top(path)
    except (OSError, ValueError):
        return EMPTY


def overlay(path, kind: str = TOP) -> Image.Image:
    """The photo with found flowers painted magenta and foliage tinted (for checking)."""
    found = (measure_side if kind == SIDE else measure_top)(path, masks=True)
    if not isinstance(found, tuple):
        return Image.fromarray(_load(path))
    _, rgb, green, flower = found
    rgb = rgb.copy()
    rgb[green] = (0.55 * rgb[green] + 0.45 * np.array([60, 200, 60])).astype(np.uint8)
    rgb[ndimage.maximum_filter(flower.astype(np.uint8), 3) > 0] = (255, 0, 255)
    return Image.fromarray(rgb)


# ---- finding the photographs ----------------------------------------------------------

SIDE_NAMES = ("front", "back", "left", "right")


def side_photos(folder: Path) -> list[tuple[str, str, Path]]:
    """(date YYYY-MM-DD, side, path) for the side photos under
    <folder>/<year>/<month>/<day>/<front|back|left|right>.jpeg."""
    folder = Path(folder)
    found = []
    if not folder.is_dir():
        return found
    for path in folder.glob("*/*/*/*"):
        side = path.stem.strip().lower()
        if side not in SIDE_NAMES or path.suffix.lower() not in (".jpg", ".jpeg", ".png"):
            continue
        try:
            year, month, day = (int(part) for part in path.parts[-4:-1])
        except ValueError:
            continue
        found.append((f"{year:04d}-{month:02d}-{day:02d}", side, path))
    return sorted(found)
