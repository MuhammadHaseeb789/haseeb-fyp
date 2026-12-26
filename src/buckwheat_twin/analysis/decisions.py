"""Decisions for the greenhouse, each with the reasons behind it.

Every decision is worked out from the newest values (live readings when the
greenhouse is connected, otherwise the latest recorded ones), the last days
of plant-science numbers (VPD, DLI, GDD), the climate forecast for the next
hours, the growth model and the flower count. Each one states what to do,
why (the numbers and the threshold they crossed), how sure the advice is,
and what is expected if it is followed.

The thresholds are buckwheat's published comfort ranges:
  air temperature   18-28 °C by day; above 30 °C pollen and seed set suffer
  VPD               0.4-1.2 kPa
  DLI               12 mol/m²/day or more
  CO2               400 ppm or more by day (below means the air is used up)
  soil pH           6.0-7.5
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import science

LEVEL_ORDER = {"critical": 0, "warning": 1, "info": 2, "good": 3}


@dataclass
class Decision:
    title: str                 # what to do, as an instruction
    level: str                 # critical, warning, info or good
    icon: str
    reasons: list[str]         # why: each a sentence with the numbers
    expected: str = ""         # what following it should bring
    confidence: float = 0.8    # 0..1
    area: str = ""             # Climate, Water, Light, Crop, Harvest
    evidence: dict = field(default_factory=dict)
    key: str = ""              # which rule made it: stays the same while the numbers change


# The rule behind each decision, found from the start of its title. The key
# lets the grower mark a decision done or snooze it even though its wording
# (the hours of light, the harvest date) changes from one reading to the next.
KEYS = (("run both exhaust fans", "cool"), ("shade the roof", "shade"),
        ("close the greenhouse", "keep_heat"), ("raise the humidity", "humidify"),
        ("ventilate to dry", "dry_air"), ("keep the current ventilation", "ventilation_ok"),
        ("water the bed", "water"), ("skip watering", "skip_water"),
        ("run the grow light", "grow_light"), ("open the door for fresh air", "fresh_air"),
        ("correct the soil ph", "soil_ph"), ("feed a light", "feed"), ("flush the bed", "flush"),
        ("help pollination", "pollinate"), ("plan the harvest", "harvest"),
        ("growth on track", "growth_ok"))


def decision_key(title: str) -> str:
    """The rule a decision came from, from its title (see KEYS)."""
    lower = title.lower()
    for start, key in KEYS:
        if lower.startswith(start):
            return key
    words = [w for w in "".join(c if c.isalpha() or c == " " else " " for c in lower).split()][:4]
    return "_".join(words) or "decision"


@dataclass
class Situation:
    """Everything the decisions look at."""
    now: dict                       # sensor name -> latest value
    when: pd.Timestamp | None
    live: bool                      # the values come from the live greenhouse
    days: pd.DataFrame              # daily table with totals (science.with_totals)
    forecast: dict = field(default_factory=dict)   # sensor -> (hours ahead, value, error) list
    moisture_range: tuple = (np.nan, np.nan)       # recorded soil moisture 10th / 90th percentiles
    stage: str = ""
    growth_rate: float | None = None               # model height growth, inches per day
    flowers_recent: float | None = None            # clusters on the bed, latest days
    yield_g: float | None = None
    harvest_day: pd.Timestamp | None = None


def _fmt(value, digits=1) -> str:
    return "–" if value is None or not np.isfinite(value) else f"{value:.{digits}f}"


def decide(s: Situation) -> list[Decision]:
    out: list[Decision] = []
    t = s.now.get("air_temp")
    rh = s.now.get("humidity")
    co2 = s.now.get("co2")
    source = "live reading" if s.live else "latest recorded reading"
    stamp = f" ({s.when:%d %b %H:%M})" if s.when is not None else ""
    recent = s.days.tail(3) if not s.days.empty else s.days
    flowering = s.stage in ("Flowering", "Seed filling")

    # ---- temperature, with the forecast -------------------------------------
    ahead = [v for (_, v, _) in s.forecast.get("air_temp", [])]
    peak_ahead = max(ahead) if ahead else None
    t_max3 = float(recent["t_max"].mean()) if not recent.empty else np.nan
    if (t is not None and t > 30) or (peak_ahead is not None and peak_ahead > 30):
        reasons = []
        if t is not None:
            reasons.append(f"Air is {_fmt(t)} °C now ({source}{stamp}); buckwheat is comfortable at 18–28 °C.")
        if peak_ahead is not None:
            hours = max(h for (h, _, _) in s.forecast["air_temp"])
            reasons.append(f"The forecast model expects up to {_fmt(peak_ahead)} °C within {hours} h.")
        if flowering:
            reasons.append("The crop is in flower: above 30 °C pollen dries out and fewer flowers set seed.")
        out.append(Decision("Run both exhaust fans and open the door for cross-ventilation", "critical"
                            if (t or 0) > 34 or (peak_ahead or 0) > 34 else "warning", "thermo", reasons,
                            "About 3–6 °C cooler air at the canopy and better seed set.", 0.85, "Climate",
                            {"air_temp": t, "forecast_peak": peak_ahead}))
    elif np.isfinite(t_max3) and t_max3 > 32:
        out.append(Decision("Shade the roof at midday", "warning", "sun",
                            [f"The last three days peaked at {_fmt(t_max3)} °C on average.",
                             "Peaks above 30 °C at midday cut seed set during flowering."],
                            "Midday peaks 4–8 °C lower; seed set protected.", 0.75, "Climate",
                            {"t_max_3d": t_max3}))
    elif t is not None and t < 12:
        out.append(Decision("Close the greenhouse and keep the heat in", "warning", "thermo",
                            [f"Air is {_fmt(t)} °C now ({source}{stamp}); below about 12 °C buckwheat "
                             f"hardly develops (base temperature {science.T_BASE:.0f} °C)."],
                            "Faster development (more degree-days per day).", 0.8, "Climate", {"air_temp": t}))

    # ---- air dryness ---------------------------------------------------------
    v = float(science.vpd(t, rh)) if t is not None and rh is not None else None
    if v is not None:
        word, _ = science.vpd_state(v)
        if v > science.VPD_STRESS:
            out.append(Decision("Raise the humidity: mist the paths and water the bed early", "warning", "drop",
                                [f"VPD is {_fmt(v, 2)} kPa ({_fmt(t)} °C, {_fmt(rh, 0)} % RH): {word.lower()}.",
                                 f"Above {science.VPD_STRESS} kPa leaves close their pores and growth slows."],
                                f"VPD back towards {science.VPD_LOW}–{science.VPD_HIGH} kPa.", 0.8, "Climate",
                                {"vpd": v}))
        elif v < science.VPD_LOW:
            out.append(Decision("Ventilate to dry the air", "info", "cloud",
                                [f"VPD is {_fmt(v, 2)} kPa ({_fmt(rh, 0)} % RH): the air is very damp.",
                                 "Long damp spells favour leaf diseases and slow pollen release."],
                                "Drier canopy, lower disease risk.", 0.7, "Climate", {"vpd": v}))
        else:
            out.append(Decision("Keep the current ventilation", "good", "ok",
                                [f"VPD is {_fmt(v, 2)} kPa, inside the comfortable "
                                 f"{science.VPD_LOW}–{science.VPD_HIGH} kPa band."],
                                "Steady transpiration and growth.", 0.8, "Climate", {"vpd": v}))

    # ---- water ---------------------------------------------------------------
    moist = [s.now.get(k) for k in ("soil_moisture_1", "soil_moisture_2") if s.now.get(k) is not None]
    low, high = s.moisture_range
    if moist and np.isfinite(high):
        m = float(np.mean(moist))
        span = max(high - low, 1.0)
        dryness = (m - low) / span          # 0 = as wet as it gets, 1 = as dry as recorded
        if dryness > 0.75:
            out.append(Decision("Water the bed today", "warning" if dryness < 1 else "critical", "drop",
                                [f"Soil moisture probes read {m:,.0f} counts (higher is drier); the bed "
                                 f"is drier than {min(dryness, 1):.0%} of its recorded range.",
                                 "Buckwheat drops flowers when the root zone dries during flowering."
                                 if flowering else "Dry soil slows leaf and branch growth."],
                                "Moisture back to the middle of its range.", 0.75, "Water",
                                {"soil_moisture": m, "dryness": dryness}))
        elif dryness < 0.1:
            out.append(Decision("Skip watering; let the bed drain", "info", "drop",
                                [f"Soil moisture probes read {m:,.0f} counts, among the wettest recorded."],
                                "Air back in the root zone.", 0.7, "Water", {"soil_moisture": m}))

    # ---- light ---------------------------------------------------------------
    if not recent.empty and recent["dli"].notna().any():
        dli = float(recent["dli"].mean())
        if dli < science.DLI_GOOD:
            need = science.DLI_GOOD - dli
            lamp_mol_h = 150 * 3600 / 1e6
            hours = int(np.clip(np.ceil(need / lamp_mol_h), 1, 8))
            out.append(Decision(f"Run the grow light {hours} h longer each evening",
                                "warning" if dli < 8 else "info", "sun",
                                [f"The bed received {_fmt(dli)} mol/m²/day of light over the last three "
                                 f"days; buckwheat grows best above {science.DLI_GOOD:.0f}.",
                                 f"{hours} h of the grow light (about 150 µmol/m²/s at the canopy) adds "
                                 f"{hours * lamp_mol_h:.1f} mol/m²/day."],
                                "More assimilate for filling seeds.", 0.7, "Light", {"dli": dli}))

    # ---- CO2 ------------------------------------------------------------------
    if co2 is not None and s.when is not None and 9 <= s.when.hour < 17 and co2 < 380:
        out.append(Decision("Open the door for fresh air", "info", "cloud",
                            [f"CO₂ is {co2:,.0f} ppm by day; the plants are using it up faster than "
                             "it is replaced (outside air is about 420 ppm)."],
                            "Photosynthesis no longer limited by CO₂.", 0.65, "Climate", {"co2": co2}))

    # ---- soil chemistry ----------------------------------------------------
    ph = s.now.get("ph")
    if ph is not None and np.isfinite(ph) and ph > 0 and not 6.0 <= ph <= 7.5:
        out.append(Decision("Correct the soil pH", "info", "flask",
                            [f"Soil pH reads {ph:.1f}; buckwheat takes up nutrients best at 6.0–7.5."],
                            "Better nutrient uptake.", 0.6, "Soil", {"ph": ph}))

    ec = s.now.get("ec")
    if ec is not None and np.isfinite(ec) and 0 < ec < 100:
        out.append(Decision("Feed a light balanced fertiliser", "info", "flask",
                            [f"Soil EC reads {ec:,.0f} µS/cm: the soil water holds very little dissolved "
                             "fertiliser (a fed bed is usually 200–1,200 µS/cm).",
                             "Buckwheat needs little feeding, but seed filling draws on potassium and phosphorus."],
                            "EC back to a few hundred µS/cm.", 0.55, "Soil", {"ec": ec}))
    elif ec is not None and np.isfinite(ec) and ec > 2500:
        out.append(Decision("Flush the bed with plain water", "warning", "drop",
                            [f"Soil EC reads {ec:,.0f} µS/cm: salty soil water makes it hard for roots to take up water."],
                            "EC below about 1,500 µS/cm.", 0.6, "Soil", {"ec": ec}))

    # ---- the crop ----------------------------------------------------------
    if flowering:
        reasons = [f"The crop is {s.stage.lower()} (thermal age "
                   f"{_fmt(float(s.days['cum_gdd'].iloc[-1]), 0)} °C·day)."]
        if s.flowers_recent:
            reasons.append(f"About {s.flowers_recent:,.0f} flower clusters are open on the bed.")
        reasons.append("In a closed greenhouse few insects visit; buckwheat needs insect or hand "
                       "pollination to set seed.")
        out.append(Decision("Help pollination mid-morning: shake the stems gently or bring in bees",
                            "info", "sprout", reasons, "Seed set closer to field levels (20–30 %).", 0.7, "Crop"))
    if s.harvest_day is not None:
        out.append(Decision(f"Plan the harvest for about {s.harvest_day:%d %B}", "good", "cal",
                            [f"At the current pace the crop reaches its maturity thermal age "
                             f"({science.GDD_MATURITY:,.0f} °C·day) then.",
                             "Harvest when about three-quarters of the seeds have turned brown."]
                            + ([f"Expected yield about {s.yield_g:,.0f} g of seed from the bed."]
                               if s.yield_g else []),
                            "", 0.65, "Harvest"))
    if s.growth_rate is not None and s.growth_rate > 0:
        out.append(Decision("Growth on track", "good", "leaf",
                            [f"The growth model expects about {s.growth_rate:.2f} in of height per day "
                             "under the coming days' weather."], "", 0.7, "Crop"))

    for decision in out:
        decision.key = decision.key or decision_key(decision.title)
    out.sort(key=lambda d: (LEVEL_ORDER.get(d.level, 9), -d.confidence))
    return out
