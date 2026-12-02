"""Day-by-day conditions taken from the greenhouse recording, for the rules.

This is how the twin follows the real bed: instead of one fixed set of
conditions, each simulated day gets the conditions recorded on that day.
Every day is labelled with where its values came from:

  recorded   the day's own readings (at least 12 hours of them)
  filled     a day inside the recording with too few readings; the previous
             recorded day's values are repeated
  assumed    before the recording began; the average of the first three
             recorded days is used
  predicted  after the recording ended; a typical recorded day is used,
             which is the forecast that tested best beyond three hours

Soil moisture, pH and EC are not recorded in a usable form and keep the
generator's defaults.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from . import rules

MIN_READINGS_PER_DAY = 144          # 12 hours of five-minute readings
SOURCES = ("assumed", "recorded", "filled", "predicted")
# how each kind of day is labelled on screen, and why its values were chosen
SOURCE_LABEL = {"recorded": "Observed", "filled": "Observed", "assumed": "Assumed",
                "predicted": "Predicted"}
SOURCE_REASON = {
    "recorded": "recorded that day",
    "filled": "too few readings that day, so the day before is repeated",
    "assumed": "before the recording began, so the first recorded days' average is used",
    "predicted": "after the recording ended, so a typical recorded day is used",
}


@dataclass(frozen=True)
class RecordedConditions:
    daily: tuple[rules.Environment, ...]     # index = day after sowing, 0..maturity
    source: tuple[str, ...]
    first_recorded_day: int
    last_recorded_day: int

    def days_with(self, source: str) -> list[int]:
        return [day for day, label in enumerate(self.source) if label == source]

    def average(self) -> rules.Environment:
        """Mean of the recorded days, used as the 'normal' values on screen."""
        days = self.days_with("recorded")
        return {key: round(sum(self.daily[d][key] for d in days) / len(days), 1)
                for key in self.daily[0]}

    def explain_day(self, day: int) -> str:
        """Where one day's conditions came from, and the values used."""
        day = max(0, min(int(day), len(self.daily) - 1))
        source, values = self.source[day], self.daily[day]
        return (f"{SOURCE_LABEL[source]}: {SOURCE_REASON[source]} "
                f"(air {values['AIR_TEMPERATURE']:.1f} °C, humidity {values['AIR_HUMIDITY']:.0f}% RH, "
                f"soil {values['SOIL_TEMPERATURE']:.1f} °C, daylight PAR "
                f"{values['LIGHT_INTENSITY']:.0f} µmol/m²/s)")

    def describe(self) -> str:
        filled = self.days_with("filled")
        text = (f"Recorded greenhouse conditions for days {self.first_recorded_day} to "
                f"{self.last_recorded_day} after sowing")
        if filled:
            text += f" ({filled_sentence(filled)[0].lower()}{filled_sentence(filled)[1:-1]})"
        return (text + f", the first recorded days' average before day {self.first_recorded_day}, "
                f"and a typical recorded day after day {self.last_recorded_day}.")


def filled_sentence(days: list[int]) -> str:
    """'Day 17 had too few readings and repeats the day before.'"""
    if len(days) == 1:
        return f"Day {days[0]} had too few readings and repeats the day before."
    listed = ", ".join(map(str, days[:-1])) + f" and {days[-1]}"
    return f"Days {listed} had too few readings and repeat the day before."


def daily_means(clean: pd.DataFrame) -> pd.DataFrame:
    frame = clean.copy()
    frame["date"] = frame["timestamp"].dt.normalize()
    frame["soil"] = frame[["soil_temp_1", "soil_temp_2"]].mean(axis=1)
    frame["daylight_par"] = frame["par"].where(frame["par"] > 0)
    grouped = frame.groupby("date")
    return pd.DataFrame({
        "readings": grouped.size(),
        "AIR_TEMPERATURE": grouped["air_temp"].mean(),
        "SOIL_TEMPERATURE": grouped["soil"].mean(),
        "AIR_HUMIDITY": grouped["humidity"].mean(),
        "LIGHT_INTENSITY": grouped["daylight_par"].mean(),
    })


def recorded_conditions(clean: pd.DataFrame, sowing_date: pd.Timestamp,
                        p: rules.Parameters = rules.DEFAULT_PARAMETERS) -> RecordedConditions:
    days = int(p.days_to_maturity)
    means = daily_means(clean)
    means["day"] = (means.index - pd.Timestamp(sowing_date).normalize()).days
    good = means[(means["readings"] >= MIN_READINGS_PER_DAY) & (means["day"] >= 0)
                 & (means["day"] <= days)].dropna()
    if good.empty:
        raise ValueError("No day after the sowing date has 12 hours of readings.")
    keys = ["AIR_TEMPERATURE", "SOIL_TEMPERATURE", "AIR_HUMIDITY", "LIGHT_INTENSITY"]
    by_day = {int(row.day): {k: round(float(getattr(row, k)), 2) for k in keys}
              for row in good.itertuples()}
    first, last = min(by_day), max(by_day)
    opening = {k: round(sum(by_day[d][k] for d in sorted(by_day)[:3]) / min(3, len(by_day)), 2)
               for k in keys}
    typical = {k: round(sum(v[k] for v in by_day.values()) / len(by_day), 2) for k in keys}

    daily, source, previous = [], [], opening
    for day in range(days + 1):
        if day < first:
            values, label = opening, "assumed"
        elif day in by_day:
            values, label = by_day[day], "recorded"
        elif day <= last:
            values, label = previous, "filled"
        else:
            values, label = typical, "predicted"
        environment = dict(p.baseline)
        environment.update(values)
        daily.append(environment)
        source.append(label)
        previous = values
    return RecordedConditions(tuple(daily), tuple(source), first, last)
