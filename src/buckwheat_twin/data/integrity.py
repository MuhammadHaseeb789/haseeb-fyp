"""A plain-language account of how complete and reliable the recorded data is.

Every finding comes from a stated rule applied to the records; nothing is
scored or guessed. Each has one of four statuses:

  CONSISTENT      the check was made and found nothing wrong
  MISSING         information is absent (a gap, an empty value, a missing photo).
                  Missing data is not evidence that a sensor is faulty.
  CONFIRMED       a definite problem under a stated rule (a value the
                  instrument cannot produce, a damaged file, a duplicate time)
  NOT_EVALUATED   the records cannot answer the question (for example sensor
                  accuracy, which needs reference measurements)
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from . import photos as photo_tools
from . import quality
from .importer import ImportResult
from .schema import EXPECTED_INTERVAL_SECONDS, SENSORS

CONSISTENT, MISSING, CONFIRMED, NOT_EVALUATED = "consistent", "missing", "confirmed", "not_evaluated"
STATUS_TEXT = {CONSISTENT: "Consistent", MISSING: "Partly recorded",
               CONFIRMED: "Confirmed problem", NOT_EVALUATED: "Not evaluated"}
STATUS_LEVEL = {CONSISTENT: "good", MISSING: "warning", CONFIRMED: "critical",
                NOT_EVALUATED: "neutral"}


@dataclass(frozen=True)
class Finding:
    title: str
    status: str
    value: str          # the headline number or fact
    meaning: str        # what was found, in plain words
    why: str            # why it matters
    rule: str           # how it was decided


@dataclass(frozen=True)
class Overview:
    expected: int
    received: int
    first: pd.Timestamp | None
    last: pd.Timestamp | None

    @property
    def completeness(self) -> float:
        return self.received / self.expected if self.expected else 0.0


def overview(result: ImportResult) -> Overview:
    readings = result.readings
    if readings.empty:
        return Overview(0, 0, None, None)
    first, last = readings["timestamp"].min(), readings["timestamp"].max()
    expected = int((last - first).total_seconds() // EXPECTED_INTERVAL_SECONDS) + 1
    return Overview(expected, len(readings), first, last)


def _plural(count: int, word: str, plural: str | None = None) -> str:
    return f"{count:,} {word if count == 1 else (plural or word + 's')}"


def sensor_table(result: ImportResult) -> pd.DataFrame:
    """One row per sensor: values recorded, missing, impossible, availability."""
    issues = result.issues
    total = len(result.readings)
    rows = []
    for sensor in SENSORS:
        values = result.readings[sensor.name]
        impossible = int(((issues["column"] == sensor.name)
                          & (issues["code"] == quality.OUT_OF_RANGE)).sum())
        missing = int(values.isna().sum())
        usable = int(values.notna().sum()) - impossible
        rows.append({"sensor": sensor.label, "unit": sensor.unit, "device": sensor.device,
                     "usable": usable, "missing": missing, "impossible": impossible,
                     "availability": f"{usable / total:.1%}" if total else "–"})
    return pd.DataFrame(rows)


def findings(result: ImportResult, photos: pd.DataFrame, photos_measured: bool) -> list[Finding]:
    readings, issues, gaps, files = result.readings, result.issues, result.gaps, result.files
    codes = issues["code"].value_counts()
    summary = overview(result)
    found: list[Finding] = []

    # -- collection -----------------------------------------------------------------
    share = summary.completeness
    found.append(Finding(
        "Readings received", CONSISTENT if summary.received >= summary.expected else MISSING,
        f"{summary.received:,} of {summary.expected:,} expected ({share:.1%})",
        "Data collection is consistent: a reading arrived every five minutes."
        if summary.received >= summary.expected else
        f"Some readings are missing: {summary.expected - summary.received:,} five-minute slots "
        "between the first and last reading have no record.",
        "Missing readings leave holes in charts and reduce what forecasts can learn from.",
        "The logger records every five minutes; expected = five-minute slots from the first "
        "to the last reading."))

    if len(gaps):
        longest = gaps["minutes"].max() / 60
        found.append(Finding(
            "Logging gaps", MISSING,
            f"{_plural(len(gaps), 'gap')}, longest {longest:.1f} h",
            f"The logger recorded nothing {_plural(len(gaps), 'time')}, "
            f"{int(gaps['missing_readings'].sum()):,} readings in all. This shows when data is "
            "absent, not why: power, network or logger stops all look the same.",
            "Nothing is known about the greenhouse during a gap. Charts show gaps as grey "
            "bands and never draw lines across them; forecasts never fill them in.",
            "A gap is any pause longer than 1.5 times the five-minute interval."))
    else:
        found.append(Finding("Logging gaps", CONSISTENT, "None",
                             "The logger never paused for longer than expected.",
                             "Continuous records give complete charts and forecasts.",
                             "A gap is any pause longer than 1.5 times the five-minute interval."))

    steps = readings["timestamp"].diff().dt.total_seconds().dropna()
    regular = steps.between(EXPECTED_INTERVAL_SECONDS * 0.8, EXPECTED_INTERVAL_SECONDS * 1.2)
    irregular = int((~regular & (steps <= EXPECTED_INTERVAL_SECONDS * 1.5)).sum())
    found.append(Finding(
        "Sampling regularity", CONSISTENT if irregular == 0 else MISSING,
        f"{int(regular.sum()):,} of {len(steps):,} intervals are five minutes",
        "Apart from the gaps, readings arrived on the five-minute schedule."
        if irregular == 0 else
        f"{_plural(irregular, 'interval')} between readings "
        f"{'is' if irregular == 1 else 'are'} shorter or slightly longer than five minutes.",
        "Regular timing lets readings be compared and averaged fairly.",
        "Intervals between 4 and 6 minutes count as regular; longer ones are gaps."))

    duplicates = int(codes.get(quality.DUPLICATE_TIMESTAMP, 0))
    found.append(Finding(
        "Duplicate times", CONFIRMED if duplicates else CONSISTENT,
        _plural(duplicates, "duplicate") if duplicates else "None",
        f"{_plural(duplicates, 'reading')} repeated an earlier timestamp; the later copy was "
        "left out." if duplicates else "Every reading has its own timestamp.",
        "Two readings at one time would be counted twice in averages.",
        "Two rows with the same timestamp."))

    # -- values ---------------------------------------------------------------------
    missing_values = issues[issues["code"] == quality.MISSING_VALUE]
    if len(missing_values):
        by_sensor = missing_values["column"].value_counts()
        labels = {s.name: s.label for s in SENSORS}
        detail = ", ".join(f"{labels.get(k, k)} {v}" for k, v in by_sensor.head(4).items())
        found.append(Finding(
            "Empty sensor values", MISSING,
            f"{len(missing_values):,} values in {missing_values['timestamp'].nunique():,} readings",
            f"A probe reported nothing in some readings ({detail}). This does not show that the "
            "sensor is faulty; the reason is battery malfunction.",
            "Those moments are left blank in charts and are skipped by forecasts.",
            "A sensor column that is empty in a reading."))
    else:
        found.append(Finding("Empty sensor values", CONSISTENT, "None",
                             "Every reading has a value from every sensor.",
                             "Complete readings give complete charts.",
                             "A sensor column that is empty in a reading."))

    impossible = issues[issues["code"] == quality.OUT_OF_RANGE]
    found.append(Finding(
        "Impossible values", CONFIRMED if len(impossible) else CONSISTENT,
        _plural(len(impossible), "value") if len(impossible) else "None",
        f"{_plural(len(impossible), 'reading')} lie outside what the instrument can physically "
        "measure, so they cannot be real. They stay in the files and are hidden from charts, "
        "summaries and forecasts." if len(impossible) else
        "Every value lies within what its instrument can measure.",
        "An impossible value would distort averages and trends if it were used.",
        "Each sensor's physical or instrument limits (for example 0–100 % for humidity). "
        "These are not plant-comfort thresholds."))

    unreadable = int(codes.get(quality.NOT_A_NUMBER, 0))
    if unreadable:
        found.append(Finding(
            "Unreadable values", CONFIRMED, _plural(unreadable, "value"),
            f"{_plural(unreadable, 'value')} contain text that is not a number.",
            "They cannot be used and are treated as empty.",
            "A sensor field that is not empty and cannot be read as a number."))

    # -- files ----------------------------------------------------------------------
    damaged = files[files["nul_bytes"] > 0]
    skipped = int(files["skipped_lines"].sum())
    if len(damaged) or skipped:
        found.append(Finding(
            "File damage", CONFIRMED,
            f"{_plural(len(damaged), 'file')} with damaged bytes, {_plural(skipped, 'line')} skipped",
            (f"{_plural(len(damaged), 'daily file')} contain {int(damaged['nul_bytes'].sum()):,} "
             f"empty (NUL) bytes, a typical sign of a write interrupted by a power cut. They were "
             f"removed when reading. ") +
            (f"{_plural(skipped, 'line')} could not be read and were skipped."
             if skipped else "No reading was lost."),
            "Damage can hide readings; here the effect is listed so it can be checked.",
            "NUL bytes in a file, or a line with the wrong number of fields or an unreadable time."))
    else:
        found.append(Finding("File damage", CONSISTENT, f"{len(files)} files, all readable",
                             "Every line of every daily file could be read.",
                             "Readable files mean no reading was lost on the way in.",
                             "NUL bytes, wrong field counts or unreadable times."))

    # -- photos ---------------------------------------------------------------------
    status = photos["photo_status"].value_counts()
    ok = int(status.get(photo_tools.PHOTO_OK, 0))
    cloud = int(status.get(photo_tools.PHOTO_IN_CLOUD, 0))
    days = photos.loc[photos["photo_status"] == photo_tools.PHOTO_OK, "timestamp"].dt.normalize().nunique() \
        if len(photos) else 0
    found.append(Finding(
        "Photo collection", CONSISTENT,
        (f"{ok:,} photos over {days} days" + (f", {cloud:,} more in the cloud copy" if cloud else ""))
        if ok else "Photos not linked yet",
        "The fixed camera photographs the bed through the day; the hand-held side photos add "
        "the front, back, left and right views.",
        "Photos let the recorded conditions be compared with how the bed looked, and the "
        "flowers in them give the yield estimate.",
        "The photo named in each reading is looked up on disk."))
    if not photos_measured:
        found.append(Finding(
            "Photo light and camera positions", NOT_EVALUATED, "Not measured yet",
            "Photos have not been measured, so daylight frames and camera positions are unknown.",
            "Plant cover can only be compared between daylight photos from one camera position.",
            "Choose Measure photos on the Camera positions tab."))
    return found


def readings_per_day(result: ImportResult) -> pd.DataFrame:
    """For each calendar day: readings received, five-minute slots expected that day
    (only the part of the day inside the recording), and the share received."""
    readings = result.readings
    if readings.empty:
        return pd.DataFrame(columns=["day", "received", "expected", "share"])
    first, last = readings["timestamp"].min(), readings["timestamp"].max()
    counts = readings.groupby(readings["timestamp"].dt.normalize()).size()
    rows = []
    for day in pd.date_range(first.normalize(), last.normalize(), freq="D"):
        start, end = max(day, first), min(day + pd.Timedelta(days=1) - pd.Timedelta(seconds=1), last)
        expected = int((end - start).total_seconds() // EXPECTED_INTERVAL_SECONDS) + 1
        received = int(counts.get(day, 0))
        rows.append({"day": day, "received": received, "expected": expected,
                     "share": min(received / expected, 1.0) if expected else 0.0})
    return pd.DataFrame(rows)


def longest_gaps(result: ImportResult, count: int = 5) -> pd.DataFrame:
    """The longest logging gaps, longest first."""
    return result.gaps.sort_values("minutes", ascending=False).head(count).reset_index(drop=True)
