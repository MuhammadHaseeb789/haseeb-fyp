"""Scenario Lab: choose conditions and see what the rules say happens to the bed.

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
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QBoxLayout, QCheckBox, QComboBox, QDoubleSpinBox, QFrame,
                               QGridLayout, QHBoxLayout, QHeaderView, QProgressBar, QPushButton,
                               QScrollArea, QSlider, QSpinBox, QTableView, QTabWidget, QVBoxLayout,
                               QWidget)

from ..simulation import blender_build, rules
from ..simulation.frames import exact_library, frames_for_days
from ..simulation.recorded import RecordedConditions, filled_sentence
from ..simulation.matching import Match, closest_state
from ..simulation.scenario import (DEFAULT_ONSET_DAY, MEASURED_NOTE, PRESETS, VARIABLE_INFO,
                                   VARIABLE_PHRASE, Scenario, recorded_averages, stress_text)
from ..viewer.library import find_libraries
from . import charts
from . import icons, theme
from .history_page import area_brush
from .session import Session
from .table_model import DataFrameModel
from .widgets import Badge, Card, PageHeader, card, card_title, label, page_layout

CUSTOM = "Custom"
NO_CHANGE = "No change"           # shown for the empty preset
BASE_RECORDED = "recorded"
BASE_OPTIMUM = "optimum"
RECORDED_BAND = (47, 107, 58, 26)        # green wash: conditions observed by the rig
PREDICTED_BAND = (28, 92, 171, 24)       # blue wash: after the recording, a predicted typical day
SHORT_UNITS = {"µmol/m²/s": "µmol"}        # shown inside the number boxes; full unit in the tooltip
PRESET_BADGES = {"Optimal": ("ok", "green"), "Drought": ("drop", "orange"),
                 "Waterlogging": ("drop", "blue"), "Heat stress": ("heat", "red"),
                 "Cold stress": ("snow", "cyan"), "Low light": ("sun", "amber"),
                 "pH stress": ("flask", "violet"), "EC stress": ("activity", "teal"),
                 "Combined stress": ("layers", "red"), CUSTOM: ("sparkle", "slate")}
STRESS_COLOURS = ("orange", "red", "violet")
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
    """A titled chart against simulated days, with a day cursor and a legend on the right."""

    def __init__(self, title: str, keys: list[tuple[str, str]]):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        header = QHBoxLayout()
        header.setSpacing(10)
        self.title = label("", "cardTitle", rich=True)
        header.addWidget(self.title)
        header.addStretch(1)
        self.legend = label("", "", rich=True)
        header.addWidget(self.legend)
        layout.addLayout(header)
        self.set_title(title, keys)
        self.plot = charts.Plot()
        self.plot.setMinimumHeight(80)
        self.plot.setMouseEnabled(x=False, y=False)
        self.plot.showGrid(x=False, y=True)
        self.plot.setYRange(-0.08, 1.1, padding=0)
        theme.style_plot(self.plot, left_width=34)
        self.plot.getPlotItem().getAxis("left").setTicks([[(0, "0"), (0.5, "0.5"), (1, "1")]])
        layout.addWidget(self.plot, 1)
        self.cursor = pg.InfiniteLine(angle=90, movable=False)
        self.cursor.setZValue(20)
        self.plot.addItem(self.cursor, ignoreBounds=True)
        self.paint_cursor()
        self._items: list = []

    def paint_cursor(self) -> None:
        colour = theme.qcolor(theme.current().tx)
        colour.setAlphaF(0.6)
        self.cursor.setPen(pg.mkPen(colour, width=1, style=Qt.PenStyle.DashLine))

    def set_title(self, title: str, keys: list[tuple[str, str]]) -> None:
        self.title.setText(title)
        self.legend.setText(theme.legend_html(keys).removeprefix("&nbsp;&nbsp;&nbsp;"))

    def clear(self) -> None:
        for item in self._items:
            self.plot.removeItem(item)
        self._items = []

    def add_line(self, days, values, colour: str, width: float = 2, dashed: bool = False,
                 area: bool = False) -> None:
        pen = pg.mkPen(theme.qcolor(colour), width=width,
                       style=Qt.PenStyle.DashLine if dashed else Qt.PenStyle.SolidLine)
        extra = {"fillLevel": 0.0, "fillBrush": area_brush(colour)} if area else {}
        self._items.append(self.plot.plot(days, values, pen=pen, **extra))

    def add_band(self, start: float, end: float, colour: tuple = RECORDED_BAND) -> None:
        band = pg.LinearRegionItem(values=(start, end), movable=False,
                                   brush=pg.mkBrush(*colour), pen=pg.mkPen(None))
        band.setZValue(-10)
        self.plot.addItem(band, ignoreBounds=True)
        self._items.append(band)

    def add_change(self, start: float, end: float, text: str) -> None:
        """The days a what-if change applies: a light orange wash with a small label."""
        orange = theme.qcolor(theme.current().orange)
        wash = QColor(orange)
        wash.setAlphaF(0.08)
        band = pg.LinearRegionItem(values=(start, end), movable=False, brush=pg.mkBrush(wash),
                                   pen=pg.mkPen(None))
        band.setZValue(-9)
        self.plot.addItem(band, ignoreBounds=True)
        note = pg.TextItem(text, color=orange, anchor=(0, 0))
        font = QFont(theme.FONT_FAMILY)
        font.setPixelSize(10)
        note.setFont(font)
        note.setPos(start, 1.02)
        self.plot.addItem(note, ignoreBounds=True)
        self._items += [band, note]

    def add_marker(self, day: float) -> None:
        colour = theme.qcolor(theme.current().mu2)
        line = pg.InfiniteLine(pos=day, angle=90, movable=False, pen=pg.mkPen(colour, width=1))
        self.plot.addItem(line, ignoreBounds=True)
        self._items.append(line)


class PresetCard(Card):
    """One existing What-if option as a card; clicking it chooses that option."""
    chosen = Signal(str)

    def __init__(self, name: str, title: str, description: str, badge: tuple[str, str]):
        super().__init__()
        self.name = name
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(description)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 9, 12, 9)
        row.setSpacing(10)
        row.addWidget(Badge(*badge, small=True))
        row.addWidget(label(title, "strong"), 1)
        self.button = QPushButton("Try")
        self.button.setStyleSheet("padding: 5px 10px;")
        self.button.clicked.connect(lambda: self.chosen.emit(self.name))
        row.addWidget(self.button)

    def show_selected(self, selected: bool) -> None:
        self.set_selected(selected)
        self.button.setText("Selected" if selected else "Try")
        self.button.setObjectName("primary" if selected else "")
        self.button.style().unpolish(self.button)
        self.button.style().polish(self.button)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.chosen.emit(self.name)
        super().mouseReleaseEvent(event)


def preset_description(name: str) -> str:
    """What an existing What-if option changes, in words, from its values."""
    changes = PRESETS.get(name, {})
    if not changes:
        return "Keep the base conditions for the whole run."
    parts = []
    for key, value in changes.items():
        _, unit, *_ = VARIABLE_INFO[key]
        parts.append(f"{VARIABLE_PHRASE[key]} {value:g}{'' if not unit or unit == '%' else ' '}{unit}")
    return "Set " + ", ".join(parts) + " from the change day."


class ScenarioPage(QWidget):
    show_in_3d = Signal(str, int, str)      # library key, state index, explanation
    play_in_3d = Signal(list)               # frames for an animation
    libraries_changed = Signal()            # a custom library was built
    show_in_twin = Signal(dict)             # a simulated day for the walk-in 3D greenhouse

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

        outer = page_layout(self)
        outer.addWidget(PageHeader(
            "Scenario simulation",
            "Follow the recorded greenhouse or start from ideal conditions, try a change, and see "
            "what the rules say happens to the bed. Nothing here changes the greenhouse, and the "
            "rules are assumptions that have not been checked against it.", ("Simulated",)))

        # The existing What-if options; the cards below choose among them.
        self.preset_box = QComboBox(self)
        for name in PRESETS:
            self.preset_box.addItem(NO_CHANGE if not PRESETS[name] else name, name)
        self.preset_box.addItem(CUSTOM, CUSTOM)
        self.preset_box.currentIndexChanged.connect(self._apply_preset)
        self.preset_box.currentIndexChanged.connect(self._paint_presets)
        self.preset_box.hide()

        self.tabs = QTabWidget()
        simulation = QWidget()
        column = QVBoxLayout(simulation)
        column.setContentsMargins(0, 16, 0, 0)
        column.setSpacing(16)
        column.addWidget(self._build_presets())
        self.body = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.body.setSpacing(16)
        self.controls_card = self._build_controls()
        self.body.addWidget(self.controls_card, 0, Qt.AlignmentFlag.AlignTop)
        self.body.addWidget(self._build_results(), 1)
        column.addLayout(self.body, 1)
        self.tabs.addTab(simulation, "Simulation")
        self.tabs.addTab(self._build_assumptions(), "Assumptions")
        outer.addWidget(self.tabs, 1)

        self._refresh_recorded(choose_default=True)
        self._paint_presets()
        self._paint_icons()
        theme.notifier().changed.connect(self._theme_changed)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        wide = event.size().width() >= 1500
        self.body.setDirection(QBoxLayout.Direction.LeftToRight if wide
                               else QBoxLayout.Direction.TopToBottom)
        self.controls_card.setMaximumWidth(560 if wide else 16777215)

    # ---- construction -------------------------------------------------------

    def _build_presets(self) -> QWidget:
        holder = QWidget()
        grid = QGridLayout(holder)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(12)
        self.preset_cards: dict[str, PresetCard] = {}
        for name in list(PRESETS) + [CUSTOM]:
            if name == CUSTOM:
                title, description = CUSTOM, "Your own values in the From-day column."
            else:
                title = NO_CHANGE if not PRESETS[name] else name
                description = preset_description(name)
            preset = PresetCard(name, title, description, PRESET_BADGES.get(name, ("sparkle", "slate")))
            preset.chosen.connect(self._choose_preset)
            index = len(self.preset_cards)
            grid.addWidget(preset, index // 5, index % 5)
            self.preset_cards[name] = preset
        for column in range(5):
            grid.setColumnStretch(column, 1)
        return holder

    def _choose_preset(self, name: str) -> None:
        if name != CUSTOM:
            self.preset_box.setCurrentIndex(self.preset_box.findData(name))

    def _paint_presets(self) -> None:
        current = self.preset_box.currentData()
        for name, preset in self.preset_cards.items():
            preset.show_selected(name == current)
        self.preset_cards[CUSTOM].setEnabled(current == CUSTOM)

    def _build_controls(self) -> QWidget:
        frame, layout = card((18, 16, 18, 16), 12)
        layout.addLayout(card_title("Conditions", ("flask", "violet")))

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        grid.addWidget(label("Base conditions", "muted"), 0, 0)
        self.base_box = QComboBox()
        self.base_box.addItem("Recorded greenhouse", BASE_RECORDED)
        self.base_box.addItem("Generator optimum", BASE_OPTIMUM)
        self.base_box.setItemData(0, "Each day uses the conditions the rig recorded that day. "
                                     "After the recording ends, a typical recorded day is used "
                                     "(a prediction).", Qt.ToolTipRole)
        self.base_box.setItemData(1, "The ideal values the plant generator was written with.",
                                  Qt.ToolTipRole)
        self.base_box.currentIndexChanged.connect(self._base_changed)
        grid.addWidget(self.base_box, 0, 1)
        self.base_note = label("", "faint", wrap=True)
        grid.addWidget(self.base_note, 1, 1)
        grid.addWidget(label("Conditions change on", "muted"), 2, 0)
        change = QHBoxLayout()
        change.setSpacing(10)
        self.onset_spin = QSpinBox()
        self.onset_spin.setPrefix("day ")
        self.onset_spin.setRange(0, int(rules.DEFAULT_PARAMETERS.days_to_maturity))
        self.onset_spin.setValue(DEFAULT_ONSET_DAY)
        self.onset_spin.setFixedWidth(100)
        self.onset_spin.valueChanged.connect(self._edited)
        change.addWidget(self.onset_spin)
        self.recovery_box = QCheckBox()
        self.recovery_box.toggled.connect(self._edited)
        change.addWidget(self.recovery_box)
        self.recovery_label = label("and return to normal on", "", wrap=True)
        self.recovery_label.setMinimumWidth(104)
        self.recovery_label.setStyleSheet("font-size: 13px;")
        change.addWidget(self.recovery_label)
        self.recovery_spin = QSpinBox()
        self.recovery_spin.setPrefix("day ")
        self.recovery_spin.setRange(1, int(rules.DEFAULT_PARAMETERS.days_to_maturity))
        self.recovery_spin.setValue(38)
        self.recovery_spin.setFixedWidth(96)
        self.recovery_spin.valueChanged.connect(self._edited)
        change.addWidget(self.recovery_spin)
        grid.addLayout(change, 2, 1)
        grid.setColumnMinimumWidth(0, 150)
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)

        values = QGridLayout()
        values.setHorizontalSpacing(12)
        values.setVerticalSpacing(8)
        values.setColumnMinimumWidth(0, 150)
        self.column_heads = []
        for column, text in ((1, "Normal"), (2, "From that day")):
            head = label(text, "strong")
            values.addWidget(head, 0, column)
            self.column_heads.append(head)
        self.normal_spins: dict[str, QDoubleSpinBox] = {}
        self.changed_spins: dict[str, QDoubleSpinBox] = {}
        for row_number, (key, (name, unit, _, low, high)) in enumerate(VARIABLE_INFO.items(), start=1):
            star = f" <span style='color:{theme.current().amber}'>*</span>" if key in MEASURED_NOTE else ""
            caption = label(name + star, "muted", rich=True)
            caption.setToolTip(MEASURED_NOTE.get(key, "Measured by the rig."))
            values.addWidget(caption, row_number, 0)
            for column, store in ((1, self.normal_spins), (2, self.changed_spins)):
                spin = QDoubleSpinBox()
                spin.setRange(low, high)
                spin.setDecimals(1)
                spin.setSingleStep(10.0 if high > 500 else 0.1 if high <= 10 else 1.0)
                if unit:
                    spin.setSuffix(f" {unit}")
                    spin.setToolTip(f"{name} in {unit}")
                spin.valueChanged.connect(self._edited)
                values.addWidget(spin, row_number, column)
                store[key] = spin
        values.setColumnStretch(1, 1)
        values.setColumnStretch(2, 1)
        layout.addLayout(values)

        self.star_note = label("", "faint", wrap=True, rich=True)
        layout.addWidget(self.star_note)
        layout.addStretch(1)
        self.averages_button = QPushButton("  Use recorded averages as normal")
        self.averages_button.setToolTip("Fills air temperature, soil temperature, humidity and "
                                        "daylight PAR from the recorded data.")
        self.averages_button.clicked.connect(self._use_recorded_averages)
        layout.addWidget(self.averages_button)
        self.averages_note = label("", "faint", wrap=True)
        layout.addWidget(self.averages_note)
        frame.setMinimumWidth(520)
        return frame

    def _build_results(self) -> QWidget:
        frame, layout = card((18, 16, 18, 16), 8, shadow=False)
        self.growth_chart = DayChart("", [])
        self.health_chart = DayChart("", [])
        self.stress_chart = DayChart("", [])
        self._title_charts()
        for chart in (self.growth_chart, self.health_chart, self.stress_chart):
            layout.addWidget(chart, 1)
        # What the bands on the charts mean: shown when hovering over a chart.
        self.axis_note = label("", "faint", wrap=True)
        self.axis_note.setVisible(False)
        layout.addWidget(self.axis_note)

        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(label("Day", "muted"))
        self.day_slider = QSlider(Qt.Horizontal)
        self.day_slider.setRange(0, int(rules.DEFAULT_PARAMETERS.days_to_maturity))
        self.day_slider.setValue(30)
        self.day_slider.valueChanged.connect(self._day_changed)
        row.addWidget(self.day_slider, 1)
        self.day_value = label("", "cardTitle")
        self.day_value.setFixedWidth(30)
        self.day_value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.day_value)
        layout.addLayout(row)

        box = QFrame()
        box.setObjectName("inset")
        box_row = QHBoxLayout(box)
        box_row.setContentsMargins(14, 12, 14, 12)
        box_row.setSpacing(12)
        box_row.addWidget(Badge("sprout", "green", small=True), 0, Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(4)
        # Room for the day's summary (up to four lines) and the 3D match (two), so a
        # short window shrinks the charts above instead of overlapping these lines.
        self.facts = label("", "", wrap=True, rich=True)
        self.facts.setMinimumHeight(4 * 18)
        self.facts.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        text.addWidget(self.facts)
        self.match_note = label("", "faint", wrap=True)
        self.match_note.setMinimumHeight(2 * 16)
        self.match_note.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        text.addWidget(self.match_note)
        box_row.addLayout(text, 1)
        self.view_button = QPushButton("  Show this day in 3D")
        self.view_button.clicked.connect(self._show_in_3d)
        self.twin_button = QPushButton("  Show in the 3D twin")
        self.twin_button.setToolTip("Shows this simulated day in the walk-in greenhouse, with the seed yield "
                                    "it leads to and why.")
        self.twin_button.clicked.connect(self._show_in_twin)
        self.view_button.setEnabled(bool(self.libraries))
        buttons = QVBoxLayout()
        buttons.setSpacing(6)
        buttons.addWidget(self.view_button)
        self.twin_button.setObjectName("primary")
        buttons.addWidget(self.twin_button)
        box_row.addLayout(buttons)
        layout.addWidget(box)

        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(label("Animate from day", "muted"))
        last_day = int(rules.DEFAULT_PARAMETERS.days_to_maturity)
        self.from_spin, self.to_spin = QSpinBox(), QSpinBox()
        for spin, value in ((self.from_spin, DEFAULT_ONSET_DAY), (self.to_spin, last_day)):
            spin.setRange(0, last_day)
            spin.setValue(value)
            spin.setFixedWidth(84)
            spin.valueChanged.connect(self._range_changed)
        row.addWidget(self.from_spin)
        row.addWidget(label("to", "muted"))
        row.addWidget(self.to_spin)
        self.play_button = QPushButton("  Play in 3D")
        self.play_button.setObjectName("primary")
        self.play_button.clicked.connect(self._play_in_3d)
        self.play_button.setEnabled(bool(self.libraries))
        row.addWidget(self.play_button)
        self.build_button = QPushButton("Build exact 3D frames")
        self.build_button.clicked.connect(self._build_frames)
        row.addWidget(self.build_button)
        self.build_progress = QProgressBar()
        self.build_progress.setRange(0, 0)
        self.build_progress.setFixedWidth(100)
        self.build_progress.setVisible(False)
        row.addWidget(self.build_progress)
        self.animation_note = label("", "faint", wrap=True)
        self.animation_note.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.animation_note, 1)
        layout.addLayout(row)
        return frame

    def _paint_icons(self) -> None:
        p = theme.current()
        self.averages_button.setIcon(icons.icon("db", p.tx2, size=15))
        self.play_button.setIcon(icons.icon("box", p.on_accent, size=15))
        self.view_button.setIcon(icons.icon("box", p.tx2, size=15))
        self.star_note.setText(
            f"<span style='color:{p.amber}'>*</span> The rig does not measure these in this form: "
            "soil moisture is recorded as uncalibrated counts, and the probe's pH and EC "
            "(µS/cm) are shown on Live Monitoring but not fed into these rules.")

    def _title_charts(self) -> None:
        p = theme.current()
        self.growth_chart.set_title(f"Growth &nbsp;{theme.quiet('0 sown → 1 mature')}",
                                    [("This scenario", p.accent), ("Optimal conditions", p.slate)])
        self.health_chart.set_title(f"Bed health &nbsp;{theme.quiet('1 healthy · 0 dead')}",
                                    [("Average plant", p.green), ("Weakest plant", p.red)])

    def _theme_changed(self) -> None:
        for chart in (self.growth_chart, self.health_chart, self.stress_chart):
            chart.paint_cursor()
        self._title_charts()
        self._paint_icons()
        self._paint_presets()
        self._recalculate()

    def _build_assumptions(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 16, 0, 0)
        frame, layout = card((18, 16, 18, 12), 10, shadow=False)
        layout.addWidget(label("These numbers produce every result on this page. They came with "
                               "the plant generator and are assumptions. Each should be replaced "
                               "by a value from published buckwheat studies or fitted to "
                               "measurements from the bed.", "muted", wrap=True))
        view = QTableView()
        view.setEditTriggers(QTableView.NoEditTriggers)
        view.setSelectionMode(QTableView.NoSelection)
        view.setShowGrid(False)
        view.verticalHeader().setVisible(False)
        view.verticalHeader().setDefaultSectionSize(34)
        view.horizontalHeader().setStretchLastSection(True)
        view.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        view.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self._assumptions_model = DataFrameModel(assumptions_table())
        view.setModel(self._assumptions_model)
        view.resizeColumnsToContents()
        view.setMinimumHeight(34 * len(self._assumptions_model.frame()) + 44)
        layout.addWidget(view, 1)
        outer.addWidget(frame)
        outer.addStretch(1)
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
        self.recovery_label.setText("and return to the recording on" if recording
                                    else "and return to normal on")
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
        self._paint_presets()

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
            stop = (scenario.recovery_day if scenario.recovery_day is not None
                    and scenario.recovery_day > scenario.onset_day else len(self.bed) - 1)
            for chart in charts:
                chart.add_change(scenario.onset_day, stop, f"conditions change · day {scenario.onset_day}")
            notes.append("The orange wash marks the days the what-if change applies.")
        self.axis_note.setText("Horizontal axis: simulated days after sowing. " + " ".join(notes))
        for chart in charts:
            chart.plot.setToolTip(self.axis_note.text())

        p = theme.current()
        self.growth_chart.add_line(days, [d.growth_factor for d in self.reference], p.slate, 1.5,
                                   dashed=True)
        self.growth_chart.add_line(days, [d.growth_factor for d in self.bed], p.accent, 2.2, area=True)
        self.health_chart.add_line(days, [d.health_min for d in self.bed], p.red, 1.8)
        self.health_chart.add_line(days, [d.health_mean for d in self.bed], p.green, 2.2)

        self._follow_scenario_range(scenario)

        peaks = {name: max(d.stress_mean[name] for d in self.bed) for name in rules.STRESS_NAMES}
        shown = [name for name, peak in sorted(peaks.items(), key=lambda item: -item[1]) if peak > 0.02][:3]
        shown.sort(key=rules.STRESS_NAMES.index)     # a cause keeps its colour as values change
        for index, name in enumerate(shown):
            self.stress_chart.add_line(days, [d.stress_mean[name] for d in self.bed],
                                       theme.colour(STRESS_COLOURS[index]))
        note = "0 none · 1 severe" if shown else "none in this scenario"
        self.stress_chart.set_title(
            f"Stress by cause &nbsp;{theme.quiet(note)}",
            [(stress_text(name), theme.colour(STRESS_COLOURS[index])) for index, name in enumerate(shown)])
        self._day_changed()

    def _day_changed(self) -> None:
        day = self.bed[min(self.day_slider.value(), len(self.bed) - 1)]
        for chart in (self.growth_chart, self.health_chart, self.stress_chart):
            chart.cursor.setValue(day.day)
        self.day_value.setText(str(day.day))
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
            self.facts.setText(self.facts.text() + "<br>" + theme.quiet(text))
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
            kept = (" These frames are kept and also used by Growing Conditions' \"View this day "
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

    def twin_result(self) -> dict:
        """The simulated day on the slider, with what the 3D greenhouse needs."""
        day = self.bed[min(self.day_slider.value(), len(self.bed) - 1)]
        flowering = [d.health_mean for d in self.bed if d.day >= 25] or [self.bed[-1].health_mean]
        ref_flowering = [d.health_mean for d in self.reference if d.day >= 25] or [self.reference[-1].health_mean]
        name = self.preset_box.currentData() or "Custom"
        name = NO_CHANGE if name in PRESETS and not PRESETS[name] else name
        return {"title": f"Scenario: {name} · day {day.day}",
                "day": day.day, "growth": day.growth_factor, "health": day.health_mean,
                "stage": day.stage, "stress": stress_text(day.dominant_stress), "dead": day.dead_plants,
                "growth_end": self.bed[-1].growth_factor, "ref_growth_end": self.reference[-1].growth_factor,
                "health_flowering": float(np.mean(flowering)), "ref_health_flowering": float(np.mean(ref_flowering))}

    def _show_in_twin(self) -> None:
        self.show_in_twin.emit(self.twin_result())

    def _show_in_3d(self) -> None:
        match: Match | None = self._match
        if match is None:
            return
        day = self.bed[min(self.day_slider.value(), len(self.bed) - 1)]
        self.show_in_3d.emit(match.library.key, match.state.index,
                             f"Sent from Scenario Lab, simulated day {day.day}. " + match.describe())
