"""Smoke tests for the desktop interface on a small synthetic dataset.

They run without a visible window (Qt's "offscreen" mode).
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from buckwheat_twin.analysis.photo_pipeline import analyse_photos
from buckwheat_twin.ui import theme
from buckwheat_twin.ui.main_window import MainWindow
from buckwheat_twin.ui.session import load_session, with_breaks

from conftest import StandInBridge, build_photo_dataset


@pytest.fixture(scope="module")
def application():
    app = QApplication.instance() or QApplication([])
    theme.configure_charts()
    return app


@pytest.fixture
def window(application, tmp_path, write_day):
    settings = build_photo_dataset(tmp_path, write_day)
    analyse_photos(settings)
    main = MainWindow(load_session(settings), StandInBridge)     # no embedded browser needed here
    main.show()
    application.processEvents()
    yield main
    main.history.photo.wait_for_idle()
    main.close()
    application.processEvents()


def test_window_opens_with_ten_pages(window):
    assert window.pages.count() == 10
    assert len(window.history.panels) == 6
    assert window.history.slider.maximum() == 13


def test_cursor_updates_readout_and_photo_information(window, application):
    history = window.history
    window.show_page(1)
    history.set_index(3)
    history.photo.wait_for_idle()
    application.processEvents()

    assert "10:15:00" in history.time_label.text()
    assert history.value_labels["air_temp"].text() == "28.1"
    assert history.light_chip.text() == "Daylight"
    assert history.position_chip.text() == "Camera position 1"
    assert history.panels[0].cursor.value() == window.session.seconds[3]

    history.set_index(6)
    assert history.light_chip.text().startswith("Camera view")      # the nearest daylight photo


def test_daylight_only_stepping_skips_night_frames(window):
    history = window.history
    history.set_index(5)
    history.skip_box.setChecked(True)
    history.step(1)

    assert history.index == 8


def test_hiding_a_chart_keeps_the_time_axis_on_the_last_visible_one(window, application):
    history = window.history
    window.show_page(1)
    history.toggles[-1].setChecked(False)
    application.processEvents()

    assert not history.panels[-1].isVisible()
    assert history.panels[-2].plot.getPlotItem().getAxis("bottom").style["showValues"]


def test_position_label_is_saved_as_manual_data(window, application):
    quality = window.quality
    quality.tabs.setCurrentIndex(4)
    quality.position_table.selectRow(1)
    quality._position_selected()
    quality.label_edit.setText("second view")
    quality.bed_choice.setCurrentIndex(1)
    quality._save_label()

    stored = window.session.store.load_positions().set_index("position_id").loc[2]
    assert (stored["label"], stored["shows_bed"], stored["labelled_by"]) == ("second view", 1, "manual")
    window.history.set_index(9, force=True)
    assert window.history.position_chip.text() == "Camera position 2: second view"


def test_window_opens_before_any_photo_has_been_measured(application, tmp_path, write_day):
    settings = build_photo_dataset(tmp_path, write_day)
    session = load_session(settings)             # no photo analysis has been run
    main = MainWindow(session, StandInBridge)
    main.history.set_index(2, force=True)

    assert not session.photos_measured
    assert main.history.light_chip.text().startswith("Camera view")
    main.history.photo.wait_for_idle()
    main.close()


def test_lines_are_broken_across_logging_gaps():
    import numpy as np

    x, y = with_breaks(np.array([0.0, 300.0, 4000.0]), np.array([1.0, 2.0, 3.0]))

    assert len(x) == 4 and np.isnan(y[2])


def test_hover_tooltip_and_period_summary_use_recorded_values(window):
    history = window.history
    chart = history.panels[0]
    history._hover_time(window.session.seconds[3], chart)

    assert chart.tip.isVisible()
    html = chart.tip.textItem.toHtml()
    assert "10:15" in html and "28.1" in html and "°C" in html

    model = history.stats_table.model()
    frame = model.frame().set_index("measurement")
    assert frame.loc["Air temperature", "minimum"] == "28.1"
    assert frame.loc["Air temperature", "readings"] == "14"
    history.toggles[0].setChecked(False)              # hiding a chart drops it from the summary
    assert "Air temperature" not in history.stats_table.model().frame()["measurement"].tolist()
