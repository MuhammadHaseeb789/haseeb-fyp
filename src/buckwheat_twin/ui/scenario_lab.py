"""Scenario Lab: the two ways of testing a change to the greenhouse, side by side.

  Predictive analysis    the machine-learning growth model starts from the plants
                         as they are now and runs the days ahead with and
                         without a change (whatif_page.py)
  Scenario simulation    the rule-based scenario engine, unchanged: presets,
                         custom conditions, the recorded greenhouse, stress onset
                         and recovery, simulated over the whole crop life
                         (scenario_page.py)
  3D scenario bed        the bed the scenario engine produces, drawn from the
                         exported plant libraries, with playback of a scenario
                         (bed_page.py)

The scenario engine's "Show in 3D" and "Play in 3D" open the 3D scenario bed
here; the walk-in greenhouse (3D Digital Twin page) follows the growth model.
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QStackedWidget, QVBoxLayout, QWidget

from .bed_page import TwinPage as BedPage
from .crop import CropState
from .scenario_page import ScenarioPage
from .session import Session
from .whatif_page import WhatIfPage
from .widgets import PageScroll, Segmented

WHATIF, SCENARIO, BED = "whatif", "scenario", "bed"


class ScenarioLabPage(QWidget):
    opened = Signal()           # the 3D scenario bed was asked for: bring this page forward
    to_twin = Signal(str, dict)  # ("whatif" | "scenario", result) for the walk-in 3D greenhouse
    def __init__(self, session: Session, crop: CropState, bridge_factory=None, live_feed=None):
        super().__init__()
        self.setObjectName("page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        # the three parts are chosen in a segmented control floating at the top right,
        # level with the page title
        self.switch = Segmented([(WHATIF, "Predictive analysis", "trend"),
                                 (SCENARIO, "Scenario simulation", "flask"),
                                 (BED, "3D scenario bed", "box")], WHATIF)
        self.switch.setParent(self)
        self.switch.chosen.connect(self.show_part)

        self.whatif = WhatIfPage(crop)
        self.scenarios = ScenarioPage(session)
        self.bed = BedPage(session, bridge_factory, live_feed)
        self.stack = QStackedWidget()
        self.stack.setStyleSheet("QStackedWidget { background: transparent; }")
        self.parts = {WHATIF: self.whatif, SCENARIO: self.scenarios, BED: self.bed}
        self.holders = {}
        for key, page in self.parts.items():
            page.layout().setContentsMargins(30, 26, 30, 24)
            holder = page if key == BED else PageScroll(page)       # the 3D bed fills the window
            self.holders[key] = holder
            self.stack.addWidget(holder)
        outer.addWidget(self.stack, 1)

        self.scenarios.show_in_3d.connect(self._show_in_3d)
        self.scenarios.play_in_3d.connect(self._play_in_3d)
        self.scenarios.libraries_changed.connect(self.bed.reload_libraries)
        self.whatif.show_in_twin.connect(lambda result: self.to_twin.emit("whatif", result))
        self.scenarios.show_in_twin.connect(lambda result: self.to_twin.emit("scenario", result))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        hint = self.switch.sizeHint()
        self.switch.setGeometry(self.width() - hint.width() - 30, 22, hint.width(), hint.height())
        self.switch.raise_()

    def show_part(self, key: str) -> None:
        self.switch.set_current(key)
        self.stack.setCurrentWidget(self.holders[key])

    def _show_in_3d(self, library_key: str, state_index: int, note: str) -> None:
        self.bed.show_match(library_key, state_index, note)
        self.show_part(BED)
        self.opened.emit()

    def _play_in_3d(self, frames: list) -> None:
        self.bed.reload_libraries()
        self.show_part(BED)
        self.opened.emit()
        self.bed.play_frames(frames)

    def sowing_changed(self) -> None:
        self.scenarios.sowing_changed()

    def shut_down(self) -> None:
        self.scenarios.wait_for_build()
        self.bed.shut_down()
