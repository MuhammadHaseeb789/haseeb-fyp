"""Sensor history with a time cursor tied to the photographs.

Each kind of measurement has its own chart with its own scale, stacked on a
shared time axis. Moving over any chart moves the cursor on all of them and
shows the photo and readings for that moment.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import pyqtgraph as pg
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QPushButton, QScrollArea, QSlider, QSplitter, QVBoxLayout,
                               QWidget)

from ..data import photos as photo_tools
from ..data.schema import sensor_by_name
from ..simulation.frames import frame_for_day
from ..simulation.scenario import Scenario
from ..viewer.library import find_libraries
from . import theme
from .photo_view import PhotoView
from .session import Session, to_seconds, with_breaks


@dataclass(frozen=True)
class Panel:
    title: str
    unit: str
    columns: tuple[str, ...]
    names: tuple[str, ...] = ()
    short: str = ""           # text for the show/hide button; the title if empty


PANELS = (
    Panel("Temperature", "°C", ("air_temp", "soil_temp_1", "soil_temp_2"),
          ("Air", "Soil probe 1", "Soil probe 2")),
    Panel("Relative humidity", "% RH", ("humidity",), short="Humidity"),
    Panel("Soil moisture", "raw counts, lower is wetter",
          ("soil_moisture_1", "soil_moisture_2"), ("Probe 1", "Probe 2")),
    Panel("Carbon dioxide", "ppm", ("co2",), short="CO2"),
    Panel("Light (PAR)", "µmol/m²/s", ("par",), short="Light"),
    Panel("Nutrient probe", "mg/kg, one signal reported three ways",
          ("nitrogen", "phosphorus", "potassium"), ("N", "P", "K"), short="Nutrients"),
)

LIGHT_TEXT = {
    photo_tools.LIGHT_DAY: "Daylight",
    photo_tools.LIGHT_NO_PAR: "Lit, no measurable sunlight",
    photo_tools.LIGHT_DARK: "Dark frame",
}
PHOTO_MESSAGES = {
    photo_tools.PHOTO_MISSING: "No photo was saved for this reading.",
    photo_tools.PHOTO_EMPTY: "The photo file for this reading is empty.",
    photo_tools.PHOTO_UNREADABLE: "This photo file could not be opened.",
}


class ChartPanel(QWidget):
    """One titled chart. Emits the time under the pointer."""

    hovered = Signal(float)

    def __init__(self, panel: Panel):
        super().__init__()
        self.panel = panel
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        keys = "".join(
            f'&nbsp;&nbsp;&nbsp;<span style="color:{theme.SERIES[i]}">&#9644;</span> '
            f'<span style="font-weight:400">{name}</span>'
            for i, name in enumerate(panel.names))
        title = QLabel(f'{panel.title} <span style="font-weight:400;color:{theme.SECONDARY}">'
                       f'({panel.unit})</span>{keys}')
        title.setObjectName("chartTitle")
        title.setTextFormat(Qt.RichText)
        layout.addWidget(title)

        self.plot = pg.PlotWidget(axisItems={"bottom": pg.DateAxisItem(utcOffset=0)})
        self.plot.setMinimumHeight(96)
        self.plot.setMenuEnabled(False)
        self.plot.hideButtons()
        self.plot.setMouseEnabled(x=True, y=False)
        self.plot.showGrid(x=False, y=True, alpha=0.5)
        item = self.plot.getPlotItem()
        item.getAxis("left").setWidth(54)
        for name in ("left", "bottom"):
            item.getAxis(name).setPen(pg.mkPen(theme.AXIS))
            item.getAxis(name).setTextPen(pg.mkPen(theme.MUTED))
        item.getViewBox().setAutoVisible(y=True)
        item.enableAutoRange(axis="y")
        item.setClipToView(True)
        item.setDownsampling(auto=True, mode="peak")
        layout.addWidget(self.plot)

        self.curves: list[pg.PlotDataItem] = []
        self._gap_items: list[pg.LinearRegionItem] = []
        self.cursor = pg.InfiniteLine(angle=90, movable=False,
                                      pen=pg.mkPen(theme.ACCENT, width=1.2))
        self.cursor.setZValue(20)
        self.plot.addItem(self.cursor, ignoreBounds=True)
        self.plot.scene().sigMouseMoved.connect(self._mouse_moved)

    def set_data(self, seconds: np.ndarray, frame: pd.DataFrame, gaps: pd.DataFrame,
                 gap_seconds: tuple[np.ndarray, np.ndarray]) -> None:
        for curve in self.curves:
            self.plot.removeItem(curve)
        for item in self._gap_items:
            self.plot.removeItem(item)
        self.curves, self._gap_items = [], []
        for start, end in zip(*gap_seconds):
            region = pg.LinearRegionItem(values=(start, end), movable=False,
                                         brush=pg.mkBrush(*theme.GAP_FILL), pen=pg.mkPen(None))
            region.setZValue(-10)
            self.plot.addItem(region, ignoreBounds=True)
            self._gap_items.append(region)
        for index, column in enumerate(self.panel.columns):
            x, y = with_breaks(seconds, frame[column].to_numpy(dtype="float64"))
            curve = self.plot.plot(x, y, pen=pg.mkPen(theme.SERIES[index], width=2),
                                   connect="finite")
            self.curves.append(curve)

    def show_time_labels(self, visible: bool) -> None:
        axis = self.plot.getPlotItem().getAxis("bottom")
        axis.setStyle(showValues=visible)
        axis.setHeight(None if visible else 8)

    def _mouse_moved(self, position) -> None:
        box = self.plot.getPlotItem().getViewBox()
        if box.sceneBoundingRect().contains(position):
            self.hovered.emit(box.mapSceneToView(position).x())


class HistoryPage(QWidget):
    show_in_3d = Signal(str, int, str)      # library key, state index, explanation

    def __init__(self, session: Session):
        super().__init__()
        self.setObjectName("page")
        self.session = session
        self.index = 0
        self._hide_impossible = True

        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 18, 22, 16)
        outer.setSpacing(10)

        heading = QHBoxLayout()
        title = QLabel("Sensor history")
        title.setObjectName("pageTitle")
        heading.addWidget(title)
        observed = QLabel("Observed")
        observed.setObjectName("chipObserved")
        observed.setToolTip("Everything on this page was recorded by the greenhouse rig.")
        heading.addWidget(observed)
        heading.addStretch(1)
        outer.addLayout(heading)

        outer.addLayout(self._build_filters())

        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._build_charts())
        splitter.addWidget(self._build_side())
        splitter.setStretchFactor(0, 5)
        splitter.setStretchFactor(1, 3)
        splitter.setSizes([820, 480])
        outer.addWidget(splitter, 1)

        self._play = QTimer(self)
        self._play.setInterval(180)
        self._play.timeout.connect(self._play_step)
        for key, step in ((Qt.Key_Left, -1), (Qt.Key_Right, 1)):
            QShortcut(QKeySequence(key), self, activated=lambda s=step: self.step(s))

        self.refresh()

    # ---- construction -------------------------------------------------------

    def _build_filters(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(QLabel("Period"))
        self.period = QComboBox()
        self.period.setMinimumWidth(180)
        self.period.currentIndexChanged.connect(self._period_changed)
        row.addWidget(self.period)
        row.addSpacing(10)
        row.addWidget(QLabel("Charts"))
        self.toggles: list[QPushButton] = []
        for panel in PANELS:
            button = QPushButton(panel.short or panel.title)
            button.setToolTip(f"Show or hide the {panel.title.lower()} chart")
            button.setCheckable(True)
            button.setChecked(True)
            button.toggled.connect(self._layout_panels)
            row.addWidget(button)
            self.toggles.append(button)
        row.addStretch(1)
        self.hide_box = QCheckBox("Hide impossible values")
        self.hide_box.setChecked(True)
        self.hide_box.toggled.connect(self._hide_toggled)
        row.addWidget(self.hide_box)
        return row

    def _build_charts(self) -> QWidget:
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 8)
        layout.setSpacing(6)

        # On a short window the charts scroll instead of being squashed.
        holder = QWidget()
        holder.setObjectName("chartHolder")
        stack = QVBoxLayout(holder)
        stack.setContentsMargins(0, 0, 0, 0)
        stack.setSpacing(6)
        self.panels: list[ChartPanel] = []
        for panel in PANELS:
            chart = ChartPanel(panel)
            chart.hovered.connect(self._hover_time)
            if self.panels:
                chart.plot.setXLink(self.panels[0].plot)
            stack.addWidget(chart, 1)
            self.panels.append(chart)
        scroll = QScrollArea()
        scroll.setObjectName("chartScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(holder)
        layout.addWidget(scroll, 1)

        self.chart_note = QLabel()
        self.chart_note.setObjectName("caption")
        self.chart_note.setWordWrap(True)
        layout.addWidget(self.chart_note)
        return card

    def _build_side(self) -> QWidget:
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 12, 12, 10)
        layout.setSpacing(8)

        self.time_label = QLabel()
        self.time_label.setObjectName("chartTitle")
        layout.addWidget(self.time_label)

        self.photo = PhotoView()
        layout.addWidget(self.photo)

        chips = QHBoxLayout()
        chips.setSpacing(6)
        self.light_chip, self.position_chip = QLabel(), QLabel()
        for chip in (self.light_chip, self.position_chip):
            chip.setObjectName("chip")
            chips.addWidget(chip)
        chips.addStretch(1)
        layout.addLayout(chips)

        controls = QHBoxLayout()
        controls.setSpacing(6)
        self.previous_button = QPushButton("Previous")
        self.previous_button.clicked.connect(lambda: self.step(-1))
        self.play_button = QPushButton("Play")
        self.play_button.setCheckable(True)
        self.play_button.toggled.connect(self._toggle_play)
        self.next_button = QPushButton("Next")
        self.next_button.clicked.connect(lambda: self.step(1))
        self.skip_box = QCheckBox("Daylight photos only")
        self.skip_box.setToolTip("Previous, Next and Play skip readings without a daylight photo.")
        for widget in (self.previous_button, self.play_button, self.next_button, self.skip_box):
            controls.addWidget(widget)
        controls.addStretch(1)
        layout.addLayout(controls)

        self.slider = QSlider(Qt.Horizontal)
        self.slider.valueChanged.connect(self.set_index)
        layout.addWidget(self.slider)

        twin_row = QHBoxLayout()
        twin_row.setSpacing(6)
        self.twin_button = QPushButton("View this day in the 3D twin")
        self.twin_button.setToolTip("Shows the bed as the rules simulate it on this day, grown from "
                                    "the conditions recorded up to that day. It is not measured "
                                    "from the photo.")
        self.twin_button.clicked.connect(self._view_in_twin)
        twin_row.addWidget(self.twin_button)
        simulated = QLabel("Simulated")
        simulated.setObjectName("chipSimulated")
        twin_row.addWidget(simulated)
        twin_row.addStretch(1)
        layout.addLayout(twin_row)
        self.twin_note = QLabel()
        self.twin_note.setObjectName("caption")
        self.twin_note.setWordWrap(True)
        layout.addWidget(self.twin_note)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(3)
        self.value_labels: dict[str, QLabel] = {}
        row = 0
        for panel in PANELS:
            for column in panel.columns:
                sensor = sensor_by_name(column)
                name = QLabel(sensor.label)
                name.setObjectName("caption")
                value = QLabel()
                value.setObjectName("readoutValue")
                value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                unit = QLabel(sensor.unit)
                unit.setObjectName("caption")
                grid.addWidget(name, row, 0)
                grid.addWidget(value, row, 1)
                grid.addWidget(unit, row, 2)
                self.value_labels[column] = value
                row += 1
        grid.setColumnStretch(0, 1)
        layout.addLayout(grid)
        layout.addStretch(1)
        return card

    # ---- data ---------------------------------------------------------------

    def refresh(self) -> None:
        """Redraw everything from the session (after loading or photo analysis)."""
        session = self.session
        readings = session.readings
        frame = session.clean if self._hide_impossible else readings
        gaps = session.result.gaps
        gap_seconds = (to_seconds(gaps["start"]), to_seconds(gaps["end"])) if len(gaps) \
            else (np.array([]), np.array([]))
        for chart in self.panels:
            chart.set_data(session.seconds, frame, gaps, gap_seconds)

        hidden = int((session.result.issues["code"] == "OUT_OF_RANGE").sum())
        note = f"Grey bands are the {len(gaps)} periods when the logger recorded nothing."
        if hidden and self._hide_impossible:
            note += f" {hidden} physically impossible readings are hidden; untick the box to see them."
        self.chart_note.setText(note)

        self.period.blockSignals(True)
        self.period.clear()
        self.period.addItem("All days", None)
        for day in sorted(readings["timestamp"].dt.normalize().unique()):
            self.period.addItem(pd.Timestamp(day).strftime("%d %B %Y"), pd.Timestamp(day))
        self.period.blockSignals(False)

        self.slider.blockSignals(True)
        self.slider.setRange(0, max(len(readings) - 1, 0))
        self.slider.blockSignals(False)
        self._layout_panels()
        self._period_changed()
        self.set_index(min(self.index, len(readings) - 1), force=True)

    def _layout_panels(self) -> None:
        visible = [chart for chart, button in zip(self.panels, self.toggles) if button.isChecked()]
        for chart, button in zip(self.panels, self.toggles):
            chart.setVisible(button.isChecked())
        for chart in visible:
            chart.show_time_labels(chart is visible[-1])

    def _hide_toggled(self, checked: bool) -> None:
        self._hide_impossible = checked
        self.refresh()

    def _period_changed(self) -> None:
        seconds = self.session.seconds
        if len(seconds) == 0:
            return
        day = self.period.currentData()
        if day is None:
            low, high = seconds[0], seconds[-1]
        else:
            low = (day - pd.Timestamp("1970-01-01")) / pd.Timedelta(seconds=1)
            high = low + 86400
        pad = (high - low) * 0.01
        self.panels[0].plot.setXRange(low - pad, high + pad, padding=0)

    # ---- the time cursor ------------------------------------------------------

    def _hover_time(self, seconds: float) -> None:
        times = self.session.seconds
        if len(times) == 0:
            return
        index = int(np.clip(np.searchsorted(times, seconds), 1, len(times) - 1))
        if seconds - times[index - 1] < times[index] - seconds:
            index -= 1
        self.set_index(index)

    def set_index(self, index: int, force: bool = False) -> None:
        readings = self.session.readings
        if len(readings) == 0 or (index == self.index and not force):
            return
        self.index = int(np.clip(index, 0, len(readings) - 1))
        moment = self.session.seconds[self.index]
        for chart in self.panels:
            chart.cursor.setValue(moment)
        self.slider.blockSignals(True)
        self.slider.setValue(self.index)
        self.slider.blockSignals(False)

        row = readings.iloc[self.index]
        clean = self.session.clean.iloc[self.index]
        text = row["timestamp"].strftime("%A %d %B %Y, %H:%M:%S")
        age = self.session.days_after_sowing(row["timestamp"])
        if age is not None:
            text += f"  (day {age} after sowing)"
        self.time_label.setText(text)
        recorded, reason = self.session.recorded_conditions()
        self.twin_button.setEnabled(recorded is not None and age is not None and age >= 0)
        self.twin_note.setText(reason if recorded is None else
                               "" if age is not None and age >= 0 else
                               "This reading is before the sowing date.")
        for column, label in self.value_labels.items():
            value = row[column]
            if pd.isna(value):
                label.setText("not recorded")
            elif pd.isna(clean[column]):
                label.setText(f"{value:,.0f} (impossible)")
            else:
                label.setText(f"{value:,.2f}".rstrip("0").rstrip("."))
        self._show_photo(self.session.photos.iloc[self.index])

    def twin_view(self):
        """(library key, state index, explanation) for the cursor's day, or None."""
        recorded, _ = self.session.recorded_conditions()
        moment = self.session.readings["timestamp"].iloc[self.index]
        age = self.session.days_after_sowing(moment)
        if recorded is None or age is None or age < 0:
            return None
        scenario = Scenario.following(recorded)
        bed = scenario.run()
        day = bed[min(age, len(bed) - 1)]
        libraries, _ = find_libraries(self.session.settings.plant_library)
        frame = frame_for_day(scenario, bed, day.day, libraries)
        if frame is None:
            return None
        older = f" The rules end at maturity, day {day.day}." if age > day.day else ""
        note = (f"Sent from Sensor history, {moment:%d %B} (day {age} after sowing). Simulated by "
                f"the rules from the greenhouse conditions recorded up to that day: {day.stage}, "
                f"growth {day.growth_factor:.2f}, bed health {day.health_mean:.2f}. Not measured "
                f"from the photo.{older} "
                + frame.note.removeprefix(f"Simulated day {day.day}. ")
                + ("" if frame.exact else
                   " For an exact view, open Scenarios with Recorded greenhouse and No change, "
                   "and choose Build exact 3D frames (needs Blender, once)."))
        return frame.library_key, frame.state_index, note

    def _view_in_twin(self) -> None:
        view = self.twin_view()
        if view is None:
            self.twin_note.setText("No plant library has been exported, so there is no 3D view to show.")
            return
        self.show_in_3d.emit(*view)

    def _show_photo(self, photo: pd.Series) -> None:
        status = photo["photo_status"]
        if status == photo_tools.PHOTO_OK:
            self.photo.show_photo(photo["path"])
        else:
            self.photo.show_message(PHOTO_MESSAGES.get(status, "No photo."))
        light = photo["light"]
        if status != photo_tools.PHOTO_OK:
            self.light_chip.setText("No photo")
        elif pd.isna(light):
            self.light_chip.setText("Photo not measured yet")
        else:
            self.light_chip.setText(LIGHT_TEXT.get(light, str(light)))
        position = photo["position_id"]
        if pd.isna(position):
            self.position_chip.setVisible(False)
        else:
            self.position_chip.setVisible(True)
            if int(position) == 0:
                self.position_chip.setText("Camera being moved")
            else:
                labels = self.session.positions.set_index("position_id")["label"]
                label = labels.get(int(position), "")
                self.position_chip.setText(f"Camera position {int(position)}"
                                           + (f": {label}" if label else ""))

    def step(self, direction: int) -> None:
        photos = self.session.photos
        index = self.index + direction
        if self.skip_box.isChecked():
            daylight = (photos["light"] == photo_tools.LIGHT_DAY).to_numpy()
            while 0 <= index < len(photos) and not daylight[index]:
                index += direction
        if 0 <= index < len(photos):
            self.set_index(index)
        elif self._play.isActive():
            self.play_button.setChecked(False)

    def _toggle_play(self, playing: bool) -> None:
        self.play_button.setText("Pause" if playing else "Play")
        if playing:
            self._play.start()
        else:
            self._play.stop()

    def _play_step(self) -> None:
        self.step(1)
