"""Plant growth learned from the measured plants and the greenhouse weather.

The daily growth sheet (dataset/buckwheat_daily_growth.csv) gives, for each
day, the average plant height, leaf count and branch count of the bed. The
greenhouse readings give each day's conditions: heat (growing degree days),
light (DLI), air dryness (VPD), soil moisture and the day's top temperature.

The model learns how much each measure grows in one day from the plants'
state that morning and that day's conditions:

    growth today = f(height, leaves, branches, thermal age, GDD, DLI, VPD,
                     soil moisture, top temperature)

one gradient-boosted tree ensemble per measure. As the seeds ripen
(thermal age past about 1,000 °C·day) the day's growth fades to nothing. Growth is held to respond
the right way to the weather (monotonic constraints): more heat and more
light never mean less growth, drier air and drier soil never mean more.

Run day after day, the model follows the crop through any sequence of
weather: the recorded days, the forecast days ahead, or a what-if starting
from today. Its accuracy is measured on the last days of the sheet, which it
is not trained on, by running it forward from the day before them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from ..analysis import science

SHEET_NAME = "buckwheat_daily_growth.csv"
MEASURES = {             # name: (sheet column, spread column, label, unit, decimals)
    "height": ("Average_Plant_Height_Inches", "Height_Jitter_Inches", "Plant height", "in", 1),
    "leaves": ("Average_Leaf_Count", "Leaf_Count_Jitter", "Leaves per plant", "", 1),
    "branches": ("Average_Branch_Count", "Branch_Count_Jitter", "Branches per plant", "", 1),
}
STATE = list(MEASURES) + ["cum_gdd"]
WEATHER = ["gdd", "dli", "vpd_day", "soil_moisture", "t_max"]
FEATURES = STATE + WEATHER
# +1: more of it never lowers growth; -1: more of it never raises growth; 0: free
MONOTONIC = {"gdd": 1, "dli": 1, "vpd_day": -1, "soil_moisture": -1}
HOLD_OUT_DAYS = 10
CM_PER_INCH = 2.54


def load_sheet(path: Path) -> pd.DataFrame:
    """The growth sheet indexed by date: height, leaves, branches and their spread."""
    frame = pd.read_csv(path)
    frame["Date"] = pd.to_datetime(frame["Date"])
    out = pd.DataFrame(index=pd.DatetimeIndex(frame["Date"].dt.normalize(), name="date"))
    for name, (column, spread, *_rest) in MEASURES.items():
        out[name] = frame[column].to_numpy(dtype="float64")
        out[f"{name}_spread"] = frame[spread].to_numpy(dtype="float64")
    return out.sort_index()


def find_sheet(settings) -> Path | None:
    for path in (settings.sensor_root.parent / SHEET_NAME, settings.project_root / "dataset" / SHEET_NAME):
        if path.is_file():
            return path
    return None


def _regressor(features: list[str]):
    from sklearn.ensemble import HistGradientBoostingRegressor
    return HistGradientBoostingRegressor(
        max_iter=400, learning_rate=0.05, max_depth=3, min_samples_leaf=4, l2_regularization=0.5,
        monotonic_cst=[MONOTONIC.get(name, 0) for name in features], random_state=0)


@dataclass
class GrowthModel:
    models: dict = field(default_factory=dict)
    error: dict = field(default_factory=dict)      # measure -> mean absolute error on held-out days
    trained_days: int = 0
    held_out: tuple = ()                           # (first, last) held-out dates

    # ---- training ----------------------------------------------------------------

    @staticmethod
    def examples(sheet: pd.DataFrame, conditions: pd.DataFrame) -> pd.DataFrame:
        """One row per day: the morning state, the day's weather and the day's growth."""
        days = sheet.index.intersection(conditions.index)
        rows = []
        for today in days:
            yesterday = today - pd.Timedelta(days=1)
            if yesterday not in sheet.index or yesterday not in conditions.index:
                continue
            row = {name: sheet.at[yesterday, name] for name in MEASURES}
            row["cum_gdd"] = conditions.at[yesterday, "cum_gdd"]
            for name in WEATHER:
                row[name] = conditions.at[today, name]
            for name in MEASURES:
                row[f"d_{name}"] = sheet.at[today, name] - sheet.at[yesterday, name]
            row["date"] = today
            rows.append(row)
        return pd.DataFrame(rows).set_index("date") if rows else pd.DataFrame()

    def fit(self, sheet: pd.DataFrame, conditions: pd.DataFrame) -> "GrowthModel":
        data = self.examples(sheet, conditions).dropna()
        if len(data) < 12:
            raise ValueError("Too few days with both plant measurements and greenhouse readings.")
        # accuracy: train without the last days, run forward through them
        cut = data.index[-HOLD_OUT_DAYS] if len(data) > HOLD_OUT_DAYS + 12 else None
        if cut is not None:
            trial = GrowthModel()._fit_rows(data[data.index < cut])
            start = cut - pd.Timedelta(days=1)
            path = trial.run(_state_on(sheet, conditions, start), conditions[conditions.index >= cut])
            truth = sheet.loc[path.index.intersection(sheet.index)]
            self.error = {name: float(np.mean(np.abs(path.loc[truth.index, name] - truth[name])))
                          for name in MEASURES}
            self.held_out = (cut, data.index[-1])
        self._fit_rows(data)
        self.trained_days = len(data)
        return self

    def _fit_rows(self, data: pd.DataFrame) -> "GrowthModel":
        for name in MEASURES:
            model = _regressor(FEATURES)
            model.fit(data[FEATURES].to_numpy(), data[f"d_{name}"].to_numpy())
            self.models[name] = model
        return self

    # ---- running -------------------------------------------------------------------

    def step(self, state: dict, weather: dict) -> dict:
        """The plants' state after one day of the given weather."""
        x = np.array([[state[n] for n in STATE] + [weather[n] for n in WEATHER]], dtype="float64")
        new = dict(state)
        fade = ripening_fade(state["cum_gdd"])
        for name in MEASURES:
            new[name] = state[name] + fade * max(0.0, float(self.models[name].predict(x)[0]))
        new["cum_gdd"] = state["cum_gdd"] + float(weather["gdd"])
        return new

    def run(self, start: dict, weather: pd.DataFrame) -> pd.DataFrame:
        """Day-by-day states through `weather` (one row per day, WEATHER columns)."""
        state, rows = dict(start), []
        for day, row in weather.iterrows():
            state = self.step(state, {n: float(row[n]) for n in WEATHER})
            rows.append({"date": day, **state})
        return pd.DataFrame(rows).set_index("date") if rows else pd.DataFrame(columns=STATE)


