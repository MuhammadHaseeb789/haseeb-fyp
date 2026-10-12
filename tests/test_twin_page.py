"""Tests for the 3D twin page. The embedded browser is replaced by a stand-in
that records what the page asks it to draw, so no browser is started."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from buckwheat_twin.ui.session import load_session
from buckwheat_twin.ui.twin_page import TwinPage, describe_scenario, with_unit
from buckwheat_twin.viewer.library import load_library

from conftest import StandInBridge, build_photo_dataset, write_plant_library


@pytest.fixture(scope="module")
def application():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def session(tmp_path, write_day):
    return load_session(build_photo_dataset(tmp_path, write_day))


def test_page_explains_how_to_create_a_library_when_none_exists(application, session):
    page = TwinPage(session, StandInBridge)

    assert page.libraries == [] and page.bridge is None


def test_states_are_sent_to_the_view_once_it_is_ready(application, session):
    write_plant_library(session.settings.plant_library, "OPTIMAL", states=3)
    write_plant_library(session.settings.plant_library, "DROUGHT", states=3,
                        changes={"SOIL_MOISTURE": 15.0})
    page = TwinPage(session, StandInBridge)
    bridge = page.bridge
    assert bridge.shown == []                       # nothing is drawn before the view reports ready

    bridge.message.emit({"type": "ready"})
    assert bridge.shown[-1] == ("optimal", "soil.glb", "state_00.glb", "state_01.glb")

    page.slider.setValue(2)
    assert bridge.shown[-1] == ("optimal", "soil.glb", "state_02.glb", None)
    assert page.fact_values["Stage"].text() == "Stage 2"
    assert page.fact_values["Tallest plant"].text() == "15.0 cm"
    assert page.state_label.text() == "3 of 3, day 20 of 50"

    page.scenario_box.setCurrentIndex(1)
    assert bridge.shown[-1][0] == "drought"
    assert page.fact_values["Main stress"].text() == "Drought"
    assert "soil moisture 15%" in page.scenario_note.text()

    bridge.message.emit({"type": "shown", "milliseconds": 42, "triangles": 1200})
    assert page.status.text() == "Drawn in 42 ms, 1,200 triangles"
    bridge.message.emit({"type": "error", "message": "boom"})
    assert "boom" in page.status.text()

    page.reset_button.click()
    assert bridge.resets == 1


def test_play_advances_and_stops_at_the_last_state(application, session):
    write_plant_library(session.settings.plant_library, "OPTIMAL", states=3)
    page = TwinPage(session, StandInBridge)
    page.play_button.setChecked(True)
    for _ in range(3):
        page._play_step()

    assert page.slider.value() == 2 and not page.play_button.isChecked()


def test_scenario_wording(tmp_path):
    healthy = load_library(write_plant_library(tmp_path / "a", "OPTIMAL"))
    stressed = load_library(write_plant_library(
        tmp_path / "b", "COMBINED_STRESS", changes={"AIR_TEMPERATURE": 37.0, "SOIL_PH": 5.0}))

    assert "optimum" in describe_scenario(healthy)
    assert describe_scenario(stressed).endswith("then air temperature 37 °C, soil pH 5.")
    assert with_unit(20.0, "%") == "20%" and with_unit(65.0, "% RH") == "65 % RH"
