"""A scenario: normal conditions, then different conditions from a chosen day.

This is the question the scenario page lets a person ask: "what do the
rules say happens if, from day N, the bed is kept at these values?"
An optional recovery day returns conditions to normal.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from . import rules
from .recorded import RecordedConditions

# label, unit, whether the greenhouse rig measures it, smallest and largest value offered
VARIABLE_INFO = {
    "AIR_TEMPERATURE": ("Air temperature", "°C", True, 0.0, 60.0),
    "SOIL_TEMPERATURE": ("Soil temperature", "°C", True, 0.0, 50.0),
    "AIR_HUMIDITY": ("Relative humidity", "% RH", True, 0.0, 100.0),
    "SOIL_MOISTURE": ("Soil moisture", "%", False, 0.0, 100.0),
    "LIGHT_INTENSITY": ("Light (PAR)", "µmol/m²/s", True, 0.0, 2500.0),
    "SOIL_PH": ("Soil pH", "", False, 3.0, 10.0),
    "SOIL_EC": ("Soil EC", "dS/m", False, 0.0, 5.0),
}
VARIABLE_PHRASE = {        # the name as it reads inside a sentence
    "AIR_TEMPERATURE": "air temperature", "SOIL_TEMPERATURE": "soil temperature",
    "AIR_HUMIDITY": "relative humidity", "SOIL_MOISTURE": "soil moisture",
    "LIGHT_INTENSITY": "light", "SOIL_PH": "soil pH", "SOIL_EC": "soil EC",
}
MEASURED_NOTE = {
    "SOIL_MOISTURE": "The rig records uncalibrated counts, not a percentage.",
    "SOIL_PH": "The rig has no sensor for this.",
    "SOIL_EC": "The rig has no sensor for this.",
}

STRESS_TEXT = {
    "NONE": "None", "DROUGHT": "Drought", "WATERLOGGING": "Waterlogging",
    "HEAT_STRESS": "Heat", "COLD_STRESS": "Cold", "LIGHT_LOW": "Too little light",
    "LIGHT_HIGH": "Too much light", "PH_STRESS": "Soil pH", "EC_STRESS": "Soil EC",
    "HUMIDITY_STRESS": "Humidity",
}


def stress_text(name: str | None) -> str:
    return STRESS_TEXT.get(name or "NONE", str(name))


PRESETS: dict[str, dict[str, float]] = {
    "Optimal": {},
    "Drought": {"SOIL_MOISTURE": 15.0},
    "Waterlogging": {"SOIL_MOISTURE": 96.0},
    "Heat stress": {"AIR_TEMPERATURE": 40.0},
    "Cold stress": {"AIR_TEMPERATURE": 10.0, "SOIL_TEMPERATURE": 10.0},
    "Low light": {"LIGHT_INTENSITY": 150.0},
    "pH stress": {"SOIL_PH": 4.7},
    "EC stress": {"SOIL_EC": 2.8},
    "Combined stress": {"SOIL_MOISTURE": 20.0, "AIR_TEMPERATURE": 37.0, "SOIL_PH": 5.0},
}
DEFAULT_ONSET_DAY = 19


@dataclass
class Scenario:
    normal: rules.Environment = field(default_factory=lambda: dict(rules.DEFAULT_PARAMETERS.baseline))
    changed: rules.Environment = field(default_factory=lambda: dict(rules.DEFAULT_PARAMETERS.baseline))
    onset_day: int = DEFAULT_ONSET_DAY
    recovery_day: int | None = None       # None: the changed conditions last to the end
    recorded: "RecordedConditions | None" = None   # follow the greenhouse day by day

    @classmethod
    def from_preset(cls, name: str, onset_day: int = DEFAULT_ONSET_DAY) -> "Scenario":
        scenario = cls(onset_day=onset_day)
        scenario.changed.update(PRESETS[name])
        return scenario

    @classmethod
    def following(cls, recorded: RecordedConditions) -> "Scenario":
        """The bed following the recorded greenhouse, with no what-if change."""
        average = recorded.average()
        return cls(normal=dict(average), changed=dict(average), recorded=recorded)

    def differences(self) -> dict[str, float]:
        return {key: value for key, value in self.changed.items()
                if abs(value - self.normal[key]) > 1e-9}

    def events(self) -> list[dict]:
        """The scenario as dated sets of conditions, each listing all seven values."""
        if self.recorded is not None:
            return self._recorded_events()
        events = [{"day": 0, **self.normal}]
        if self.differences():
            events.append({"day": self.onset_day, **self.changed})
            if self.recovery_day is not None and self.recovery_day > self.onset_day:
                events.append({"day": self.recovery_day, **self.normal})
        return [{key: (int(value) if key == "day" else round(float(value), 4))
                 for key, value in event.items()} for event in events]

    def _recorded_events(self) -> list[dict]:
        """One entry per day of the recording, with any what-if change laid on top.
        Consecutive identical days are merged."""
        changes = self.differences()
        end = self.recovery_day if self.recovery_day is not None and self.recovery_day > self.onset_day \
            else float("inf")
        events = []
        for day, conditions in enumerate(self.recorded.daily):
            values = dict(conditions)
            if changes and self.onset_day <= day < end:
                values.update(changes)
            values = {key: round(float(value), 4) for key, value in values.items()}
            if not events or any(events[-1][k] != v for k, v in values.items()):
                events.append({"day": day, **values})
        return events

    def timeline(self) -> rules.Timeline:
        return rules.build_timeline(self.events(), self.normal)

    def describe(self) -> str:
        """One or two sentences saying what the scenario is."""
        if self.recorded is not None:
            text = self.recorded.describe()
            changes = self.differences()
            if changes:
                listed = ", ".join(f"{VARIABLE_PHRASE[k]} {v:g}{VARIABLE_INFO[k][1] if VARIABLE_INFO[k][1] == '%' else ' ' + VARIABLE_INFO[k][1]}".rstrip()
                                   for k, v in changes.items())
                text += f" Intervention from day {self.onset_day}: {listed}"
                if self.recovery_day is not None and self.recovery_day > self.onset_day:
                    text += f", back to the recording from day {self.recovery_day}"
                text += "."
            return text
        def listed(values: dict[str, float]) -> str:
            parts = []
            for key, value in values.items():
                unit = VARIABLE_INFO[key][1]
                amount = f"{value:g}{unit}" if unit == "%" else f"{value:g} {unit}".strip()
                parts.append(f"{VARIABLE_PHRASE[key]} {amount}")
            return ", ".join(parts)

        baseline = rules.DEFAULT_PARAMETERS.baseline
        unusual = {k: v for k, v in self.normal.items() if abs(v - baseline[k]) > 1e-9}
        text = ("Normal conditions are the generator's optimum" if not unusual
                else f"Normal conditions: {listed(unusual)}, otherwise the generator's optimum")
        changes = self.differences()
        if not changes:
            return text + ", for the whole life of the bed."
        text += f". From day {self.onset_day}: {listed(changes)}"
        if self.recovery_day is not None and self.recovery_day > self.onset_day:
            text += f". Back to normal from day {self.recovery_day}"
        return text + "."

    def run(self, parameters: rules.Parameters = rules.DEFAULT_PARAMETERS) -> list[rules.BedDay]:
        return rules.simulate_bed(self.timeline(), p=parameters)


def recorded_averages(clean_readings: pd.DataFrame) -> dict[str, float]:
    """Average recorded conditions, for the variables the rig measures in the
    units the rules use. Light is averaged over daylight readings only."""
    daylight = clean_readings.loc[clean_readings["par"] > 0, "par"]
    soil = clean_readings[["soil_temp_1", "soil_temp_2"]].mean(axis=1)
    values = {
        "AIR_TEMPERATURE": clean_readings["air_temp"].mean(),
        "SOIL_TEMPERATURE": soil.mean(),
        "AIR_HUMIDITY": clean_readings["humidity"].mean(),
        "LIGHT_INTENSITY": daylight.mean() if len(daylight) else float("nan"),
    }
    return {key: round(float(value), 1) for key, value in values.items() if pd.notna(value)}