def ripening_fade(cum_gdd: float) -> float:
    """Buckwheat stops growing as its seeds ripen: past GDD_RIPENING the day's
    growth fades linearly to nothing at GDD_MATURITY."""
    span = science.GDD_MATURITY - science.GDD_RIPENING
    return float(np.clip(1 - (cum_gdd - science.GDD_RIPENING) / span, 0.0, 1.0))


def _state_on(sheet: pd.DataFrame, conditions: pd.DataFrame, day: pd.Timestamp) -> dict:
    state = {name: float(sheet.at[day, name]) for name in MEASURES}
    state["cum_gdd"] = float(conditions.at[day, "cum_gdd"]) if day in conditions.index else 0.0
    return state


# ---- the weather ahead -------------------------------------------------------------

@dataclass(frozen=True)
class WhatIf:
    """Changes to the greenhouse from today on."""
    temperature: float = 0.0       # °C added to the air temperature
    humidity: float = 0.0          # % RH added
    light: float = 0.0             # share added to daylight, e.g. 0.2 = +20 %
    lamp_hours: float = 0.0        # grow-light hours per day added (negative: fewer than now)
    lamp_par: float = 150.0        # µmol/m²/s the grow light gives at the canopy
    watering: float = 0.0          # soil moisture change in raw counts (negative = wetter)

    @property
    def neutral(self) -> bool:
        return not any((self.temperature, self.humidity, self.light, self.lamp_hours, self.watering))


def outlook_weather(conditions: pd.DataFrame, start: pd.Timestamp, days: int,
                    recent_days: int = 7) -> pd.DataFrame:
    """Expected daily weather for `days` days from `start`: the average of the
    latest `recent_days`, carrying on their trend (half of it, as trends fade)."""
    recent = conditions[science.DAILY_COLUMNS].dropna(how="all").tail(recent_days)
    index = pd.date_range(pd.Timestamp(start).normalize(), periods=days, freq="D")
    out = pd.DataFrame(index=index)
    for column in science.DAILY_COLUMNS:
        values = recent[column].astype("float64")
        mean = float(values.mean()) if values.notna().any() else np.nan
        slope = 0.0
        if values.notna().sum() >= 4:
            slope = float(np.polyfit(np.arange(len(values)), values.ffill().bfill(), 1)[0]) * 0.5
        out[column] = [mean + slope * (k + 1) for k in range(days)]
    out["gdd"] = out["gdd"].clip(lower=0, upper=science.T_UPPER - science.T_BASE)
    out["dli"] = out["dli"].clip(lower=0)
    out["vpd_day"] = out["vpd_day"].clip(lower=0.05)
    out["readings"] = 0
    out.index.name = "date"
    return out


