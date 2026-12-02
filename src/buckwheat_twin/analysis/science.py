"""Plant-science numbers from the greenhouse readings.

  VPD   vapour pressure deficit, kPa. How strongly the air pulls water out of
        the leaves. Saturation vapour pressure by the Tetens formula:
            SVP = 0.6108 * exp(17.27 T / (T + 237.3))   (kPa, T in °C)
            VPD = SVP * (1 - RH / 100)
        Comfortable for most crops: about 0.4 to 1.2 kPa. Below 0.4 the air is
        too damp (disease, weak transpiration); above 1.6 the plant closes its
        stomata and growth slows.
  DLI   daily light integral, mol/m²/day: all the photosynthetic light (PAR)
        that reached the bed in one day. With readings every five minutes,
            DLI = mean PAR over the day (µmol/m²/s) * 86 400 s / 1 000 000
        Buckwheat grows well from about 12 mol/m²/day upwards.
  GDD   growing degree days, °C·day: the heat the crop has accumulated above
        its base temperature. Each reading adds
            (min(max(T, T_base), T_upper) - T_base) * (its share of the day)
        with T_base = 7 °C and T_upper = 30 °C for buckwheat. Summed from
        sowing, GDD tells the crop's thermal age, which drives its stages.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

T_BASE = 7.0                 # °C, buckwheat base temperature
T_UPPER = 30.0               # °C, no extra development above this
VPD_LOW, VPD_HIGH = 0.4, 1.2  # comfortable band, kPa
VPD_STRESS = 1.6
DLI_GOOD = 12.0              # mol/m²/day
GDD_FLOWERING = 450.0        # °C·day from sowing to first flowers (about)
GDD_FLOWERING_END = 900.0    # °C·day when most racemes have opened
GDD_RIPENING = 1000.0        # °C·day when growth starts to fade as seeds ripen
GDD_MATURITY = 1250.0        # °C·day from sowing to harvest-ready seed (about)

DAILY_COLUMNS = ["t_mean", "t_min", "t_max", "rh_mean", "vpd_mean", "vpd_day", "vpd_max",
                 "dli", "gdd", "soil_moisture", "soil_temp", "co2", "par_max", "readings"]


def svp(temperature):
    """Saturation vapour pressure, kPa."""
    t = np.asarray(temperature, dtype="float64")
    return 0.6108 * np.exp(17.27 * t / (t + 237.3))


def vpd(temperature, humidity):
    """Vapour pressure deficit, kPa."""
    rh = np.clip(np.asarray(humidity, dtype="float64"), 0, 100)
    return svp(temperature) * (1 - rh / 100.0)


def gdd_rate(temperature):
    """Degree-days per day at a constant temperature."""
    t = np.asarray(temperature, dtype="float64")
    return np.clip(t, T_BASE, T_UPPER) - T_BASE


def vpd_state(value: float | None) -> tuple[str, str]:
    """(word, level) for a VPD value."""
    if value is None or not np.isfinite(value):
        return "–", "neutral"
    if value < VPD_LOW:
        return "Humid air", "info"
    if value <= VPD_HIGH:
        return "Comfortable", "good"
    if value <= VPD_STRESS:
        return "Drying air", "warning"
    return "Plant stress", "critical"


def dli_state(value: float | None) -> tuple[str, str]:
    if value is None or not np.isfinite(value):
        return "–", "neutral"
    if value >= DLI_GOOD:
        return "Good light", "good"
    if value >= 8:
        return "Moderate light", "warning"
    return "Low light", "info"


def daily_table(clean: pd.DataFrame) -> pd.DataFrame:
    """One row per calendar day with the plant-science numbers (DAILY_COLUMNS).
    Days are continuous from the first to the last reading; a day without
    readings takes the values of the days around it."""
    if clean is None or clean.empty:
        return pd.DataFrame(columns=DAILY_COLUMNS)
    frame = clean.copy()
    frame["date"] = frame["timestamp"].dt.normalize()
    t, rh = frame.get("air_temp"), frame.get("humidity")
    frame["vpd"] = vpd(t, rh) if t is not None and rh is not None else np.nan
    frame["gdd_rate"] = gdd_rate(t) if t is not None else np.nan
    moisture = [c for c in ("soil_moisture_1", "soil_moisture_2") if c in frame]
    frame["soil_moisture"] = frame[moisture].mean(axis=1) if moisture else np.nan
    soil = [c for c in ("soil_temp_1", "soil_temp_2") if c in frame]
    frame["soil_temp"] = frame[soil].mean(axis=1) if soil else np.nan
    hour = frame["timestamp"].dt.hour
    frame["vpd_daytime"] = frame["vpd"].where((hour >= 8) & (hour < 18))
    grouped = frame.groupby("date")
    table = pd.DataFrame({
        "t_mean": grouped["air_temp"].mean(),
        "t_min": grouped["air_temp"].min(),
        "t_max": grouped["air_temp"].max(),
        "rh_mean": grouped["humidity"].mean(),
        "vpd_mean": grouped["vpd"].mean(),
        "vpd_day": grouped["vpd_daytime"].mean(),
        "vpd_max": grouped["vpd"].max(),
        "dli": grouped["par"].mean() * 86400 / 1e6 if "par" in frame else np.nan,
        "gdd": grouped["gdd_rate"].mean(),
        "soil_moisture": grouped["soil_moisture"].mean(),
        "soil_temp": grouped["soil_temp"].mean(),
        "co2": grouped["co2"].mean() if "co2" in frame else np.nan,
        "par_max": grouped["par"].max() if "par" in frame else np.nan,
        "readings": grouped.size(),
    })
    full = pd.date_range(table.index.min(), table.index.max(), freq="D")
    table = table.reindex(full)
    table["readings"] = table["readings"].fillna(0).astype(int)
    table = table.interpolate(limit_direction="both")
    table.index.name = "date"
    return table


def with_totals(table: pd.DataFrame, sowing: pd.Timestamp | None) -> pd.DataFrame:
    """The daily table from sowing on, with days after sowing and running GDD and
    light totals. Days between sowing and the first reading take the first
    recorded day's values."""
    if table.empty:
        return table.assign(das=[], cum_gdd=[], cum_dli=[])
    sowing = pd.Timestamp(sowing).normalize() if sowing is not None else table.index.min()
    start = min(sowing, table.index.min())
    full = pd.date_range(start, table.index.max(), freq="D")
    out = table.reindex(full).bfill()
    out = out[out.index >= sowing].copy()
    out["readings"] = out["readings"].fillna(0).astype(int)
    out["das"] = (out.index - sowing).days
    out["cum_gdd"] = out["gdd"].cumsum()
    out["cum_dli"] = out["dli"].cumsum()
    out.index.name = "date"
    return out


def crop_stage(cum_gdd: float) -> str:
    """Development stage from thermal age."""
    if cum_gdd < 80:
        return "Emergence"
    if cum_gdd < 250:
        return "Vegetative"
    if cum_gdd < GDD_FLOWERING:
        return "Branching"
    if cum_gdd < GDD_FLOWERING_END:
        return "Flowering"
    if cum_gdd < GDD_MATURITY:
        return "Seed filling"
    return "Ripening"
