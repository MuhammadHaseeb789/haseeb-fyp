"""Tests for the rule-based scenario engine.

The most important one checks the Python rules against the plant libraries
exported from Blender: both must give the same numbers, because the 3D
states and the scenario charts have to describe the same simulated bed.
"""

from __future__ import annotations

import json

import pandas as pd
import pytest

from buckwheat_twin.config import load_settings
from buckwheat_twin.simulation import rules
from buckwheat_twin.simulation.blender_build import (animation_days, blender_arguments, prepare_job,
                                                    remove_old_custom_libraries)
from buckwheat_twin.simulation.frames import exact_library, frames_for_days, library_events
from buckwheat_twin.simulation.matching import closest_state
from buckwheat_twin.simulation.scenario import PRESETS, Scenario, recorded_averages
from buckwheat_twin.viewer.library import find_libraries, load_library

from conftest import write_plant_library


def test_optimal_conditions_reach_maturity_in_full_health():
    bed = Scenario.from_preset("Optimal").run()

    assert len(bed) == 51
    assert bed[-1].growth_factor == pytest.approx(1.0) and bed[-1].stage == "Full Flowering / Mature"
    assert all(day.health_mean == 1.0 and day.dominant_stress == "NONE" for day in bed)
    assert [bed[d].stage for d in (0, 10, 20, 30, 40)] == [
        "Germination", "Seedling", "Vegetative Growth", "Branching Growth", "Flowering"]


def test_drought_slows_growth_and_lowers_health_only_after_it_starts():
    reference = Scenario.from_preset("Optimal").run()
    drought = Scenario.from_preset("Drought", onset_day=19).run()

    assert drought[18].growth_factor == reference[18].growth_factor
    assert drought[18].health_mean == 1.0
    assert drought[40].dominant_stress == "DROUGHT"
    assert drought[40].health_mean == pytest.approx(0.40, abs=0.01)
    assert drought[50].growth_factor == pytest.approx(0.958, abs=0.002)
    assert drought[50].growth_factor < reference[50].growth_factor


def test_growth_never_goes_backwards_in_any_preset():
    for name in PRESETS:
        factors = [day.growth_factor for day in Scenario.from_preset(name).run()]
        assert all(later >= earlier for earlier, later in zip(factors, factors[1:])), name


def test_recovery_restores_some_health_but_not_the_permanent_damage():
    lasting = Scenario.from_preset("Combined stress", onset_day=10)
    relieved = Scenario.from_preset("Combined stress", onset_day=10)
    relieved.recovery_day = 38
    stressed, recovered = lasting.run(), relieved.run()

    assert recovered[50].health_mean > recovered[38].health_mean
    assert recovered[50].health_mean > stressed[50].health_mean
    assert recovered[50].damage_mean > 0 and recovered[50].health_mean < 1.0
    assert [day for day, _ in relieved.timeline()] == [0, 10, 38]


def test_scenario_without_differences_is_a_single_period():
    assert len(Scenario().timeline()) == 1 and Scenario().differences() == {}


def test_plants_differ_slightly_but_repeatably():
    first = rules.plant_sensitivities(rules.plant_seed(0))
    again = rules.plant_sensitivities(rules.plant_seed(0))
    other = rules.plant_sensitivities(rules.plant_seed(1))

    assert first == again and first != other
    assert 0.85 <= first["drought"] <= 1.15


def test_rules_reproduce_the_exported_plant_libraries():
    """Runs against the real libraries in assets/exported when they exist."""
    libraries, _ = find_libraries(load_settings().plant_library)
    if not libraries:
        pytest.skip("no exported plant library found")
    for library in libraries:
        manifest = json.loads((library.folder / "manifest.json").read_text(encoding="utf-8"))
        events = library_events(library)      # works for presets and for custom builds
        bed = rules.simulate_bed(rules.build_timeline(events, rules.DEFAULT_PARAMETERS.baseline))
        for record in manifest["states"]:
            day = rules.sample_day(bed, record["simulated_day"])
            where = f"{library.scenario} state {record['index']}"
            assert day.growth_factor == pytest.approx(record["growth_factor"], abs=6e-5), where
            assert day.health_mean == pytest.approx(record["health_mean"], abs=6e-4), where
            assert day.health_min == pytest.approx(record["health_min"], abs=6e-4), where
            assert (day.stage, day.dead_plants, day.dominant_stress, day.health_state) == (
                record["stage"], record["dead_plants"], record["dominant_stress"],
                record["health_state"]), where