def apply_what_if(weather: pd.DataFrame, change: WhatIf) -> pd.DataFrame:
    """The weather with a what-if applied."""
    if change.neutral:
        return weather.copy()
    out = weather.copy()
    t = out["t_mean"].astype("float64")
    t_new = t + change.temperature
    rh = out["rh_mean"].astype("float64")
    rh_new = (rh + change.humidity).clip(5, 99)
    out["t_mean"], out["t_min"], out["t_max"] = t_new, out["t_min"] + change.temperature, \
        out["t_max"] + change.temperature
    out["rh_mean"] = rh_new
    ratio = (science.svp(t_new) * (1 - rh_new / 100)) / np.maximum(science.svp(t) * (1 - rh / 100), 1e-6)
    out["vpd_day"] = out["vpd_day"] * ratio
    out["vpd_mean"] = out["vpd_mean"] * ratio
    out["gdd"] = (out["gdd"] + change.temperature).clip(lower=0, upper=science.T_UPPER - science.T_BASE)
    out["dli"] = (out["dli"] * (1 + change.light) + change.lamp_hours * change.lamp_par * 3600 / 1e6).clip(lower=0)
    out["soil_moisture"] = (out["soil_moisture"] + change.watering).clip(lower=0)
    return out


# ---- everything the pages need, in one object ----------------------------------

@dataclass
class GrowthOutlook:
    sheet: pd.DataFrame            # measured plants
    conditions: pd.DataFrame       # daily weather with totals, from sowing
    model: GrowthModel
    sowing: pd.Timestamp
    today: pd.Timestamp
    future: pd.DataFrame           # daily states from the day after the last measurement
    future_weather: pd.DataFrame

    @property
    def last_measured(self) -> pd.Timestamp:
        return self.sheet.index.max()

    def state_on(self, day: pd.Timestamp) -> dict | None:
        """Height, leaves, branches (and cum_gdd) on a day: measured if the sheet has
        it, otherwise from the model."""
        day = pd.Timestamp(day).normalize()
        if day in self.sheet.index:
            state = {name: float(self.sheet.at[day, name]) for name in MEASURES}
            state["cum_gdd"] = float(self.conditions.at[day, "cum_gdd"]) \
                if day in self.conditions.index else np.nan
            return state
        if day in self.future.index:
            return {name: float(self.future.at[day, name]) for name in STATE}
        if day < self.sheet.index.min():
            return {name: 0.0 for name in STATE}
        return None

    def series(self, measure: str) -> pd.Series:
        """The measure from sowing to the end of the outlook, one value per day."""
        past = self.sheet[measure]
        future = self.future[measure] if not self.future.empty else pd.Series(dtype="float64")
        return pd.concat([past, future[future.index > past.index.max()]])

    def what_if(self, change: WhatIf, days: int | None = None) -> pd.DataFrame:
        """Daily states from today on with the change applied."""
        start_day = min(self.today, self.last_measured)
        weather = apply_what_if(self.future_weather, change)
        if days is not None:
            weather = weather.head(days)
        start = self.state_on(start_day)
        if start is None or not np.isfinite(start.get("cum_gdd", np.nan)):
            start = {name: float(self.sheet[name].iloc[-1]) for name in MEASURES}
            start["cum_gdd"] = float(self.conditions["cum_gdd"].iloc[-1])
        return self.model.run(start, weather[weather.index > start_day])


def build_outlook(sheet: pd.DataFrame, daily: pd.DataFrame, sowing: pd.Timestamp | None,
                  today: pd.Timestamp | None = None, horizon_days: int = 30) -> GrowthOutlook:
    """Train the model and look ahead `horizon_days` past today."""
    sowing = pd.Timestamp(sowing).normalize() if sowing is not None else sheet.index.min()
    conditions = science.with_totals(daily, sowing)
    model = GrowthModel().fit(sheet, conditions)
    today = pd.Timestamp(today or pd.Timestamp.now()).normalize()
    last = sheet.index.max()
    end = max(today, last) + pd.Timedelta(days=horizon_days)
    known = conditions[conditions.index > last]
    ahead_start = (known.index.max() + pd.Timedelta(days=1)) if not known.empty else last + pd.Timedelta(days=1)
    expected = outlook_weather(conditions, ahead_start, max(0, (end - ahead_start).days + 1))
    weather = pd.concat([known[science.DAILY_COLUMNS], expected[science.DAILY_COLUMNS]])
    weather = weather[weather.index > last]
    start = _state_on(sheet, conditions, last) if last in conditions.index else \
        {**{n: float(sheet[n].iloc[-1]) for n in MEASURES}, "cum_gdd": float(conditions["cum_gdd"].iloc[-1])}
    future = model.run(start, weather)
    # running totals for the days ahead too
    full = pd.concat([conditions[science.DAILY_COLUMNS], expected[science.DAILY_COLUMNS]])
    full = full[~full.index.duplicated(keep="first")]
    conditions = science.with_totals(full, sowing)
    return GrowthOutlook(sheet=sheet, conditions=conditions, model=model, sowing=sowing, today=today,
                         future=future, future_weather=weather)
