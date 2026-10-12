"""The main window: a navigation rail and one page per task."""

from __future__ import annotations

from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow,
                               QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from .forecast_page import ForecastPage
from .history_page import HistoryPage
from .overview_page import OverviewPage
from .quality_page import QualityPage
from .scenario_page import ScenarioPage
from .session import Session
from .twin_page import TwinPage


class MainWindow(QMainWindow):
    def __init__(self, session: Session, bridge_factory=None):
        """bridge_factory lets tests replace the embedded browser with a stand-in."""
        super().__init__()
        self.session = session
        self.setWindowTitle("Buckwheat Digital Twin")
        self.resize(1400, 860)
        self.setMinimumSize(1100, 680)

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setCentralWidget(central)

        rail = QFrame()
        rail.setObjectName("rail")
        rail.setFixedWidth(196)
        rail_layout = QVBoxLayout(rail)
        rail_layout.setContentsMargins(0, 0, 0, 12)
        rail_layout.setSpacing(0)
        name = QLabel("Buckwheat\nDigital Twin")
        name.setObjectName("railTitle")
        rail_layout.addWidget(name)
        crop = QLabel("Greenhouse bed")
        crop.setObjectName("railNote")
        rail_layout.addWidget(crop)

        self.pages = QStackedWidget()
        self.overview = OverviewPage(session)
        self.history = HistoryPage(session)
        self.quality = QualityPage(session)
        self.quality.photos_changed.connect(self._photos_changed)
        self.twin = TwinPage(session, bridge_factory)
        self.forecasts = ForecastPage(session)
        self.scenarios = ScenarioPage(session)
        self.scenarios.show_in_3d.connect(self._show_in_3d)
        self.scenarios.play_in_3d.connect(self._play_in_3d)
        self.scenarios.libraries_changed.connect(self.twin.reload_libraries)
        self.history.show_in_3d.connect(self._show_in_3d)
        self.overview.sowing_changed.connect(self._sowing_changed)

        self._buttons = QButtonGroup(self)
        for index, (text, page) in enumerate((("Overview", self.overview),
                                              ("Sensor history", self.history),
                                              ("3D twin", self.twin),
                                              ("Scenarios", self.scenarios),
                                              ("Forecasts", self.forecasts),
                                              ("Data quality", self.quality))):
            self.pages.addWidget(page)
            button = QPushButton(text)
            button.setCheckable(True)
            button.clicked.connect(lambda _=False, i=index: self.pages.setCurrentIndex(i))
            self._buttons.addButton(button, index)
            rail_layout.addWidget(button)
        rail_layout.addStretch(1)
        self._buttons.button(0).setChecked(True)

        layout.addWidget(rail)
        layout.addWidget(self.pages, 1)

    def show_page(self, index: int) -> None:
        self._buttons.button(index).setChecked(True)
        self.pages.setCurrentIndex(index)

    def _show_in_3d(self, library_key: str, state_index: int, note: str) -> None:
        self.twin.show_match(library_key, state_index, note)
        self.show_page(self.pages.indexOf(self.twin))

    def _play_in_3d(self, frames: list) -> None:
        self.twin.reload_libraries()
        self.show_page(self.pages.indexOf(self.twin))
        self.twin.play_frames(frames)

    def _sowing_changed(self) -> None:
        self.history.set_index(self.history.index, force=True)
        self.scenarios.sowing_changed()

    def _photos_changed(self) -> None:
        self.overview.refresh()
        self.history.set_index(self.history.index, force=True)

    def closeEvent(self, event) -> None:
        self.quality.wait_for_worker()
        self.scenarios.wait_for_build()
        self.forecasts.wait_for_worker()
        self.twin.shut_down()
        super().closeEvent(event)
