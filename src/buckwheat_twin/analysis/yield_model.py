"""Seed yield estimated from the flowers counted in the photographs.

Chain of the estimate, each step with its parameter (all can be changed):

  1. Flower clusters on the bed each day
       top camera: median of the day's midday photos (a person or a shadow in
       one photo does not move it), divided by the share of clusters the
       camera can see from above (TOP_VISIBILITY).
       side photos: the four sides together, divided by SIDE_OVERLAP (a
       cluster can be seen from two sides) and with the count the method
       finds on leaves before flowering (its background) taken away.
       The camera, which sees the bed the same way every day, leads; the side
       photos are used on days it has no midday photo.
  2. Flowers opening per day = clusters * FLOWERS_PER_CLUSTER_DAY. A buckwheat
     flower is open for one day; a cluster opens one to three a day.
  3. Total flowers = the sum over the flowering days so far, plus the days
     ahead (the recent level, slowly fading as the crop ripens).
  4. Seeds = flowers * seed set. Buckwheat sets seed in only part of its
     flowers (field crops about 10-30 %, SEED_SET); in a closed greenhouse
     with few pollinators it is lower, and heat above 30 °C during flowering
     lowers it further (heat_factor).
  5. Yield (g) = seeds * thousand-kernel weight / 1000 (TKW 29 g).

The result is given as a range from the uncertainty of steps 1 and 4.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from . import flowers, science


@dataclass(frozen=True)
class YieldParameters:
    plants: int = 45
    top_visibility: float = 0.6            # share of clusters the top camera sees
    side_overlap: float = 1.6              # four sides count some clusters twice
    flowers_per_cluster_day: float = 2.0
    seed_set: float = 0.20                 # share of flowers that set a seed
    seed_set_low: float = 0.10
    seed_set_high: float = 0.30
    tkw_g: float = 29.0                    # thousand-kernel weight, grams
    fade_per_day: float = 0.94             # flowering fades as the crop ripens
    midday: tuple = (9, 16)                # hours whose camera photos are used


DEFAULT = YieldParameters()


def heat_factor(t_max: float) -> float:
    """Seed set relative to a cool day: buckwheat pollen suffers above 30 °C."""
    if not np.isfinite(t_max):
        return 1.0
    return float(np.clip(1 - 0.03 * max(0.0, t_max - 30.0), 0.55, 1.0))


def daily_flowers(measures: pd.DataFrame, params: YieldParameters = DEFAULT) -> pd.DataFrame:
    """One row per day: top-camera clusters and white share, side clusters,
    and the estimated clusters on the whole bed."""
    columns = ["top_clusters", "top_white", "top_canopy", "side_clusters", "side_white", "photos", "clusters"]
    if measures is None or measures.empty:
        return pd.DataFrame(columns=columns)
    good = measures[measures["ok"] == 1].copy()
    if good.empty:
        return pd.DataFrame(columns=columns)
    good["date"] = pd.to_datetime(good["date"])
    top = good[good["kind"] == flowers.TOP]
    if not top.empty:
        hour = pd.to_numeric(top["time"].str.slice(0, 2), errors="coerce")
        top = top[(hour >= params.midday[0]) & (hour < params.midday[1])]
    side = good[good["kind"] == flowers.SIDE]
    out = pd.DataFrame()
    if not top.empty:
        grouped = top.groupby("date")
        out["top_clusters"] = grouped["clusters"].median()
        out["top_white"] = grouped["white_share"].median()
        out["top_canopy"] = grouped["green_share"].median()
        out["photos"] = grouped.size()
    if not side.empty:
        per_day = side.groupby("date")
        sides = per_day["clusters"].sum() / per_day.size() * 4      # as if all four sides were taken
        background = _side_background(sides)
        out = out.join(pd.DataFrame({
            "side_clusters": ((sides - background).clip(lower=0) / params.side_overlap),
            "side_white": per_day["white_share"].mean()}), how="outer")
    for column in columns:
        if column not in out:
            out[column] = np.nan
    # the fixed camera sees the bed the same way every day, so it leads; the
    # side photos fill the days it has no midday photo
    out["clusters"] = (out["top_clusters"] / params.top_visibility).fillna(out["side_clusters"])
    out["photos"] = out["photos"].fillna(0).astype(int)
    out.index.name = "date"
    return out[columns].sort_index()


def _side_background(sides: pd.Series) -> float:
    """What the side method finds before the crop flowers (leaf glints, stems):
    the lowest quarter of the days."""
    if len(sides) < 4:
        return 0.0
    return float(sides.quantile(0.25))


@dataclass
class YieldEstimate:
    daily: pd.DataFrame            # per day: clusters, opening flowers, seeds (past and ahead)
    flowers_so_far: float
    flowers_total: float
    seeds: float
    grams: float
    grams_low: float
    grams_high: float
    per_plant_g: float
    flowering_start: pd.Timestamp | None
    peak_day: pd.Timestamp | None
    harvest_day: pd.Timestamp | None
    white_share: float             # latest flower share of the canopy
    params: YieldParameters


def estimate(flower_days: pd.DataFrame, conditions: pd.DataFrame | None,
             today: pd.Timestamp | None = None, params: YieldParameters = DEFAULT,
             heat: float = 0.0) -> YieldEstimate | None:
    """The yield estimate. `conditions` (daily table with totals) gives each
    day's top temperature and the crop's thermal age for the days ahead; `heat`
    adds °C to the days ahead (what-if)."""
    days = flower_days.dropna(subset=["clusters"])
    if days.empty:
        return None
    today = pd.Timestamp(today or pd.Timestamp.now()).normalize()
    clusters = days["clusters"].astype("float64")
    full_index = pd.date_range(clusters.index.min(), clusters.index.max(), freq="D")
    clusters = clusters.reindex(full_index).interpolate(limit_direction="both")
    peak = float(clusters.max())
    flowering = clusters[clusters >= 0.15 * peak] if peak > 0 else clusters.iloc[0:0]
    start = flowering.index.min() if not flowering.empty else None

    # the days ahead: from the last counted day to harvest
    last = clusters.index.max()
    harvest = _harvest_day(conditions, last)
    recent = float(clusters.tail(5).mean())
    ahead_index = pd.date_range(last + pd.Timedelta(days=1), max(harvest, last), freq="D") \
        if harvest > last else pd.DatetimeIndex([])
    ahead = pd.Series([recent * params.fade_per_day ** (k + 1) for k in range(len(ahead_index))],
                      index=ahead_index, dtype="float64")
    every = pd.concat([clusters, ahead])
    table = pd.DataFrame({"clusters": every})
    table["ahead"] = table.index > last
    table["opening"] = table["clusters"] * params.flowers_per_cluster_day
    t_max = pd.Series(np.nan, index=table.index)
    if conditions is not None and not conditions.empty:
        t_max = conditions["t_max"].reindex(table.index)
        t_max = t_max.fillna(float(conditions["t_max"].tail(7).mean()))
    t_max = t_max + np.where(table["ahead"], heat, 0.0)
    table["t_max"] = t_max
    table["seed_set"] = params.seed_set * np.array([heat_factor(v) for v in t_max])
    table["seeds"] = table["opening"] * table["seed_set"]
    table["grams"] = table["seeds"] * params.tkw_g / 1000

    so_far = float(table.loc[~table["ahead"], "opening"].sum())
    total = float(table["opening"].sum())
    seeds = float(table["seeds"].sum())
    grams = float(table["grams"].sum())
    scale_low = params.seed_set_low / params.seed_set * 0.85
    scale_high = params.seed_set_high / params.seed_set * 1.15
    latest_white = float(days["top_white"].dropna().iloc[-1]) if days["top_white"].notna().any() else \
        float(days["side_white"].dropna().iloc[-1]) if days["side_white"].notna().any() else 0.0
    return YieldEstimate(daily=table, flowers_so_far=so_far, flowers_total=total, seeds=seeds, grams=grams,
                         grams_low=grams * scale_low, grams_high=grams * scale_high,
                         per_plant_g=grams / max(1, params.plants), flowering_start=start,
                         peak_day=clusters.idxmax() if peak > 0 else None, harvest_day=harvest,
                         white_share=latest_white, params=params)


def _harvest_day(conditions: pd.DataFrame | None, after: pd.Timestamp) -> pd.Timestamp:
    """When the crop reaches its maturity thermal age (GDD_MATURITY)."""
    if conditions is None or conditions.empty or "cum_gdd" not in conditions:
        return after + pd.Timedelta(days=21)
    reached = conditions.index[conditions["cum_gdd"] >= science.GDD_MATURITY]
    if len(reached):
        return max(reached[0], after)
    last = conditions.index.max()
    rate = float(conditions["gdd"].tail(7).mean()) or 10.0
    remaining = (science.GDD_MATURITY - float(conditions["cum_gdd"].iloc[-1])) / max(rate, 1.0)
    return max(last + pd.Timedelta(days=int(np.ceil(remaining))), after)


# ---- reading the photographs ---------------------------------------------------------

def photo_jobs(session_photos: pd.DataFrame, side_root: Path, done: dict[str, float],
               params: YieldParameters = DEFAULT, every_minutes: int = 15) -> list[tuple]:
    """(path, kind, date, time, side) for photos not yet measured: camera photos
    in the midday hours, one per `every_minutes`, and every side photo."""
    jobs = []
    if session_photos is not None and not session_photos.empty:
        photos = session_photos[session_photos["photo_status"] == "OK"]
        times = pd.to_datetime(photos["timestamp"])
        keep = (times.dt.hour >= params.midday[0]) & (times.dt.hour < params.midday[1])
        photos, times = photos[keep], times[keep]
        slot = times.dt.floor(f"{every_minutes}min")
        first = ~slot.duplicated()
        for path, moment in zip(photos.loc[first, "path"], times[first]):
            if path not in done:
                jobs.append((path, flowers.TOP, f"{moment:%Y-%m-%d}", f"{moment:%H:%M:%S}", ""))
    for date, side, path in flowers.side_photos(side_root):
        if str(path) not in done:
            jobs.append((str(path), flowers.SIDE, date, None, side))
    return jobs


def measure_job(job: tuple) -> tuple:
    path, kind, date, time, side = job
    m = flowers.measure(path, kind)
    try:
        mtime = Path(path).stat().st_mtime
    except OSError:
        mtime = None
    return (path, kind, date, time, side, m.clusters, m.flower_px, m.canopy_px,
            m.white_share, m.green_share, m.brightness, int(m.ok), mtime)
