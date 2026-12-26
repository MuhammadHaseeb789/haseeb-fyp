"""Tests for following the recorded greenhouse day by day, on SYNTHETIC
readings only: made-up days whose averages are known in advance."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from buckwheat_twin.simulation import rules
from buckwheat_twin.simulation.recorded import recorded_conditions
from buckwheat_twin.simulation.scenario import Scenario

SOWN = pd.Timestamp("2030-01-01")


def synthetic_day(date: str, readings: int, air: float, soil: tuple[float, float],
                  humidity: float, daylight_par: float) -> pd.DataFrame:
    """Five-minute readings for one day: half of them in daylight at daylight_par."""
    times = pd.date_range(date, periods=readings, freq="5min")
    return pd.DataFrame({
        "timestamp": times, "air_temp": air, "soil_temp_1": soil[0], "soil_temp_2": soil[1],
        "humidity": humidity, "par": np.where(np.arange(readings) % 2 == 0, daylight_par, 0.0)})


@pytest.fixture
def clean() -> pd.DataFrame:
    return pd.concat([
        synthetic_day("2030-01-05", 288, 30.0, (24.0, 26.0), 60.0, 500.0),    # day 4
        synthetic_day("2030-01-06", 50, 45.0, (40.0, 40.0), 20.0, 900.0),     # day 5: too few readings
        synthetic_day("2030-01-07", 288, 34.0, (28.0, 28.0), 70.0, 300.0),    # day 6
    ], ignore_index=True)


def test_each_day_is_labelled_with_where_its_values_came_from(clean):
    recorded = recorded_conditions(clean, SOWN)

    assert (recorded.first_recorded_day, recorded.last_recorded_day) == (4, 6)
    assert recorded.source[:4] == ("assumed",) * 4
    assert recorded.source[4:7] == ("recorded", "filled", "recorded")
    assert set(recorded.source[7:]) == {"predicted"}
    assert len(recorded.daily) == int(rules.DEFAULT_PARAMETERS.days_to_maturity) + 1


def test_recorded_days_use_their_own_averages(clean):
    day4 = recorded_conditions(clean, SOWN).daily[4]

    assert day4["AIR_TEMPERATURE"] == 30.0
    assert day4["SOIL_TEMPERATURE"] == 25.0          # mean of the two probes
    assert day4["AIR_HUMIDITY"] == 60.0
    assert day4["LIGHT_INTENSITY"] == 500.0          # daylight readings only
    assert day4["SOIL_PH"] == rules.DEFAULT_PARAMETERS.baseline["SOIL_PH"]   # no sensor: default


def test_short_days_repeat_the_day_before_and_later_days_use_a_typical_day(clean):
    recorded = recorded_conditions(clean, SOWN)

    assert recorded.daily[5] == recorded.daily[4]               # the 45 °C day is not used
    assert recorded.daily[0] == recorded.daily[3]
    assert recorded.daily[0]["AIR_TEMPERATURE"] == 32.0         # average of the recorded days
    assert recorded.daily[20]["AIR_TEMPERATURE"] == 32.0
    assert recorded.daily[20]["LIGHT_INTENSITY"] == 400.0
    assert recorded.explain_day(20).startswith("Predicted: after the recording ended")
    assert recorded.explain_day(4).startswith("Observed: recorded that day (air 30.0 °C")
    assert "(day 5 had too few readings and repeats the day before)" in recorded.describe()


def test_no_full_day_after_sowing_is_an_error(clean):
    with pytest.raises(ValueError, match="12 hours"):
        recorded_conditions(clean[clean["timestamp"] < "2030-01-05 06:00"], SOWN)


def test_the_scenario_follows_the_recording_and_lays_a_change_on_top(clean):
    recorded = recorded_conditions(clean, SOWN)
    plain = Scenario.following(recorded)
    events = plain.events()

    assert plain.differences() == {}
    assert [e["day"] for e in events] == [0, 4, 6, 7]              # identical days are merged
    timeline = plain.timeline()
    assert rules.environment_on(6, timeline)["AIR_TEMPERATURE"] == 34.0
    assert rules.environment_on(30, timeline)["AIR_TEMPERATURE"] == 32.0

    what_if = Scenario.following(recorded)
    what_if.changed["SOIL_MOISTURE"] = 15.0
    what_if.onset_day, what_if.recovery_day = 6, 10
    timeline = what_if.timeline()
    assert rules.environment_on(5, timeline)["SOIL_MOISTURE"] == 70.0
    assert rules.environment_on(6, timeline)["SOIL_MOISTURE"] == 15.0
    assert rules.environment_on(6, timeline)["AIR_TEMPERATURE"] == 34.0    # the recording still applies
    assert rules.environment_on(10, timeline)["SOIL_MOISTURE"] == 70.0
    assert "Intervention from day 6: soil moisture 15%, back to the recording from day 10." in what_if.describe()
    assert what_if.run()[30].health_mean < plain.run()[30].health_mean
