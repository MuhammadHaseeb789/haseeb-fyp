"""Tests for the glass layout: pages scroll instead of being squeezed, the status
lives in the navigation capsule, the What-if sliders go both ways, and AI
Decisions shows the next 24 hours."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from buckwheat_twin.ui import theme
from buckwheat_twin.ui.crop import CropState
from buckwheat_twin.ui.decisions_page import DecisionsPage
from buckwheat_twin.ui.session import load_session
from buckwheat_twin.ui.whatif_page import CONTROLS, WhatIfPage
from buckwheat_twin.ui.widgets import FlowGrid, PageScroll, card

from conftest import StandInBridge, build_photo_dataset


@pytest.fixture(scope="module")
def application():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def session(tmp_path, write_day):
    return load_session(build_photo_dataset(tmp_path, write_day))


def test_a_tall_page_scrolls_instead_of_being_squeezed(application):
    page = QWidget()
    layout = QVBoxLayout(page)
    for _ in range(6):
        frame, inner = card()
        frame.setMinimumHeight(200)
        layout.addWidget(frame)
    holder = PageScroll(page)
    holder.resize(900, 500)
    holder.show()
    application.processEvents()
    assert page.height() >= 6 * 200                    # every card keeps its height
    assert page.width() <= holder.viewport().width()   # and no sideways scrolling is needed
    assert holder.verticalScrollBar().maximum() > 0
    holder.close()


def test_cards_wrap_and_the_grid_is_as_tall_as_its_rows(application):
    grid = FlowGrid(min_width=300, max_columns=3, allowed=(3, 2, 1))
    for _ in range(5):
        frame, inner = card()
        inner.addWidget(QLabel("A long reason that wraps over several lines " * 4, wordWrap=True))
        grid.add(frame)
    one_row = grid.heightForWidth(2000)
    assert grid.heightForWidth(650) > one_row          # fewer columns: more rows, taller


def test_status_and_theme_switch_live_in_the_navigation_capsule(application, session):
    from buckwheat_twin.ui.main_window import MainWindow
    window = MainWindow(session, StandInBridge)
    assert window.live_pill.parent() is window.nav_rail
    assert window.theme_switch.parent() is window.nav_rail and window.clock.parent() is window.nav_rail
    assert not window.top_bar.isVisible()
    before = theme.current().name
    window.theme_switch.click()
    assert theme.current().name != before
    window.set_theme(before)
    window.close()


def test_what_if_sliders_can_lower_every_setting(application, session):
    page = WhatIfPage(CropState(session))
    for key, _name, _unit, low, high, _step, _scale in CONTROLS:
        if key == "days":
            continue
        assert low < 0 < high, key                     # less and more than today
        page.sliders[key].setValue(low)
        assert page.sliders[key].value() == low
    assert page.change().lamp_hours < 0
    assert "-8 h grow light" in page.title(14)


def test_fewer_grow_light_hours_never_make_light_negative():
    from buckwheat_twin.ml import growth
    weather = pd.DataFrame({"t_mean": [20.0], "t_min": [15.0], "t_max": [25.0], "rh_mean": [60.0],
                            "vpd_day": [1.0], "vpd_mean": [0.8], "gdd": [10.0], "dli": [0.5],
                            "soil_moisture": [900.0]})
    out = growth.apply_what_if(weather, growth.WhatIf(lamp_hours=-8))
    assert float(out["dli"].iloc[0]) == 0.0


def test_ai_decisions_show_the_next_24_hours(application, session):
    page = DecisionsPage(CropState(session))
    assert len(page.tiles) == 10
    times = [tile.time.text() for tile in page.tiles]
    assert all(len(t) == 5 and t[2] == ":" for t in times)
    tags = page._tags([type("D", (), {"title": "Help pollination mid-morning", "level": "info"})()],
                      [pd.Timestamp("2026-12-03 10:00")], [24.0])
    assert tags == ["Pollinate"]
