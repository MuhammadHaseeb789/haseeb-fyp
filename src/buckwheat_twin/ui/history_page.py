"""Growing Conditions: how the greenhouse environment changed over the recording.

Choose the measurements and the period. Each kind of measurement has its own
chart with its own scale, stacked on a shared time axis, and grey bands mark
the times the logger recorded nothing (lines are never drawn across them).
Hovering over a chart shows the exact recorded values at that moment and
moves the time cursor on every chart, the photo, and the values beside it.
A table summarises each measurement over the chosen period.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import pyqtgraph as pg
from PySide6.QtCore import QDate, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QGradient, QKeySequence, QLinearGradient, QShortcut
from PySide6.QtWidgets import (QBoxLayout, QCheckBox, QComboBox, QDateEdit, QFrame, QGridLayout,
                               QHBoxLayout, QHeaderView, QLabel, QPushButton, QSlider, QTableView,
                               QVBoxLayout, QWidget)

from ..data import photos as photo_tools
from ..data.schema import EXPECTED_INTERVAL_SECONDS, sensor_by_name
from . import charts
from . import icons, theme
from .photo_view import PhotoView
from .session import Session, to_seconds, with_breaks
from .table_model import DataFrameModel
from .widgets import (Badge, BarDelegate, PageHeader, Segmented, card, card_title, chip, label,
                      page_layout)


@dataclass(frozen=True)
class Panel:
    title: str
    unit: str
    columns: tuple[str, ...]
    names: tuple[str, ...] = ()
    short: str = ""           # text for the show/hide button; the title if empty
    badge: tuple[str, str] = ("thermo", "teal")
    series: tuple[str, ...] = ("blue", "orange", "emerald")   # theme colour per column


PANELS = (
    Panel("Temperature", "°C", ("air_temp", "soil_temp_1", "soil_temp_2"),
          ("Air", "Soil probe 1", "Soil probe 2"), badge=("thermo", "teal")),
    Panel("Relative humidity", "% RH", ("humidity",), short="Humidity", badge=("drop", "blue"),
          series=("blue2",)),
    Panel("Soil moisture", "raw counts, lower is wetter",
          ("soil_moisture_1", "soil_moisture_2"), ("Probe 1", "Probe 2"), badge=("drop", "blue2"),
          series=("blue2", "cyan")),
    Panel("Carbon dioxide", "ppm", ("co2",), short="CO₂", badge=("cloud", "cyan"), series=("cyan",)),
    Panel("Light (PAR)", "µmol/m²/s", ("par",), short="Light", badge=("sun", "amber"),
          series=("teal",)),
    Panel("Nutrient probe", "mg/kg, one signal reported three ways",
          ("nitrogen", "phosphorus", "potassium"), ("N", "P", "K"), short="Nutrients",
          badge=("N", "green"), series=("teal", "blue", "slate")),
)
DEFAULT_VISIBLE = {"Temperature", "Relative humidity"}     # the others are a click away
TILES = (("air_temp", "Air temperature", "°C"), ("soil_temp_1", "Soil temp 1", "°C"),
         ("soil_temp_2", "Soil temp 2", "°C"), ("humidity", "Humidity", "% RH"),
         ("soil_moisture_1", "Soil moisture 1", "counts"), ("soil_moisture_2", "Soil moisture 2", "counts"),
         ("co2", "Carbon dioxide", "ppm"), ("par", "Light (PAR)", "µmol"),
         ("nitrogen", "Nitrogen (est.)", "mg/kg"), ("phosphorus", "Phosphorus (est.)", "mg/kg"),
         ("potassium", "Potassium (est.)", "mg/kg"), ("ph", "Soil pH", ""),
         ("ec", "Soil EC", "µS/cm"))

LIGHT_TEXT = {
    photo_tools.LIGHT_DAY: "Daylight",
    photo_tools.LIGHT_NO_PAR: "Lit, no measurable sunlight",
    photo_tools.LIGHT_DARK: "Camera view",
}
PHOTO_MESSAGES = {
    photo_tools.PHOTO_MISSING: "No photo was saved for this reading.",
    photo_tools.PHOTO_EMPTY: "The photo file for this reading is empty.",
    photo_tools.PHOTO_UNREADABLE: "This photo file could not be opened.",
    photo_tools.PHOTO_IN_CLOUD: "This photo is in the cloud copy but has not been downloaded. "
                                "Set [cloud] photos = \"all\" in config.toml to download every photo.",
}
EPOCH = pd.Timestamp("1970-01-01")
WHOLE, LAST_DAY, LAST_3_DAYS, CUSTOM = "whole", "last_day", "last_3_days", "custom"
QUICK = ((LAST_DAY, "1 d", None), (LAST_3_DAYS, "3 d", None), (WHOLE, "All", None))
WIDE = 1500


def number(value: float) -> str:
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def area_brush(colour: str) -> QBrush:
    """A fill that fades from the series colour (22 %) to nothing, top to bottom."""
    gradient = QLinearGradient(0, 0, 0, 1)
    gradient.setCoordinateMode(QGradient.CoordinateMode.ObjectMode)
    top, bottom = theme.qcolor(colour), theme.qcolor(colour)
    top.setAlphaF(0.22)
    bottom.setAlphaF(0.0)
    gradient.setColorAt(0, top)
    gradient.setColorAt(1, bottom)
    return QBrush(gradient)


class ChartPanel(QWidget):
    """One titled chart. Emits the time under the pointer and shows a tooltip card."""

    hovered = Signal(float, object)        # seconds, the panel

    def __init__(self, panel: Panel, height: int = 130):
        super().__init__()
        self.panel = panel
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.header = QHBoxLayout()
        self.header.setSpacing(10)
        self.badge = Badge(*panel.badge, small=True)
        self.header.addWidget(self.badge)
        self.title = label(panel.title, "cardTitle")
        self.header.addWidget(self.title)
        self.unit = label(panel.unit, "cardTitleNote")
        self.header.addWidget(self.unit)
        self.header.addStretch(1)
        self.legend = label("", "", rich=True)
        self.header.addWidget(self.legend)
        layout.addLayout(self.header)

        self.plot = charts.Plot(axisItems={"bottom": pg.DateAxisItem(utcOffset=0)})
        self.plot.setMinimumHeight(height)
        self.plot.setMouseEnabled(x=True, y=False)
        self.plot.showGrid(x=False, y=True)
        theme.style_plot(self.plot, left_width=40)
        item = self.plot.getPlotItem()
        item.getViewBox().setAutoVisible(y=True)
        item.enableAutoRange(axis="y")
        item.setClipToView(True)
        item.setDownsampling(auto=True, mode="peak")
        layout.addWidget(self.plot, 1)

        self.curves: list[pg.PlotDataItem] = []
        self._gap_items: list[pg.LinearRegionItem] = []
        self.cursor = pg.InfiniteLine(angle=90, movable=False)
        self.cursor.setZValue(20)
        self.plot.addItem(self.cursor, ignoreBounds=True)
        self.tip = pg.TextItem(anchor=(0, 0))
        self.tip.setZValue(30)
        self.tip.setVisible(False)
        self.plot.addItem(self.tip, ignoreBounds=True)
        self.plot.scene().sigMouseMoved.connect(self._mouse_moved)
        self.paint()

    def paint(self) -> None:
        p = theme.current()
        keys = [(name, theme.colour(self.panel.series[i])) for i, name in enumerate(self.panel.names)]
        self.legend.setText(theme.legend_html(keys))
        cursor = theme.qcolor(p.tx)
        cursor.setAlphaF(0.6)
        self.cursor.setPen(pg.mkPen(cursor, width=1, style=Qt.PenStyle.DashLine))
        self.tip.fill = pg.mkBrush(theme.qcolor(p.tip))
        self.tip.border = pg.mkPen(theme.qcolor(p.line2))
        self.tip.setColor(theme.qcolor(p.tx))

    def set_data(self, seconds: np.ndarray, frame: pd.DataFrame,
                 gap_seconds: tuple[np.ndarray, np.ndarray]) -> None:
        for curve in self.curves:
            self.plot.removeItem(curve)
        for item in self._gap_items:
            self.plot.removeItem(item)
        self.curves, self._gap_items = [], []
        band = theme.qcolor(theme.current().mu2)
        band.setAlphaF(0.13)
        for start, end in zip(*gap_seconds):
            region = pg.LinearRegionItem(values=(start, end), movable=False,
                                         brush=pg.mkBrush(band), pen=pg.mkPen(None))
            region.setZValue(-10)
            self.plot.addItem(region, ignoreBounds=True)
            self._gap_items.append(region)
        # The main series (first column) is drawn last, on top, with a fading area under it.
        for index in reversed(range(len(self.panel.columns))):
            column = self.panel.columns[index]
            colour = theme.colour(self.panel.series[index])
            x, y = with_breaks(seconds, frame[column].to_numpy(dtype="float64"))
            main = index == 0
            arguments = {}
            if main and np.isfinite(y).any():
                arguments = {"fillLevel": float(np.nanmin(y)), "fillBrush": area_brush(colour)}
            # a season of 5-minute readings is ~15,000 points: drawn without anti-aliasing
            # it paints about ten times faster and looks the same at this density
            curve = self.plot.plot(x, y, pen=pg.mkPen(theme.qcolor(colour), width=2 if main else 1.6),
                                   connect="finite", antialias=len(x) < 3000, **arguments)
            self.curves.insert(0, curve)

    def show_time_labels(self, visible: bool) -> None:
        axis = self.plot.getPlotItem().getAxis("bottom")
        axis.setStyle(showValues=visible)
        axis.setHeight(None if visible else 4)

    def show_tip(self, seconds: float, html: str) -> None:
        box = self.plot.getPlotItem().getViewBox()
        (left, right), (_, top) = box.viewRange()
        self.tip.setHtml(html)
        self.tip.setAnchor((1, 0) if seconds > left + (right - left) * 0.6 else (0, 0))
        self.tip.setPos(seconds, top)
        self.tip.setVisible(True)

    def hide_tip(self) -> None:
        self.tip.setVisible(False)

    def _mouse_moved(self, position) -> None:
        box = self.plot.getPlotItem().getViewBox()
        if box.sceneBoundingRect().contains(position):
            self.hovered.emit(box.mapSceneToView(position).x(), self)
        else:
            self.hide_tip()


class ValueTile(QFrame):
    """A small inset tile: badge, name, value and unit."""

    def __init__(self, column: str, name: str, unit: str):
        super().__init__()
        self.setObjectName("inset")
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 8, 10, 8)
        row.setSpacing(8)
        row.addWidget(Badge(theme.METRIC_ICON[column], theme.METRIC_COLOUR[column], size=24))
        text = QVBoxLayout()
        text.setSpacing(0)
        text.addWidget(label(name, "tileName"))
        value_row = QHBoxLayout()
        value_row.setSpacing(4)
        self.value = label("", "tileValue")
        value_row.addWidget(self.value)
        value_row.addWidget(label(unit, "tileName"), 0, Qt.AlignmentFlag.AlignBottom)
        value_row.addStretch(1)
        text.addLayout(value_row)
        row.addLayout(text, 1)


class HistoryPage(QWidget):
    show_day = Signal(object)               # a day to show in the 3D greenhouse

    def __init__(self, session: Session):
        super().__init__()
        self.setObjectName("page")
        self.session = session
        self.index = 0
        self._hide_impossible = True
        self._range: tuple[float, float] | None = None

        outer = page_layout(self)
        outer.addWidget(PageHeader(
            "Growing Conditions",
            "How the greenhouse environment changed over the recording. Hover over a chart to read "
            "the values and see the photo taken at that moment.", ("Observed",)))
        outer.addWidget(self._build_filters())

        body = QHBoxLayout()
        body.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(16)
        left.addWidget(self._build_charts(), 1)
        left.addWidget(self._build_statistics())
        body.addLayout(left, 1)
        side = self._build_side()
        side.setFixedWidth(420)
        body.addWidget(side)
        outer.addLayout(body, 1)

        self._play = QTimer(self)
        self._play.setInterval(180)
        self._play.timeout.connect(self._play_step)
        for key, step in ((Qt.Key_Left, -1), (Qt.Key_Right, 1)):
            QShortcut(QKeySequence(key), self, activated=lambda s=step: self.step(s))
        theme.notifier().changed.connect(self._theme_changed)

        self.refresh()

    # ---- construction -------------------------------------------------------

    def _build_filters(self) -> QWidget:
        frame, column = card((16, 12, 16, 12), 10)
        self.filter_row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.filter_row.setSpacing(12)
        column.addLayout(self.filter_row)
        dates = QHBoxLayout()
        dates.setSpacing(12)
        dates.addWidget(label("Period", "muted"))
        self.period = QComboBox()
        self.period.setMinimumWidth(190)
        self.period.currentIndexChanged.connect(self._period_changed)
        dates.addWidget(self.period)
        self.from_edit, self.to_edit = QDateEdit(), QDateEdit()
        for edit, text in ((self.from_edit, "from"), (self.to_edit, "to")):
            dates.addWidget(label(text, "muted"))
            edit.setCalendarPopup(True)
            edit.setDisplayFormat("d MMM yyyy")
            edit.setMinimumWidth(140)
            edit.dateChanged.connect(self._dates_edited)
            dates.addWidget(edit)
        dates.addStretch(1)
        self.filter_row.addLayout(dates)
        self.separator = QFrame()
        self.separator.setFixedSize(1, 28)
        self.separator.setObjectName("inset")
        self.filter_row.addWidget(self.separator)
        chips = QHBoxLayout()
        chips.setSpacing(8)
        chips.addWidget(label("Measurements", "muted"))
        self.toggles: list[QPushButton] = []
        for panel in PANELS:
            button = QPushButton(" " + (panel.short or panel.title))
            button.setObjectName("toggleChip")
            button.setToolTip(f"Show or hide the {panel.title.lower()} chart")
            button.setCheckable(True)
            button.setChecked(panel.title in DEFAULT_VISIBLE)
            button.toggled.connect(self._layout_panels)
            chips.addWidget(button)
            self.toggles.append(button)
        chips.addStretch(1)
        self.hide_box = QCheckBox("Hide impossible values")
        self.hide_box.setToolTip("Readings outside what the instrument can measure are kept in "
                                 "the files but left out of the charts and the summary.")
        self.hide_box.setChecked(True)
        self.hide_box.toggled.connect(self._hide_toggled)
        chips.addWidget(self.hide_box)
        self.filter_row.addLayout(chips, 1)
        return frame

    def _build_charts(self) -> QWidget:
        frame, layout = card((18, 16, 18, 12), 8, shadow=False)
        self.panels: list[ChartPanel] = []
        for number_, panel in enumerate(PANELS):
            chart = ChartPanel(panel, 110 if number_ == 0 else 70)
            chart.hovered.connect(self._hover_time)
            if self.panels:
                chart.plot.setXLink(self.panels[0].plot)
            layout.addWidget(chart, 3 if number_ == 0 else 2)
            self.panels.append(chart)
        self.quick = Segmented(list(QUICK), WHOLE)
        self.quick.setToolTip("The last day or three days of the recording, or all of it.")
        self.quick.chosen.connect(lambda key: self.period.setCurrentIndex(self.period.findData(key)))
        self.panels[0].header.addWidget(self.quick)
        self.empty_note = label("Choose at least one measurement above to draw it.",
                                "emptyState", wrap=True)
        self.empty_note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.empty_note)
        note = QHBoxLayout()
        note.setSpacing(8)
        self.band_key = QFrame()
        self.band_key.setFixedSize(12, 12)
        note.addWidget(self.band_key)
        self.chart_note = label("", "faint", wrap=True)
        note.addWidget(self.chart_note, 1)
        layout.addLayout(note)
        return frame

    def _build_statistics(self) -> QWidget:
        frame, layout = card((18, 14, 18, 8), 6, shadow=False)
        self.stats_heading = card_title("Summary")
        self.stats_title = label("", "cardTitleNote")
        self.stats_heading.insertWidget(1, self.stats_title)
        self.stats_heading.itemAt(0).widget().setToolTip("Availability = share of five-minute slots with a "
                                                         "recorded value")
        layout.addLayout(self.stats_heading)
        self.stats_table = QTableView()
        self.stats_table.setEditTriggers(QTableView.NoEditTriggers)
        self.stats_table.setSelectionMode(QTableView.NoSelection)
        self.stats_table.setShowGrid(False)
        self.stats_table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.stats_table.verticalHeader().setVisible(False)
        self.stats_table.verticalHeader().setDefaultSectionSize(32)
        self.stats_table.setMinimumHeight(32 * 3 + 36)
        self.stats_table.setMinimumWidth(420)
        header = self.stats_table.horizontalHeader()
        header.setStretchLastSection(True)
        header.setSectionResizeMode(QHeaderView.Stretch)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.stats_table.setItemDelegateForColumn(6, BarDelegate("teal", self.stats_table))
        layout.addWidget(self.stats_table, 1)
        return frame

    def _build_side(self) -> QWidget:
        frame, layout = card((18, 16, 18, 14), 12)
        layout.addLayout(card_title("Moment", ("camera", "violet")))
        self.time_label = label("", "strong", wrap=True, rich=True)
        layout.addWidget(self.time_label)

        self.photo = PhotoView()
        self.photo.setMinimumHeight(170)
        overlay = QVBoxLayout(self.photo)
        overlay.setContentsMargins(10, 10, 10, 10)
        overlay.addStretch(1)
        chips = QHBoxLayout()
        chips.setSpacing(6)
        self.light_chip, self.position_chip = QLabel(), QLabel()
        for widget in (self.light_chip, self.position_chip):
            widget.setObjectName("photoChip")
            chips.addWidget(widget)
        chips.addStretch(1)
        overlay.addLayout(chips)
        layout.addWidget(self.photo)

        controls = QHBoxLayout()
        controls.setSpacing(8)
        self.previous_button = QPushButton("")
        self.previous_button.setToolTip("Previous reading (←)")
        self.previous_button.setFixedWidth(44)
        self.previous_button.clicked.connect(lambda: self.step(-1))
        self.play_button = QPushButton("  Play")
        self.play_button.setObjectName("primary")
        self.play_button.setCheckable(True)
        self.play_button.toggled.connect(self._toggle_play)
        self.next_button = QPushButton("")
        self.next_button.setToolTip("Next reading (→)")
        self.next_button.setFixedWidth(44)
        self.next_button.clicked.connect(lambda: self.step(1))
        for widget in (self.previous_button, self.play_button, self.next_button):
            controls.addWidget(widget)
        controls.addStretch(1)
        self.skip_box = QCheckBox("Daylight only")
        self.skip_box.setToolTip("Previous, Next and Play skip readings without a daylight photo.")
        controls.addWidget(self.skip_box)
        layout.addLayout(controls)

        self.slider = QSlider(Qt.Horizontal)
        self.slider.valueChanged.connect(self.set_index)
        layout.addWidget(self.slider)

        grid = QGridLayout()
        grid.setSpacing(8)
        self.value_labels: dict[str, QLabel] = {}
        for number_, (column_name, name, unit) in enumerate(TILES):
            tile = ValueTile(column_name, name, unit)
            grid.addWidget(tile, number_ // 2, number_ % 2)
            self.value_labels[column_name] = tile.value
        for index in range(2):
            grid.setColumnStretch(index, 1)
        layout.addLayout(grid)
        layout.addStretch(1)

        twin_row = QHBoxLayout()
        twin_row.setSpacing(10)
        self.twin_button = QPushButton("  View this day in the 3D twin")
        self.twin_button.setToolTip("Opens the walk-in 3D greenhouse with the plants as they were on this day.")
        self.twin_button.clicked.connect(self._view_in_twin)
        twin_row.addWidget(self.twin_button, 1)
        layout.addLayout(twin_row)
        self.twin_note = label("", "faint", wrap=True)
        layout.addWidget(self.twin_note)
        self._paint_icons()
        for button in self.toggles:
            button.toggled.connect(self._paint_icons)
        return frame

    def _paint_icons(self) -> None:
        p = theme.current()
        self.twin_button.setIcon(icons.icon("box", p.tx2, size=15))
        self.previous_button.setIcon(icons.icon("left", p.tx2, size=15))
        self.next_button.setIcon(icons.icon("right", p.tx2, size=15))
        self.play_button.setIcon(icons.icon("pause" if self.play_button.isChecked() else "play",
                                            p.on_accent, size=13))
        for button in self.toggles:
            button.setIcon(icons.icon("ok", p.accent2 if button.isChecked() else p.mu, size=13,
                                      width=2.4))
        self.band_key.setStyleSheet(f"background: {theme.tint(p.mu2, .3)}; border-radius: 3px;")

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        holder = self.parentWidget().parentWidget() if self.parentWidget() is not None else None
        room = holder.viewport().width() if hasattr(holder, "viewport") else event.size().width()
        wide = min(room, event.size().width()) >= WIDE
        self.filter_row.setDirection(QBoxLayout.Direction.LeftToRight if wide
                                     else QBoxLayout.Direction.TopToBottom)
        self.separator.setVisible(wide)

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
            chart.set_data(session.seconds, frame, gap_seconds)

        hidden = int((session.result.issues["code"] == "OUT_OF_RANGE").sum())
        note = (f"Grey bands: the {len(gaps)} periods when the logger recorded nothing; lines are "
                f"not drawn across them. Drag to move along time, scroll to zoom.")
        if hidden and self._hide_impossible:
            note += f" {hidden} physically impossible readings are hidden."
        self.chart_note.setText(note)

        self._fill_periods()
        self.slider.blockSignals(True)
        self.slider.setRange(0, max(len(readings) - 1, 0))
        self.slider.blockSignals(False)
        self._layout_panels()
        self._period_changed()
        self.set_index(min(self.index, len(readings) - 1), force=True)

    def _fill_periods(self) -> None:
        readings = self.session.readings
        current = self.period.currentData()
        self.period.blockSignals(True)
        self.period.clear()
        self.period.addItem("Whole recording", WHOLE)
        self.period.addItem("Last 24 hours recorded", LAST_DAY)
        self.period.addItem("Last 3 days recorded", LAST_3_DAYS)
        for day in sorted(readings["timestamp"].dt.normalize().unique()):
            self.period.addItem(pd.Timestamp(day).strftime("%A %d %B %Y"), pd.Timestamp(day))
        self.period.addItem("Custom range", CUSTOM)
        found = self.period.findData(current) if current is not None else -1
        self.period.setCurrentIndex(max(found, 0))
        self.period.blockSignals(False)
        if len(readings):
            first, last = readings["timestamp"].min(), readings["timestamp"].max()
            for edit in (self.from_edit, self.to_edit):
                edit.blockSignals(True)
                edit.setDateRange(QDate(first.year, first.month, first.day),
                                  QDate(last.year, last.month, last.day))
                edit.blockSignals(False)

    def _layout_panels(self) -> None:
        visible = [chart for chart, button in zip(self.panels, self.toggles) if button.isChecked()]
        for chart, button in zip(self.panels, self.toggles):
            chart.setVisible(button.isChecked())
        for chart in visible:
            chart.show_time_labels(True)
        self.empty_note.setVisible(not visible)
        self._fill_statistics()

    def _hide_toggled(self, checked: bool) -> None:
        self._hide_impossible = checked
        self.refresh()

    # ---- the period ---------------------------------------------------------

    def _period_changed(self) -> None:
        seconds = self.session.seconds
        if len(seconds) == 0:
            return
        choice = self.period.currentData()
        self.quick.set_current(choice if choice in (WHOLE, LAST_DAY, LAST_3_DAYS) else None)
        first, last = seconds[0], seconds[-1]
        if choice == CUSTOM:
            self._dates_edited()
            return
        if choice == WHOLE or choice is None:
            low, high = first, last
        elif choice == LAST_DAY:
            low, high = max(first, last - 86400), last
        elif choice == LAST_3_DAYS:
            low, high = max(first, last - 3 * 86400), last
        else:
            low = (choice - EPOCH) / pd.Timedelta(seconds=1)
            high = low + 86400
        self._set_dates(low, high)
        self._apply_range(low, high)

    def _set_dates(self, low: float, high: float) -> None:
        for edit, moment in ((self.from_edit, low), (self.to_edit, high - 1)):
            stamp = EPOCH + pd.Timedelta(seconds=moment)
            edit.blockSignals(True)
            edit.setDate(QDate(stamp.year, stamp.month, stamp.day))
            edit.blockSignals(False)

    def _dates_edited(self) -> None:
        start, end = self.from_edit.date(), self.to_edit.date()
        if end < start:
            end = start
            self.to_edit.blockSignals(True)
            self.to_edit.setDate(start)
            self.to_edit.blockSignals(False)
        low = (pd.Timestamp(start.year(), start.month(), start.day()) - EPOCH) / pd.Timedelta(seconds=1)
        high = (pd.Timestamp(end.year(), end.month(), end.day()) + pd.Timedelta(days=1)
                - EPOCH) / pd.Timedelta(seconds=1)
        custom = self.period.findData(CUSTOM)
        if self.period.currentIndex() != custom:
            self.period.blockSignals(True)
            self.period.setCurrentIndex(custom)
            self.period.blockSignals(False)
            self.quick.set_current(None)
        seconds = self.session.seconds
        if len(seconds):
            low, high = max(low, seconds[0]), min(high, seconds[-1])
        self._apply_range(low, high)

    def _apply_range(self, low: float, high: float) -> None:
        self._range = (low, high)
        pad = max((high - low) * 0.01, 60)
        self.panels[0].plot.setXRange(low - pad, high + pad, padding=0)
        self._fill_statistics()

    def _fill_statistics(self) -> None:
        if not hasattr(self, "stats_table") or self._range is None:
            return
        low, high = self._range
        frame = self.session.clean if self._hide_impossible else self.session.readings
        inside = (self.session.seconds >= low) & (self.session.seconds <= high)
        part = frame.loc[inside]
        slots = max(int(round((high - low) / EXPECTED_INTERVAL_SECONDS)) + 1, 1)
        rows = []
        for panel, button in zip(PANELS, self.toggles):
            if not button.isChecked():
                continue
            for column in panel.columns:
                sensor = sensor_by_name(column)
                values = part[column].dropna()
                rows.append({
                    "measurement": sensor.label, "unit": sensor.unit,
                    "minimum": number(values.min()) if len(values) else "–",
                    "average": number(values.mean()) if len(values) else "–",
                    "maximum": number(values.max()) if len(values) else "–",
                    "readings": f"{len(values):,}",
                    "availability": f"{min(len(values) / slots, 1):.0%}"})
        table = pd.DataFrame(rows, columns=["measurement", "unit", "minimum", "average",
                                            "maximum", "readings", "availability"])
        self._stats_model = DataFrameModel(table, {
            "measurement": "Measurement", "unit": "Unit", "minimum": "Minimum",
            "average": "Average", "maximum": "Maximum", "readings": "Readings",
            "availability": "Availability"})
        self.stats_table.setModel(self._stats_model)
        # one row per shown measurement, up to six; more scroll inside the table
        self.stats_table.setFixedHeight(32 * min(max(len(table), 1), 6) + 36)

        start, end = EPOCH + pd.Timedelta(seconds=low), EPOCH + pd.Timedelta(seconds=high)
        self.stats_title.setText(f"{start.day} {start:%b %H:%M} – {end.day} {end:%b %Y %H:%M}")

    # ---- the time cursor ------------------------------------------------------

    def _hover_time(self, seconds: float, panel: ChartPanel | None = None) -> None:
        times = self.session.seconds
        if len(times) == 0:
            return
        index = int(np.clip(np.searchsorted(times, seconds), 1, len(times) - 1))
        if seconds - times[index - 1] < times[index] - seconds:
            index -= 1
        self.set_index(index)
        for chart in self.panels:
            if chart is not panel:
                chart.hide_tip()
        if panel is not None:
            panel.show_tip(times[self.index], self._tip_html(panel.panel, self.index))

    def _tip_html(self, panel: Panel, index: int) -> str:
        p = theme.current()
        row = self.session.readings.iloc[index]
        clean = self.session.clean.iloc[index]
        stamp = row["timestamp"]
        lines = [f'<span style="color:{p.mu}; font-size:11px">{stamp.day} {stamp:%b %Y, %H:%M}</span>']
        for slot, column in enumerate(panel.columns):
            name = panel.names[slot] if panel.names else panel.title
            value = row[column]
            if pd.isna(value):
                text = "not recorded"
            elif pd.isna(clean[column]):
                text = f"{number(value)} (impossible)"
            else:
                text = f"<b>{number(value)} {sensor_by_name(column).unit}</b>"
            dot = theme.qcolor(theme.colour(panel.series[slot])).name()
            lines.append(f'<span style="color:{dot}">&#9679;</span> '
                         f'<span style="color:{p.tx}">{name} {text}</span>')
        return ('<div style="padding:6px 8px; font-family:Inter; font-size:12px">'
                + "<br>".join(lines) + "</div>")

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
        stamp = row["timestamp"]
        text = f"{stamp:%a} {stamp.day} {stamp:%b %Y, %H:%M:%S}"
        age = self.session.days_after_sowing(stamp)
        if age is not None:
            text += (f'  <span style="color:{theme.current().mu}; font-weight:500">· day '
                     f'{str(age).replace("-", "−")} after sowing</span>')
        self.time_label.setText(text)
        self.twin_button.setEnabled(age is None or age >= 0)
        self.twin_note.setText("")
        for column, value_label in self.value_labels.items():
            value = row[column]
            if pd.isna(value):
                value_label.setText("–")
                value_label.setToolTip("Not recorded")
            elif pd.isna(clean[column]):
                value_label.setText(f"{value:,.0f}!")
                value_label.setToolTip("Impossible value: outside what the instrument can measure.")
            else:
                value_label.setText(number(value))
                value_label.setToolTip("")
        self._show_photo(self.session.photos.iloc[self.index])

    def _view_in_twin(self) -> None:
        moment = self.session.readings["timestamp"].iloc[self.index]
        self.show_day.emit(pd.Timestamp(moment).normalize())

    def _nearest_photo(self, photo: pd.Series) -> pd.Series | None:
        """The closest daylight photo to this reading (the same photo when it is one)."""
        photos = self.session.photos
        usable = photos["photo_status"] == photo_tools.PHOTO_OK
        if "light" in photos and photos["light"].notna().any():
            usable &= photos["light"] != photo_tools.LIGHT_DARK
        else:
            hours = photos["timestamp"].dt.hour
            usable &= (hours >= 8) & (hours < 17)
        candidates = photos[usable]
        if candidates.empty:
            return None
        gap = (candidates["timestamp"] - photo["timestamp"]).abs()
        return candidates.loc[gap.idxmin()]

    def _show_photo(self, photo: pd.Series) -> None:
        status, light = photo["photo_status"], photo["light"]
        shown = photo
        if status != photo_tools.PHOTO_OK or light == photo_tools.LIGHT_DARK:
            shown = self._nearest_photo(photo)
        if shown is None:
            self.photo.show_message("")
            self.light_chip.setText("Camera view")
        else:
            self.photo.show_photo(shown["path"])
            if shown is photo:
                self.light_chip.setText(LIGHT_TEXT.get(light, "Camera view") if pd.notna(light) else "Camera view")
            else:
                self.light_chip.setText(f"Camera view · {shown['timestamp']:%d %b %H:%M}")
        position = photo["position_id"]
        if pd.isna(position):
            self.position_chip.setVisible(False)
        else:
            self.position_chip.setVisible(True)
            if int(position) == 0:
                self.position_chip.setText("Camera being moved")
            else:
                labels = self.session.positions.set_index("position_id")["label"]
                text = labels.get(int(position), "")
                self.position_chip.setText(f"Camera position {int(position)}"
                                           + (f": {text}" if text else ""))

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
        self.play_button.setText("  Pause" if playing else "  Play")
        self._paint_icons()
        if playing:
            self._play.start()
        else:
            self._play.stop()

    def _play_step(self) -> None:
        self.step(1)

    def _theme_changed(self) -> None:
        for chart in self.panels:
            chart.paint()
        self._paint_icons()
        view = self.panels[0].plot.getPlotItem().getViewBox().viewRange()[0]
        self.refresh()
        self.panels[0].plot.setXRange(*view, padding=0)
