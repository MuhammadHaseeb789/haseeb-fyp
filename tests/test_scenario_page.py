"""Tests for the Scenarios page and its link to the 3D twin, on synthetic data."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from buckwheat_twin.ui import theme
from buckwheat_twin.ui.main_window import MainWindow
from buckwheat_twin.ui.scenario_page import CUSTOM, ScenarioPage, assumptions_table
from buckwheat_twin.ui.session import load_session

from buckwheat_twin.config import Settings
from buckwheat_twin.simulation import blender_build
from buckwheat_twin.simulation.frames import exact_library

from conftest import StandInBridge, build_photo_dataset, synthetic_row, write_plant_library


@pytest.fixture(scope="module")
def application():
    app = QApplication.instance() or QApplication([])
    theme.configure_charts()
    return app


@pytest.fixture
def session(tmp_path, write_day):
    settings = build_photo_dataset(tmp_path, write_day)
    write_plant_library(settings.plant_library, "OPTIMAL", states=3)
    write_plant_library(settings.plant_library, "DROUGHT", states=3, changes={"SOIL_MOISTURE": 15.0})
    return load_session(settings)


def test_preset_fills_the_values_and_reports_the_simulated_day(application, session):
    page = ScenarioPage(session)
    page.preset_box.setCurrentText("Drought")
    page.day_slider.setValue(40)

    assert page.changed_spins["SOIL_MOISTURE"].value() == 15.0
    assert page.normal_spins["SOIL_MOISTURE"].value() == 70.0
    assert "Main stress: drought." in page.facts.text()
    assert page.bed[40].health_mean == pytest.approx(0.40, abs=0.01)
    assert "Drought" in page.stress_chart.legend.text()


def test_editing_a_value_makes_the_scenario_custom_and_recalculates(application, session):
    page = ScenarioPage(session)
    page.preset_box.setCurrentText("No change")
    before = page.bed[50].health_mean
    page.changed_spins["AIR_TEMPERATURE"].setValue(41.0)

    assert page.preset_box.currentText() == CUSTOM
    assert page.bed[50].health_mean < before
    assert page.scenario().differences() == {"AIR_TEMPERATURE": 41.0}


def test_recovery_day_is_used_only_when_ticked(application, session):
    page = ScenarioPage(session)
    page.preset_box.setCurrentText("Drought")
    assert page.scenario().recovery_day is None
    page.recovery_box.setChecked(True)

    assert page.scenario().recovery_day == 38 and page.preset_box.currentText() == "Drought"


def test_recorded_averages_fill_only_what_the_rig_measures(application, session):
    page = ScenarioPage(session)
    page.preset_box.setCurrentText("Drought")
    page.averages_button.click()

    assert page.normal_spins["AIR_TEMPERATURE"].value() == 28.1      # the synthetic readings
    assert page.changed_spins["AIR_TEMPERATURE"].value() == 28.1     # followed, as it was unchanged
    assert page.changed_spins["SOIL_MOISTURE"].value() == 15.0       # the drought setting is kept
    assert page.normal_spins["SOIL_PH"].value() == 6.5               # no sensor, left alone
    assert page.preset_box.currentText() == CUSTOM


def test_recorded_period_is_marked_once_the_sowing_date_is_known(application, session):
    page = ScenarioPage(session)
    assert "recorded period" not in page.axis_note.text()
    session.set_sowing_date(pd.Timestamp("2029-12-22"))
    page._recalculate()

    assert "day 10 to day 10 after sowing" in page.axis_note.text()


def test_show_in_3d_opens_the_twin_on_the_closest_state(application, session):
    window = MainWindow(session, StandInBridge)
    window.scenario_lab.bed.bridge.message.emit({"type": "ready"})
    scenarios = window.scenarios
    scenarios.preset_box.setCurrentText("Drought")
    scenarios.onset_spin.setValue(5)
    scenarios.day_slider.setValue(40)
    scenarios.view_button.click()

    assert window.pages.currentWidget() is window.scenario_lab
    assert window.scenario_lab.stack.currentWidget() is window.scenario_lab.bed
    assert window.scenario_lab.bed.library.scenario == "DROUGHT"
    assert window.scenario_lab.bed.bridge.shown[-1][0] == "drought"
    assert not window.scenario_lab.bed.banner.isHidden()
    assert window.scenario_lab.bed.match_note.text().startswith("Sent from Scenario Lab, simulated day 40.")

    window.scenario_lab.bed.slider.setValue(0)                 # moving the slider by hand clears the note
    assert window.scenario_lab.bed.banner.isHidden()
    window.history.photo.wait_for_idle()
    window.close()


def test_animation_range_follows_the_changed_period_until_edited(application, session):
    page = ScenarioPage(session)
    page.preset_box.setCurrentText("Drought")
    assert page.animation_range() == (19, 50)
    page.recovery_box.setChecked(True)
    assert page.animation_range() == (19, 38)

    page.to_spin.setValue(30)                      # set by hand: no longer follows
    page.onset_spin.setValue(12)
    assert page.animation_range() == (19, 30)


def test_play_in_3d_steps_through_the_frames(application, session):
    window = MainWindow(session, StandInBridge)
    window.scenario_lab.bed.bridge.message.emit({"type": "ready"})
    scenarios = window.scenarios
    scenarios.preset_box.setCurrentText("Drought")
    scenarios.from_spin.setValue(5)
    scenarios.to_spin.setValue(45)
    scenarios.play_button.click()
    twin = window.scenario_lab.bed

    assert window.pages.currentWidget() is window.scenario_lab
    assert twin.match_note.text().startswith("Frame 1 of 2. Simulated day 10")     # states at day 10 and 20
    assert "generated for exactly these conditions" in twin.match_note.text()
    twin._next_frame()
    assert twin.match_note.text().startswith("Frame 2 of 2.") and twin.slider.value() == 2
    twin._next_frame()                             # past the end: stops and offers a replay
    assert not twin._frame_timer.isActive() and not twin.replay_button.isHidden()

    twin.slider.setValue(0)                        # taking over the slider ends the animation
    assert twin.banner.isHidden()
    window.history.photo.wait_for_idle()
    window.close()


def test_build_button_explains_when_blender_is_missing(application, session, monkeypatch):
    monkeypatch.setattr("buckwheat_twin.simulation.blender_build.find_blender", lambda settings: None)
    page = ScenarioPage(session)

    assert not page.build_button.isEnabled()
    assert "Blender, which was not found" in page.animation_note.text()


def test_sowing_date_is_saved_and_shown_with_each_reading(application, session):
    window = MainWindow(session, StandInBridge)
    window.dashboard.sowing_edit.setDate(window.dashboard.sowing_edit.date().addDays(-9))
    window.dashboard._save_sowing()

    assert session.sowing_date == pd.Timestamp("2029-12-23")
    assert "day 9 after sowing" in window.history.time_label.text()
    window.history.photo.wait_for_idle()
    window.close()


def test_every_assumption_is_listed_as_an_assumption():
    table = assumptions_table()

    assert len(table) >= 20 and (table["Source"].str.startswith("Assumption")).all()


# ---- following the recorded greenhouse (synthetic full days) -----------------

@pytest.fixture
def recorded_session(tmp_path, write_day):
    """Two full SYNTHETIC days of five-minute readings (no photos)."""
    for date, air in (("2030-01-05", "30.0"), ("2030-01-06", "34.0")):
        times = pd.date_range(date, periods=288, freq="5min")
        write_day(date, [synthetic_row(f"{t:%Y-%m-%d %H:%M:%S}", airTemperature=air) for t in times])
    settings = Settings(project_root=tmp_path, sensor_root=write_day.root,
                        image_root=tmp_path / "pictures", plant_library=tmp_path / "library",
                        app_data=tmp_path / "app_data")
    write_plant_library(settings.plant_library, "OPTIMAL", states=3)
    return load_session(settings)


def test_without_a_sowing_date_the_recording_cannot_be_followed(application, recorded_session):
    page = ScenarioPage(recorded_session)

    assert page.base_box.currentData() == "optimum" and not page.following_recording
    assert not page.base_box.model().item(0).isEnabled()
    assert "sowing date" in page.base_note.text()


def test_with_a_sowing_date_the_bed_follows_the_recorded_days(application, recorded_session):
    recorded_session.set_sowing_date(pd.Timestamp("2030-01-01"))
    page = ScenarioPage(recorded_session)
    scenario = page.scenario()

    assert page.following_recording and scenario.recorded is not None
    assert not page.normal_spins["AIR_TEMPERATURE"].isEnabled()
    assert page.normal_spins["AIR_TEMPERATURE"].value() == 32.0      # average of the two days
    assert scenario.differences() == {}
    assert "Green band: conditions recorded by the rig, day 4 to day 5" in page.axis_note.text()
    page.day_slider.setValue(5)
    assert "Observed: recorded that day (air 34.0 °C" in page.facts.text()
    page.day_slider.setValue(30)
    assert "Predicted: after the recording ended" in page.facts.text()


def test_a_what_if_change_is_laid_on_the_recording(application, recorded_session):
    recorded_session.set_sowing_date(pd.Timestamp("2030-01-01"))
    page = ScenarioPage(recorded_session)
    plain_health = page.bed[40].health_mean
    page.preset_box.setCurrentText("Drought")
    scenario = page.scenario()

    assert scenario.recorded is not None and scenario.differences() == {"SOIL_MOISTURE": 15.0}
    assert page.bed[40].health_mean < plain_health
    assert "Intervention from day 19: soil moisture 15%." in scenario.describe()

    page.base_box.setCurrentIndex(1)                   # back to the generator optimum
    assert page.scenario().recorded is None
    assert page.scenario().differences() == {"SOIL_MOISTURE": 15.0}
    assert page.normal_spins["AIR_TEMPERATURE"].isEnabled()


def test_exact_frames_built_for_the_recording_are_recognised(application, recorded_session):
    import json

    recorded_session.set_sowing_date(pd.Timestamp("2030-01-01"))
    page = ScenarioPage(recorded_session)
    scenario = page.scenario()
    job_file, folder = blender_build.prepare_job(recorded_session.settings, scenario.events(),
                                                 [4, 5], scenario.describe(), "Recorded greenhouse")
    job = json.loads(job_file.read_text(encoding="utf-8"))
    assert job["title"] == "Recorded greenhouse" and job["events"] == scenario.events()

    library = write_plant_library(recorded_session.settings.plant_library, folder, states=2)
    manifest = json.loads((library / "manifest.json").read_text(encoding="utf-8"))
    manifest.update(scenario="CUSTOM", title=job["title"], timeline=job["events"])
    (library / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    page._end_build()

    assert exact_library(scenario, page.libraries).key == folder.lower()


def test_the_recorded_greenhouse_build_is_kept_and_serves_nearby_days(application, recorded_session):
    import json

    from buckwheat_twin.simulation.frames import frame_for_day

    settings = recorded_session.settings
    recorded_session.set_sowing_date(pd.Timestamp("2030-01-01"))
    page = ScenarioPage(recorded_session)
    scenario = page.scenario()
    _, folder = blender_build.prepare_job(settings, scenario.events(), [0, 10], scenario.describe(),
                                          "Recorded greenhouse", blender_build.RECORDED_FOLDER)
    assert folder == "recorded_greenhouse"
    library = write_plant_library(settings.plant_library, folder, states=2)   # days 0 and 10
    manifest = json.loads((library / "manifest.json").read_text(encoding="utf-8"))
    manifest.update(scenario="CUSTOM", title="Recorded greenhouse", timeline=scenario.events())
    (library / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    blender_build.remove_old_custom_libraries(settings.plant_library)     # a custom build leaves it
    page._end_build()

    near = frame_for_day(scenario, page.bed, 11, page.libraries)
    far = frame_for_day(scenario, page.bed, 5, page.libraries)
    assert near.exact and near.library_key == "recorded_greenhouse" and near.day == 10
    assert "on day 10, the nearest day built" in near.note
    assert not far.exact

    blender_build.remove_recorded_library(settings.plant_library)
    assert not library.exists()


def test_history_opens_the_greenhouse_on_the_cursor_day(application, recorded_session):
    window = MainWindow(recorded_session, StandInBridge)
    history = window.history
    history.set_index(10, force=True)
    window.dashboard.sowing_edit.setDate(window.dashboard.sowing_edit.date().addDays(-4))
    window.dashboard._save_sowing()                     # sown 2030-01-01: readings are days 4 and 5
    assert window.scenarios.following_recording
    assert history.twin_button.isEnabled()
    history.twin_button.click()

    assert window.pages.currentWidget() is window.twin
    moment = recorded_session.readings["timestamp"].iloc[10].normalize()
    sown, _, end = window.twin._range()
    assert window.twin._day == min(max(moment, sown), end)
    window.close()
