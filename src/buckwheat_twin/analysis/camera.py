"""Work out when the camera was moved.

Plant size in a photo can only be compared between frames taken from the
same place, so the photo series is divided into camera positions.

Method, using each frame's signature (see data.photos):
  1. Go through the visible frames in time order. A new stretch starts when
     a frame is unlike the one before it (similarity below BREAK_BELOW).
  2. Stretches shorter than MIN_FRAMES are "unsettled": someone was handling
     the camera or standing in view. They get no position.
  3. Neighbouring settled stretches that look alike (similarity of their
     average frames at least MERGE_ABOVE) are the same position. This joins
     a view that continues after a night or a brief disturbance.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

BREAK_BELOW = 0.60
MERGE_ABOVE = 0.85
MIN_FRAMES = 5
UNSETTLED = 0

POSITION_COLUMNS = ["position_id", "first_timestamp", "last_timestamp", "frames"]


def similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Correlation of two signatures: 1 identical view, about 0 unrelated."""
    return float(np.mean(a * b))


def _normalised_mean(signatures: np.ndarray) -> np.ndarray:
    mean = signatures.mean(axis=0)
    return (mean - mean.mean()) / (mean.std() + 1e-6)


def assign_positions(timestamps: pd.Series, signatures: np.ndarray,
                     break_below: float = BREAK_BELOW,
                     merge_above: float = MERGE_ABOVE,
                     min_frames: int = MIN_FRAMES
                     ) -> tuple[np.ndarray, np.ndarray, pd.DataFrame]:
    """Give every visible frame a camera position.

    timestamps and signatures must be in time order and the same length.
    Returns (position id per frame, similarity to previous frame per frame,
    table of positions). Position 0 means unsettled.
    """
    count = len(timestamps)
    position_ids = np.zeros(count, dtype=np.int64)
    previous_similarity = np.full(count, np.nan)
    if count == 0:
        return position_ids, previous_similarity, pd.DataFrame(columns=POSITION_COLUMNS)

    stretch = np.zeros(count, dtype=np.int64)
    for index in range(1, count):
        previous_similarity[index] = similarity(signatures[index], signatures[index - 1])
        stretch[index] = stretch[index - 1] + (previous_similarity[index] < break_below)

    next_id = 0
    last_reference = None
    for number in range(stretch[-1] + 1):
        members = np.flatnonzero(stretch == number)
        if len(members) < min_frames:
            continue
        reference = _normalised_mean(signatures[members])
        if last_reference is None or similarity(reference, last_reference) < merge_above:
            next_id += 1
        position_ids[members] = next_id
        last_reference = reference

    stamps = pd.Series(timestamps).reset_index(drop=True)
    rows = []
    for position in range(1, next_id + 1):
        members = np.flatnonzero(position_ids == position)
        rows.append((position, stamps[members[0]], stamps[members[-1]], len(members)))
    return position_ids, previous_similarity, pd.DataFrame(rows, columns=POSITION_COLUMNS)
