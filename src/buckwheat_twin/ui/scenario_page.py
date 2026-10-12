"""Scenarios: choose conditions and see what the rules say happens to the bed.

The bed can follow the recorded greenhouse day by day (observed conditions
while the rig was logging, a typical recorded day after it stopped), or
start from the generator's optimum. Either way a what-if change can be laid
on top from a chosen day.

Nothing here touches the greenhouse. The results are a hypothetical
simulation from assumed rules, and the assumptions are listed on the page.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pyqtgraph as pg
from PySide6.QtCore import QProcess, Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QGridLayout,
                               QHBoxLayout, QHeaderView, QLabel, QProgressBar, QPushButton,
                               QSlider, QSpinBox, QTableView, QTabWidget, QVBoxLayout, QWidget)

from ..simulation import blender_build, rules
from ..simulation.frames import exact_library, frames_for_days
from ..simulation.recorded import RecordedConditions, filled_sentence
from ..simulation.matching import Match, closest_state
from ..simulation.scenario import (DEFAULT_ONSET_DAY, MEASURED_NOTE, PRESETS, VARIABLE_INFO,
                                   Scenario, recorded_averages, stress_text)
from ..viewer.library import find_libraries
from . import theme
from .session import Session
from .table_model import DataFrameModel

REFERENCE_COLOUR = "#898781"      # the optimal-conditions line, deliberately quiet
CUSTOM = "Custom"
NO_CHANGE = "No change"           # shown for the empty preset
BASE_RECORDED = "recorded"
BASE_OPTIMUM = "optimum"
RECORDED_BAND = (47, 107, 58, 26)        # green wash: conditions observed by the rig
PREDICTED_BAND = (28, 92, 171, 24)       # blue wash: after the recording, a predicted typical day
SHORT_UNITS = {"µmol/m²/s": "µmol"}        # shown inside the number boxes; full unit in the tooltip
HEALTH_TEXT = {"HEALTHY": "Healthy", "MILD_STRESS": "Mild stress",
               "MODERATE_STRESS": "Moderate stress", "SEVERE_STRESS": "Severe stress",
               "CRITICAL": "Critical", "DEAD": "Dead"}


def assumptions_table(p: rules.Parameters = rules.DEFAULT_PARAMETERS) -> pd.DataFrame:
    """Every number the rules use, as a table for the Assumptions tab."""
    rows = []
    for key, envelope in p.envelopes.items():
        label, unit, *_ = VARIABLE_INFO[key]
        rows.append((f"{label}: tolerated range and optimum",
                     f"{envelope.minimum:g} to {envelope.maximum:g}, best at {envelope.optimum:g} {unit}".strip()))
    for name, weight in p.growth_weights.items():
        rows.append((f"Weight of {name} in the growth score", f"{weight:g}"))
    rows += [
        ("Days from sowing to maturity in ideal conditions", f"{p.days_to_maturity:g}"),
        ("Slowest growth, as a share of the ideal rate", f"{p.slowest_growth_rate:g}"),
        ("Health lost per day at full stress", f"{p.stress_accumulation_rate:g}"),
        ("Health regained per day when stress is low", f"{p.recovery_rate:g} of the gap"),
        ("Permanent damage gained per day in severe stress", f"{p.damage_accumulation_rate:g}"),
        ("Stress level below which the plant recovers", f"{p.recovery_stress_threshold:g}"),
        ("Stress level above which damage is permanent", f"{p.severe_damage_threshold:g}"),
        ("Health at which a plant is counted dead", f"{p.death_threshold:g}"),
        ("How quickly felt stress follows the day's stress", f"{p.stress_response_rate:g} per day"),
        ("Difference in sensitivity between plants", f"up to {p.plant_sensitivity_jitter:.0%}"),
    ]
    frame = pd.DataFrame(rows, columns=["Parameter", "Value"])
    frame["Source"] = "Assumption, not yet sourced or calibrated"
    return frame


class DayChart(QWidget):
    """A titled chart against simulated days, with a movable day cursor."""

    def __init__(self, title: str, keys: list[tuple[str, str]]):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self.title = QLabel()
        self.title.setObjectName("chartTitle")
        self.title.setTextFormat(Qt.RichText)
        layout.addWidget(self.title)
        self.set_title(title, keys)
        self.plot = pg.PlotWidget()
        self.plot.setMinimumHeight(110)
        self.plot.setMenuEnabled(False)
        self.plot.hideButtons()
        self.plot.setMouseEnabled(x=False, y=False)
        self.plot.showGrid(x=False, y=True, alpha=0.5)
        self.plot.setYRange(0, 1.02, padding=0)
        item = self.plot.getPlotItem()
        item.getAxis("left").setWidth(40)
        for name in ("left", "bottom"):
            item.getAxis(name).setPen(pg.mkPen(theme.AXIS))
            item.getAxis(name).setTextPen(pg.mkPen(theme.MUTED))
        layout.addWidget(self.plot)
        self.cursor = pg.InfiniteLine(angle=90, movable=False, pen=pg.mkPen(theme.ACCENT, width=1.2))
        self.cursor.setZValue(20)
        self.plot.addItem(self.cursor, ignoreBounds=True)
        self._items: list = []

    def set_title(self, title: str, keys: list[tuple[str, str]]) -> None:
        legend = "".join(f'&nbsp;&nbsp;&nbsp;<span style="color:{colour}">&#9644;</span> '
                         f'<span style="font-weight:400">{name}</span>' for name, colour in keys)
        self.title.setText(title + legend)

    def clear(self) -> None:
        for item in self._items:
            self.plot.removeItem(item)
        self._items = []

    def add_line(self, days, values, colour: str, width: float = 2) -> None:
        self._items.append(self.plot.plot(days, values, pen=pg.mkPen(colour, width=width)))

    def add_band(self, start: float, end: float, colour: tuple = RECORDED_BAND) -> None:
        band = pg.LinearRegionItem(values=(start, end), movable=False,
                                   brush=pg.mkBrush(*colour), pen=pg.mkPen(None))
        band.setZValue(-10)
        self.plot.addItem(band, ignoreBounds=True)
        self._items.append(band)

    def add_marker(self, day: float) -> None:
        line = pg.InfiniteLine(pos=day, angle=90, movable=False, pen=pg.mkPen(theme.MUTED, width=1))
        self.plot.addItem(line, ignoreBounds=True)
        self._items.append(line)


class ScenarioPage(QWidget):
    show_in_3d = Signal(str, int, str)      # library key, state index, explanation
    play_in_3d = Signal(list)               # frames for an animation
    libraries_changed = Signal()            # a custom library was built

    def __init__(self, session: Session):
        super().__init__()
        self.setObjectName("page")
        self.session = session
        self.libraries, _ = find_libraries(session.settings.plant_library)
        self.reference = Scenario().run()
        self.bed: list[rules.BedDay] = self.reference
        self._loading = False
        self._range_edited = False
        self._process: QProcess | None = None
        self._pending_range: tuple[int, int] | None = None
        self._base_chosen = False         # set once the person picks a base themselves
        self.recorded: RecordedConditions | None = None
        self.blender = blender_build.find_blender(session.settings)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 18, 22, 16)
        outer.setSpacing(10)
        heading = QHBoxLayout()
        title = QLabel("Scenarios")
        title.setObjectName("pageTitle")
        heading.addWidget(title)
        chip = QLabel("Simulated")
        chip.setObjectName("chipSimulated")
        chip.setToolTip("Computed from assumed rules. Not a measurement and not a "
                        "machine-learning prediction.")
        heading.addWidget(chip)
        heading.addStretch(1)
        outer.addLayout(heading)
        note = QLabel("Follow the recorded greenhouse or start from ideal conditions, try a "
                      "change, and see what the rules say happens to the bed. Nothing here "
                      "changes the greenhouse, and the rules are assumptions that have not "
                      "been checked against it.")
        note.setObjectName("pageNote")
        note.setWordWrap(True)
        outer.addWidget(note)

        self.tabs = QTabWidget()
        simulation = QWidget()
        body = QHBoxLayout(simulation)
        body.setContentsMargins(0, 8, 0, 0)
        body.setSpacing(12)
        body.addWidget(self._build_controls())
        body.addWidget(self._build_results(), 1)
        self.tabs.addTab(simulation, "Simulation")
        self.tabs.addTab(self._build_assumptions(), "Assumptions")
        outer.addWidget(self.tabs, 1)

        self._refresh_recorded(choose_default=True)

    # ---- construction -------------------------------------------------------

    def _build_controls(self) -> QWidget:
        card = QFrame()
        card.setObjectName("card")
        card.setFixedWidth(412)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        row = QHBoxLayout()
        label = QLabel("Base conditions")
        label.setFixedWidth(104)
        row.addWidget(label)
        self.base_box = QComboBox()
        self.base_box.addItem("Recorded greenhouse", BASE_RECORDED)
        self.base_box.addItem("Generator optimum", BASE_OPTIMUM)
        self.base_box.setItemData(0, "Each day uses the conditions the rig recorded that day. "
                                     "After the recording ends, a typical recorded day is used "
                                     "(a prediction).", Qt.ToolTipRole)
        self.base_box.setItemData(1, "The ideal values the plant generator was written with.",
                                  Qt.ToolTipRole)
        self.base_box.currentIndexChanged.connect(self._base_changed)
        row.addWidget(self.base_box, 1)
        layout.addLayout(row)
        self.base_note = QLabel()
        self.base_note.setObjectName("caption")
        self.base_note.setWordWrap(True)
        layout.addWidget(self.base_note)

        row = QHBoxLayout()
        label = QLabel("What if")
        label.setFixedWidth(104)
        row.addWidget(label)
        self.preset_box = QComboBox()
        for name in PRESETS:
            self.preset_box.addItem(NO_CHANGE if not PRESETS[name] else name, name)
        self.preset_box.addItem(CUSTOM, CUSTOM)
        self.preset_box.currentIndexChanged.connect(self._apply_preset)
        row.addWidget(self.preset_box, 1)
        layout.addLayout(row)

        row = QHBoxLayout()
        row.addWidget(QLabel("Conditions change on day"))
        self.onset_spin = QSpinBox()
        self.onset_spin.setRange(0, int(rules.DEFAULT_PARAMETERS.days_to_maturity))
        self.onset_spin.setValue(DEFAULT_ONSET_DAY)
        self.onset_spin.valueChanged.connect(self._edited)
        row.addWidget(self.onset_spin)
        row.addStretch(1)
        layout.addLayout(row)

        row = QHBoxLayout()
        self.recovery_box = QCheckBox("and return to normal on day")
        self.recovery_box.toggled.connect(self._edited)
        row.addWidget(self.recovery_box)
        self.recovery_spin = QSpinBox()
        self.recovery_spin.setRange(1, int(rules.DEFAULT_PARAMETERS.days_to_maturity))
        self.recovery_spin.setValue(38)
        self.recovery_spin.valueChanged.connect(self._edited)
        row.addWidget(self.recovery_spin)
        row.addStretch(1)
        layout.addLayout(row)

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(5)
        self.column_heads = []
        for column, text in ((1, "Normal"), (2, "From that day")):
            head = QLabel(text)
            head.setObjectName("chartTitle")
            grid.addWidget(head, 0, column)
            self.column_heads.append(head)
        self.normal_spins: dict[str, QDoubleSpinBox] = {}
        self.changed_spins: dict[str, QDoubleSpinBox] = {}
        for row_number, (key, (label, unit, _, low, high)) in enumerate(VARIABLE_INFO.items(), start=1):
            name = QLabel(label + (" *" if key in MEASURED_NOTE else ""))
            name.setObjectName("caption")
            name.setToolTip(MEASURED_NOTE.get(key, "Measured by the rig."))
            grid.addWidget(name, row_number, 0)
            for column, store in ((1, self.normal_spins), (2, self.changed_spins)):
                spin = QDoubleSpinBox()
                spin.setRange(low, high)
                spin.setDecimals(1)
                spin.setSingleStep(10.0 if high > 500 else 0.1 if high <= 10 else 1.0)
                if unit:
                    spin.setSuffix(f" {SHORT_UNITS.get(unit, unit)}")
                    spin.setToolTip(f"{label} in {unit}")
                spin.setFixedWidth(136)
                spin.valueChanged.connect(self._edited)
                grid.addWidget(spin, row_number, column)
                store[key] = spin
        grid.setColumnStretch(0, 1)
        layout.addLayout(grid)

        star = QLabel("* The rig does not measure these in this form: soil moisture is recorded "
                      "as uncalibrated counts, and there is no pH or EC sensor.")
        star.setObjectName("caption")
        star.setWordWrap(True)
        layout.addWidget(star)

        self.averages_button = QPushButton("Use recorded averages as normal")
        self.averages_button.setToolTip("Fills air temperature, soil temperature, humidity and "
                                        "daylight PAR from the recorded data.")
        self.averages_button.clicked.connect(self._use_recorded_averages)
        layout.addWidget(self.averages_button)
        self.averages_note = QLabel()
        self.averages_note.setObjectName("caption")
        self.averages_note.setWordWrap(True)
        layout.addWidget(self.averages_note)
        layout.addStretch(1)
        return card

    def _build_results(self) -> QWidget:
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)
        self.growth_chart = DayChart("Growth <span style='font-weight:400;color:#52514e'>"
                                     "(0 sown, 1 mature)</span>",
                                     [("This scenario", theme.SERIES[0]), ("Optimal conditions", REFERENCE_COLOUR)])
        self.health_chart = DayChart("Bed health <span style='font-weight:400;color:#52514e'>"
                                     "(1 healthy, 0 dead)</span>",
                                     [("Average plant", theme.SERIES[0]), ("Weakest plant", theme.SERIES[1])])
        self.stress_chart = DayChart("Stress by cause", [])
        for chart in (self.growth_chart, self.health_chart, self.stress_chart):
            layout.addWidget(chart, 1)
        self.axis_note = QLabel()
        self.axis_note.setObjectName("caption")
        self.axis_note.setWordWrap(True)
        layout.addWidget(self.axis_note)

        row = QHBoxLayout()
        row.addWidget(QLabel("Day"))
        self.day_slider = QSlider(Qt.Horizontal)
        self.day_slider.setRange(0, int(rules.DEFAULT_PARAMETERS.days_to_maturity))
        self.day_slider.setValue(30)
        self.day_slider.valueChanged.connect(self._day_changed)
        row.addWidget(self.day_slider, 1)
        self.view_button = QPushButton("Show this day in 3D")
        self.view_button.clicked.connect(self._show_in_3d)
        self.view_button.setEnabled(bool(self.libraries))
        row.addWidget(self.view_button)
        layout.addLayout(row)

        self.facts = QLabel()
        self.facts.setTextFormat(Qt.RichText)
        self.facts.setWordWrap(True)
        layout.addWidget(self.facts)
        self.match_note = QLabel()
        self.match_note.setObjectName("caption")
        self.match_note.setWordWrap(True)
        layout.addWidget(self.match_note)

        row = QHBoxLayout()
        row.addWidget(QLabel("Animate from day"))
        last_day = int(rules.DEFAULT_PARAMETERS.days_to_maturity)
        self.from_spin, self.to_spin = QSpinBox(), QSpinBox()
        for spin, value in ((self.from_spin, DEFAULT_ONSET_DAY), (self.to_spin, last_day)):
            spin.setRange(0, last_day)
            spin.setValue(value)
            spin.valueChanged.connect(self._range_changed)
        row.addWidget(self.from_spin)
        row.addWidget(QLabel("to day"))
        row.addWidget(self.to_spin)
        self.play_button = QPushButton("Play in 3D")
        self.play_button.clicked.connect(self._play_in_3d)
        self.play_button.setEnabled(bool(self.libraries))
        row.addWidget(self.play_button)
        self.build_button = QPushButton("Build exact 3D frames")
        self.build_button.clicked.connect(self._build_frames)
        row.addWidget(self.build_button)
        self.build_progress = QProgressBar()
        self.build_progress.setRange(0, 0)
        self.build_progress.setFixedWidth(120)
        self.build_progress.setVisible(False)
        row.addWidget(self.build_progress)
        row.addStretch(1)
        layout.addLayout(row)
        self.animation_note = QLabel()
        self.animation_note.setObjectName("caption")
        self.animation_note.setWordWrap(True)
        layout.addWidget(self.animation_note)
        return card

    def _build_assumptions(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        note = QLabel("These numbers produce every result on this page. They came with the "
                      "plant generator and are assumptions. Each should be replaced by a value "
                      "from published buckwheat studies or fitted to measurements from the bed.")
        note.setObjectName("pageNote")
        note.setWordWrap(True)
        layout.addWidget(note)
        view = QTableView()
        view.setEditTriggers(QTableView.NoEditTriggers)
        view.setSelectionMode(QTableView.NoSelection)
        view.verticalHeader().setVisible(False)
        view.horizontalHeader().setStretchLastSection(True)
        view.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self._assumptions_model = DataFrameModel(assumptions_table())
        view.setModel(self._assumptions_model)
        view.resizeColumnsToContents()
        layout.addWidget(view, 1)
        return page

    # ---- reading and writing the controls ---------------------------------------

    def _set_spins(self, spins: dict[str, QDoubleSpinBox], values: dict[str, float]) -> None:
        for key, spin in spins.items():
            if key in values:
                spin.setValue(values[key])

    @property
    def following_recording(self) -> bool:
        return self.base_box.currentData() == BASE_RECORDED and self.recorded is not None

    def _base_values(self) -> dict[str, float]:
        """The 'normal' column: recorded averages when following the recording."""
        if self.following_recording:
            return dict(self.recorded.average())
        return dict(rules.DEFAULT_PARAMETERS.baseline)

    def _refresh_recorded(self, choose_default: bool = False) -> None:
        """Look again at whether the recording can be followed (after the sowing
        date changes) and pick it as the base unless the person chose otherwise."""
        self.recorded, reason = self.session.recorded_conditions()
        item = self.base_box.model().item(0)
        item.setEnabled(self.recorded is not None)
        self.base_box.blockSignals(True)
        if self.recorded is None:
            self.base_box.setCurrentIndex(1)
        elif choose_default or not self._base_chosen:
            self.base_box.setCurrentIndex(0)
        self.base_box.blockSignals(False)
        self.base_note.setText(reason if self.recorded is None else "")
        self._load_base()

    def _base_changed(self) -> None:
        self._base_chosen = True
        self._load_base()

    def _load_base(self) -> None:
        """Fill the normal column for the chosen base and keep any what-if change."""
        changes = self.scenario().differences() if self.preset_box.currentData() == CUSTOM else None
        recording = self.following_recording
        for spin in self.normal_spins.values():
            spin.setEnabled(not recording)
        self.column_heads[0].setText("Average" if recording else "Normal")
        self.column_heads[0].setToolTip(
            "Average of the recorded days, for reference. Each simulated day uses that day's "
            "own recorded values." if recording else "")
        self.recovery_box.setText("and return to the recording on day" if recording
                                  else "and return to normal on day")
        self.averages_button.setVisible(not recording)
        self.averages_note.setVisible(not recording)
        if self.recorded is not None and recording:
            self.base_note.setText(self.recorded.describe())
        elif self.recorded is not None:
            self.base_note.setText("")
        if changes is None:
            self._apply_preset()
            return
        base = self._base_values()
        self._loading = True
        self._set_spins(self.normal_spins, base)
        self._set_spins(self.changed_spins, {**base, **changes})
        self._loading = False
        self._recalculate()

    def _apply_preset(self) -> None:
        name = self.preset_box.currentData()
        if name == CUSTOM:
            return
        base = self._base_values()
        self._loading = True
        self._set_spins(self.normal_spins, base)
        self._set_spins(self.changed_spins, {**base, **PRESETS[name]})
        self.recovery_box.setChecked(False)
        self.averages_note.setText("")
        self._loading = False
        self._recalculate()

    def sowing_changed(self) -> None:
        self._refresh_recorded()

    def _edited(self) -> None:
        if self._loading:
            return
        if self.sender() not in (self.onset_spin, self.recovery_box, self.recovery_spin):
            self._select_custom()
        self._recalculate()

    def _select_custom(self) -> None:
        self.preset_box.blockSignals(True)
        self.preset_box.setCurrentIndex(self.preset_box.findData(CUSTOM))
        self.preset_box.blockSignals(False)

    def scenario(self) -> Scenario:
        return Scenario(
            normal={key: spin.value() for key, spin in self.normal_spins.items()},
            changed={key: spin.value() for key, spin in self.changed_spins.items()},
            onset_day=self.onset_spin.value(),
            recovery_day=self.recovery_spin.value() if self.recovery_box.isChecked() else None,
            recorded=self.recorded if self.following_recording else None)

    def _use_recorded_averages(self) -> None:
        averages = recorded_averages(self.session.clean)
        if not averages:
            self.averages_note.setText("The dataset has no readings to average.")
            return
        self._loading = True
        for key, value in averages.items():
            changed_differs = abs(self.changed_spins[key].value() - self.normal_spins[key].value()) > 1e-9
            self.normal_spins[key].setValue(value)
            if not changed_differs:
                self.changed_spins[key].setValue(value)
        self._loading = False
        self._select_custom()
        self.averages_note.setText(
            "Filled from the recorded data: mean air temperature, soil temperature and humidity "
            "over all readings, and mean PAR over daylight readings. Soil moisture, pH and EC "
            "are unchanged because the rig cannot supply them.")
        self._recalculate()

    # ---- results ----------------------------------------------------------------

    def _recalculate(self) -> None:
        scenario = self.scenario()
        self.bed = scenario.run()
        days = np.arange(len(self.bed))
        changed = bool(scenario.differences())

        charts = (self.growth_chart, self.health_chart, self.stress_chart)
        for chart in charts:
            chart.clear()
        notes = []
        sown = self.session.sowing_date
        readings = self.session.readings
        if scenario.recorded is not None:
            recorded = scenario.recorded
            end = len(self.bed) - 1
            for chart in charts:
                chart.add_band(recorded.first_recorded_day - 0.5, recorded.last_recorded_day + 0.5)
                if recorded.last_recorded_day < end:
                    chart.add_band(recorded.last_recorded_day + 0.5, end, PREDICTED_BAND)
            notes.append(
                f"Green band: conditions recorded by the rig, day {recorded.first_recorded_day} to "
                f"day {recorded.last_recorded_day} after sowing. Blue band: after the recording "
                f"ends, a typical recorded day is used, which is a prediction. Before day "
                f"{recorded.first_recorded_day} the first recorded days' average is assumed.")
            filled = recorded.days_with("filled")
            if filled:
                notes.append(filled_sentence(filled))
        elif sown is not None and len(readings):
            first = self.session.days_after_sowing(readings["timestamp"].min())
            last = self.session.days_after_sowing(readings["timestamp"].max())
            for chart in charts:
                chart.add_band(first, last)
            notes.append(f"The green band is the recorded period, day {first} to day {last} after sowing.")
        if changed:
            for chart in charts:
                chart.add_marker(scenario.onset_day)
                if scenario.recovery_day is not None and scenario.recovery_day > scenario.onset_day:
                    chart.add_marker(scenario.recovery_day)
            notes.append("Thin grey lines mark the days the what-if change starts and ends."
                         if scenario.recorded is not None else
                         "Thin grey lines mark the days conditions change.")
        self.axis_note.setText("Horizontal axis: simulated days after sowing. " + " ".join(notes))

        self.growth_chart.add_line(days, [d.growth_factor for d in self.reference], REFERENCE_COLOUR, 1.5)
        self.growth_chart.add_line(days, [d.growth_factor for d in self.bed], theme.SERIES[0])
        self.health_chart.add_line(days, [d.health_min for d in self.bed], theme.SERIES[1])
        self.health_chart.add_line(days, [d.health_mean for d in self.bed], theme.SERIES[0])

        self._follow_scenario_range(scenario)

        peaks = {name: max(d.stress_mean[name] for d in self.bed) for name in rules.STRESS_NAMES}
        shown = [name for name, peak in sorted(peaks.items(), key=lambda item: -item[1]) if peak > 0.02][:3]
        shown.sort(key=rules.STRESS_NAMES.index)     # a cause keeps its colour as values change
        for index, name in enumerate(shown):
            self.stress_chart.add_line(days, [d.stress_mean[name] for d in self.bed], theme.SERIES[index])
        self.stress_chart.set_title(
            "Stress by cause" if shown else
            "Stress by cause <span style='font-weight:400;color:#52514e'>(none in this scenario)</span>",
            [(stress_text(name), theme.SERIES[index]) for index, name in enumerate(shown)])
        self._day_changed()

    def _day_changed(self) -> None:
        day = self.bed[min(self.day_slider.value(), len(self.bed) - 1)]
        for chart in (self.growth_chart, self.health_chart, self.stress_chart):
            chart.cursor.setValue(day.day)
        dead = f", {day.dead_plants} of 30 plants dead" if day.dead_plants else ""
        self.facts.setText(
            f"<b>Day {day.day}:</b> {day.stage}, growth {day.growth_factor:.2f}. "
            f"Bed health {HEALTH_TEXT.get(day.health_state, day.health_state).lower()} "
            f"({day.health_mean:.2f}){dead}. Main stress: {stress_text(day.dominant_stress)[0].lower()}{stress_text(day.dominant_stress)[1:]}. "
            f"Growing at {day.growth_rate:.0%} of the ideal rate.")
        scenario = self.scenario()
        if scenario.recorded is not None:
            text = f"Conditions on day {day.day}: " + scenario.recorded.explain_day(day.day) + "."
            end = scenario.recovery_day if scenario.recovery_day and scenario.recovery_day > scenario.onset_day else 10**6
            if scenario.differences() and scenario.onset_day <= day.day < end:
                text += " The what-if change replaces the values it sets."
            self.facts.setText(self.facts.text() + "<br><span style='color:#52514e'>"
                               + text + "</span>")
        self._match = closest_state(day, self.libraries)
        if self._match is None:
            self.match_note.setText("No plant library has been exported, so there is no 3D view to show.")
        else:
            self.match_note.setText(self._match.describe())
        self._update_animation_note()

    # ---- animation in the 3D view -----------------------------------------------

    def _range_changed(self) -> None:
        if not self._loading:
            self._range_edited = True
        self._update_animation_note()

    def _follow_scenario_range(self, scenario: Scenario) -> None:
        """Until the person sets the range, animate the period the conditions are changed."""
        if self._range_edited:
            return
        last_day = int(rules.DEFAULT_PARAMETERS.days_to_maturity)
        changed = bool(scenario.differences())
        first = scenario.onset_day if changed else 0
        last = scenario.recovery_day if changed and scenario.recovery_day else last_day
        self._loading = True
        self.from_spin.setValue(min(first, last))
        self.to_spin.setValue(max(first, last))
        self._loading = False

    def animation_range(self) -> tuple[int, int]:
        return tuple(sorted((self.from_spin.value(), self.to_spin.value())))

    def _update_animation_note(self) -> None:
        if self._process is not None:
            return
        first, last = self.animation_range()
        frames = frames_for_days(self.scenario(), self.bed, first, last, self.libraries)
        exact = bool(frames) and all(frame.exact for frame in frames)
        covers = exact and frames[0].day <= first + 1 and frames[-1].day >= last - 1
        if not self.libraries:
            text = "No plant library has been exported, so there is nothing to play."
        elif covers:
            text = (f"Exact 3D frames exist for these conditions: {len(frames)} frames "
                    f"from day {frames[0].day} to day {frames[-1].day}.")
        elif exact:
            text = (f"Exact frames exist for {len(frames)} days in this range (day {frames[0].day} "
                    f"to day {frames[-1].day}). Build exact frames to cover every day.")
        else:
            text = ("No 3D frames have been generated for these conditions, so Play shows the "
                    "closest pre-built views. Build exact frames for a true animation.")
        if self.blender is None:
            text += (" Building needs Blender, which was not found on this computer. Everything "
                     "else works without it.")
            self.build_button.setEnabled(False)
        else:
            days = blender_build.animation_days(first, last)
            self.build_button.setEnabled(True)
            scenario = self.scenario()
            kept = (" These frames are kept and also used by Sensor history's \"View this day "
                    "in the 3D twin\"." if scenario.recorded is not None
                    and not scenario.differences() else "")
            self.build_button.setToolTip(
                f"Runs Blender in the background to generate {len(days)} frames for these exact "
                "conditions. Its window is not opened and the original model is not changed."
                + kept)
        self.animation_note.setText(text)

    def _play_in_3d(self) -> None:
        first, last = self.animation_range()
        frames = frames_for_days(self.scenario(), self.bed, first, last, self.libraries)
        if frames:
            self.play_in_3d.emit(frames)

    def _build_frames(self) -> None:
        if self.blender is None or self._process is not None:
            return
        settings = self.session.settings
        scenario = self.scenario()
        first, last = self.animation_range()
        days = blender_build.animation_days(first, last)
        plain_recording = scenario.recorded is not None and not scenario.differences()
        if plain_recording:            # kept, so Sensor history can show exact views
            blender_build.remove_recorded_library(settings.plant_library)
        else:
            blender_build.remove_old_custom_libraries(settings.plant_library)
        title = ("Custom scenario" if scenario.recorded is None else
                 "Recorded greenhouse with a what-if change" if scenario.differences() else
                 "Recorded greenhouse")
        job_file, _ = blender_build.prepare_job(
            settings, scenario.events(), days, scenario.describe(), title,
            blender_build.RECORDED_FOLDER if plain_recording else None)
        log = settings.project_root / "reports" / "custom_build.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        process = QProcess(self)
        process.setProgram(str(self.blender))
        process.setArguments(blender_build.blender_arguments(settings, job_file))
        process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        process.setStandardOutputFile(str(log))
        process.finished.connect(self._build_finished)
        process.errorOccurred.connect(self._build_failed)
        self._process, self._pending_range = process, (first, last)
        self.build_button.setEnabled(False)
        self.play_button.setEnabled(False)
        self.build_progress.setVisible(True)
        self.animation_note.setText(f"Blender is generating {len(days)} frames in the background. "
                                    "This usually takes 10 to 30 seconds.")
        process.start()

    def _end_build(self) -> None:
        if self._process is not None:
            self._process.deleteLater()
        self._process = None
        self.build_progress.setVisible(False)
        self.libraries, _ = find_libraries(self.session.settings.plant_library)
        self.play_button.setEnabled(bool(self.libraries))
        self.view_button.setEnabled(bool(self.libraries))

    def _build_failed(self, error) -> None:
        if self._process is None:
            return
        self._end_build()
        self._update_animation_note()
        self.animation_note.setText("Blender could not be started. Check the path to blender.exe "
                                    "in config.toml. " + self.animation_note.text())

    def _build_finished(self, exit_code: int, _status=None) -> None:
        if self._process is None:
            return
        scenario = self.scenario()
        self._end_build()
        built = exact_library(scenario, self.libraries)
        if exit_code != 0 or built is None or not built.is_custom:
            self._update_animation_note()
            self.animation_note.setText("The frames could not be generated. Blender's messages are "
                                        "in reports\\custom_build.log.")
            return
        self.libraries_changed.emit()
        self._day_changed()
        self._update_animation_note()
        self._play_in_3d()

    def wait_for_build(self, milliseconds: int = 120000) -> None:
        """Used by tests and on close: let a running build finish."""
        if self._process is not None:
            self._process.waitForFinished(milliseconds)

    def _show_in_3d(self) -> None:
        match: Match | None = self._match
        if match is None:
            return
        day = self.bed[min(self.day_slider.value(), len(self.bed) - 1)]
        self.show_in_3d.emit(match.library.key, match.state.index,
                             f"Sent from Scenarios, simulated day {day.day}. " + match.describe())