def test_closest_view_prefers_matching_growth_health_and_stress(tmp_path):
    write_plant_library(tmp_path, "OPTIMAL", states=3)
    write_plant_library(tmp_path, "DROUGHT", states=3, changes={"SOIL_MOISTURE": 15.0})
    libraries = [load_library(tmp_path / "optimal"), load_library(tmp_path / "drought")]
    healthy = Scenario.from_preset("Optimal").run()
    dry = Scenario.from_preset("Drought", onset_day=5).run()

    match = closest_state(healthy[50], libraries)
    assert (match.library.scenario, match.state.index, match.same_stress) == ("OPTIMAL", 2, True)
    match = closest_state(dry[40], libraries)
    assert match.library.scenario == "DROUGHT" and match.same_stress
    assert "Closest pre-built view: Drought" in match.describe()
    assert closest_state(healthy[10], []) is None


def test_recorded_averages_use_daylight_light_only():
    frame = pd.DataFrame({"air_temp": [20.0, 30.0], "soil_temp_1": [20.0, 24.0],
                          "soil_temp_2": [22.0, 26.0], "humidity": [60.0, 80.0],
                          "par": [0.0, 500.0]})

    assert recorded_averages(frame) == {"AIR_TEMPERATURE": 25.0, "SOIL_TEMPERATURE": 23.0,
                                        "AIR_HUMIDITY": 70.0, "LIGHT_INTENSITY": 500.0}


# ---- animation frames and the optional Blender build ---------------------------

def test_animation_days_cover_the_range_within_the_frame_limit():
    assert animation_days(19, 38) == list(range(19, 39))
    assert animation_days(38, 19) == list(range(19, 39))
    whole_life = animation_days(0, 50)
    assert whole_life[0] == 0 and whole_life[-1] == 50 and len(whole_life) <= 26


def test_preset_library_gives_exact_frames_for_its_own_conditions(tmp_path):
    write_plant_library(tmp_path, "OPTIMAL", states=6)
    write_plant_library(tmp_path, "DROUGHT", states=6, changes={"SOIL_MOISTURE": 15.0})
    libraries = [load_library(tmp_path / "optimal"), load_library(tmp_path / "drought")]
    drought = Scenario.from_preset("Drought", onset_day=19)

    assert exact_library(drought, libraries).scenario == "DROUGHT"
    frames = frames_for_days(drought, drought.run(), 15, 45, libraries)
    assert [(f.day, f.library_key, f.state_index, f.exact) for f in frames] == [
        (20, "drought", 2, True), (30, "drought", 3, True), (40, "drought", 4, True)]

    shifted = Scenario.from_preset("Drought", onset_day=10)      # no library for this onset day
    assert exact_library(shifted, libraries) is None
    frames = frames_for_days(shifted, shifted.run(), 15, 45, libraries)
    assert frames and not any(frame.exact for frame in frames)
    assert all("Closest pre-built view" in frame.note for frame in frames)


def test_job_file_and_command_for_a_custom_build(tmp_path):
    from buckwheat_twin.config import Settings

    settings = Settings(project_root=tmp_path, sensor_root=tmp_path, image_root=tmp_path,
                        plant_library=tmp_path / "library", app_data=tmp_path / "app_data")
    scenario = Scenario.from_preset("Heat stress", onset_day=12)
    job_file, folder = prepare_job(settings, scenario.events(), [12, 13, 14], scenario.describe())
    job = json.loads(job_file.read_text(encoding="utf-8"))

    assert folder.startswith("custom_") and job["folder"] == folder
    assert job["days"] == [12, 13, 14] and job["events"][1]["AIR_TEMPERATURE"] == 40.0
    assert "From day 12: air temperature 40 °C" in job["description"]
    arguments = blender_arguments(settings, job_file)
    assert arguments[:3] == ["--background", "--factory-startup", "--python"]
    assert arguments[-4:] == ["--job", str(job_file), "--out", str(tmp_path / "library")]


def test_only_earlier_custom_builds_are_removed(tmp_path):
    write_plant_library(tmp_path, "OPTIMAL")
    old = write_plant_library(tmp_path, "CUSTOM")
    old.rename(tmp_path / "custom_20300101_000000")
    (tmp_path / "custom_notes").mkdir()
    (tmp_path / "custom_notes" / "mine.txt").write_text("keep")
    remove_old_custom_libraries(tmp_path)

    assert (tmp_path / "optimal").is_dir()
    assert not (tmp_path / "custom_20300101_000000").exists()
    assert (tmp_path / "custom_notes" / "mine.txt").is_file()     # not a library: left alone
