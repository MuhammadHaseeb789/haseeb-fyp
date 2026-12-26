"""Live Monitoring: the home page.

What the greenhouse sensors read right now, with the connection state, the
crop's sowing date and the recorded dataset at a glance. Every number on the
page is a live reading from the Pi, the recorded dataset, or the manually
entered sowing date, and says which. Nothing is estimated here.

When the Pi does not answer, the last readings stay on screen, greyed, under a
banner that says why, when the next try is, and that the values are not current.
A sensor missing from the Pi's answer is not shown.

Under the readings, "Last 24 hours" draws the stored live air temperature and
humidity (the last recorded days when there are no live readings yet; 7 and 30
days on request), and each reading's sparkline starts from the stored live
readings of the last day. On the right: the bed (day after sowing, stage and
plant size, with the sowing date), the plant-science numbers, and the top
decision of the AI Decisions page.
"""

from __future__ import annotations

import time
from datetime import date

import numpy as np
import pandas as pd
from PySide6.QtCore import QDate, Qt, QTimer, Signal
from PySide6.QtWidgets import (QBoxLayout, QComboBox, QDateEdit, QDialog, QFrame, QGridLayout, QHBoxLayout,
                               QPushButton, QVBoxLayout, QWidget)

from ..data import integrity
from ..data.schema import SENSORS
from ..live.client import STATE_MISSING, STATE_OK, STATE_OUT_OF_RANGE, LiveSnapshot, write_value
from . import icons, theme
from .live_feed import (CONNECTING, LIVE, MAX_INTERVAL, MIN_INTERVAL, OFF, REJECTED, RETRYING,
                        STOPPED, LiveFeed, age_text, received_text)
from .session import Session
from . import charts
from .widgets import (FlowGrid, MetricCard, PageHeader, Ring, Segmented, StatusDot, card, card_title, chip,
                      label, page_layout, repolish, set_status, status_chip)

SENSOR_BY_SOURCE = {sensor.source: sensor for sensor in SENSORS}
MAIN_GRID = ("airTemperature", "humidity", "co2", "par",
             "soilTemp1", "soilTemp2", "soilMoisture1", "soilMoisture2")
NUTRIENTS = ("nitrogen", "phosphorus", "potassium", "ph", "ec")
SHORT_LABELS = {"airTemperature": "Air temperature", "humidity": "Relative humidity",
                "co2": "Carbon dioxide (CO₂)", "par": "Light (PAR)",
                "soilTemp1": "Soil temperature · probe 1", "soilTemp2": "Soil temperature · probe 2",
                "soilMoisture1": "Soil moisture · probe 1", "soilMoisture2": "Soil moisture · probe 2",
                "nitrogen": "Nitrogen (N)", "phosphorus": "Phosphorus (P)", "potassium": "Potassium (K)",
                "ph": "Soil pH", "ec": "Soil EC"}
UNIT_NOTES = {
    "soilMoisture1": "Raw sensor counts from an uncalibrated capacitive probe, not a percentage. "
                     "Lower means wetter; 0 is saturated.",
    "soilMoisture2": "Raw sensor counts from an uncalibrated capacitive probe, not a percentage. "
                     "Lower means wetter; 0 is saturated.",
    "nitrogen": "Estimate from the soil NPK probe. N, P and K move in a fixed ratio: the probe "
                "gives one signal reported three ways.",
    "phosphorus": "Estimate from the soil NPK probe. N, P and K move in a fixed ratio.",
    "potassium": "Estimate from the soil NPK probe. N, P and K move in a fixed ratio.",
    "ph": "Soil pH from the NPK/pH/EC probe. Buckwheat grows best at pH 6.0–7.5.",
    "ec": "Soil electrical conductivity from the NPK/pH/EC probe, in microsiemens per centimetre: "
          "how much dissolved salt and fertiliser the soil water holds.",
}
TILE_NAMES = {"airTemperature": "Air temp", "humidity": "Humidity", "co2": "CO₂", "par": "Light (PAR)",
              "soilTemp1": "Soil temp 1", "soilTemp2": "Soil temp 2", "soilMoisture1": "Soil moisture 1",
              "soilMoisture2": "Soil moisture 2", "nitrogen": "N", "phosphorus": "P", "potassium": "K",
              "ph": "pH", "ec": "EC"}
INTERVALS = (2, 5, 10, 15, 30, 60, 120, 300)
DAY_RANGES = (("24", "24 h", 24), ("168", "7 d", 168), ("720", "30 d", 720))
COMFORT = (18, 28)                     # comfortable air temperature for buckwheat, shaded on the chart
SPARK_POINTS = 96
SIDE_WIDTH = 350


def display_value(value) -> str:
    """A live number for display: at most two decimals. The exact value received
    is kept in the tooltip."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return write_value(value)
    if isinstance(value, int):
        return f"{value:,}"
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def recorded_range(session: Session, sensor) -> str:
    values = session.clean[sensor.name].dropna()
    if values.empty:
        return ""
    return (f"{session.readings['timestamp'].min():%b %Y}: "
            f"{display_value(float(values.min()))} – {display_value(float(values.max()))}")


def availability_colour(share: float) -> str:
    """The reference's availability scale: ≥95 % green, 50–95 % amber, below 50 % red."""
    return "teal" if share >= 0.95 else "amber" if share >= 0.5 else "red"


class DashboardPage(QWidget):
    sowing_changed = Signal()
    open_page = Signal(str)          # "twin", "history" or "integrity"

    def __init__(self, session: Session, feed: LiveFeed):
        super().__init__()
        self.setObjectName("page")
        self.session = session
        self.feed = feed
        self.thresholds = {key: (low, high) for key, low, high in session.settings.thresholds}
        self._shown_stale: bool | None = None

        layout = page_layout(self)
        self.header = PageHeader(
            "Live Monitoring",
            "The buckwheat bed in the greenhouse, as the Raspberry Pi sensor rig reads it now.",
            ("Live",))
        self._build_actions(self.header.actions)
        layout.addWidget(self.header)
        layout.addWidget(self._build_banner())

        self.crop_state = None
        body = QHBoxLayout()
        body.setSpacing(18)
        self.body = body
        left = QVBoxLayout()
        left.setSpacing(16)
        self.cards: dict[str, MetricCard] = {}
        self.grid = FlowGrid(min_width=180, max_columns=4, allowed=(4, 2, 1))
        for source in MAIN_GRID[:4]:
            self.grid.add(self._metric(source))
        left.addWidget(self.grid)
        self.soil_grid = FlowGrid(min_width=140, max_columns=4, allowed=(4, 2, 1))
        for source in MAIN_GRID[4:]:
            self.soil_grid.add(self._metric(source))
        left.addWidget(self.soil_grid)
        left.addWidget(self._build_chemistry())
        left.addWidget(self._build_day_chart(), 1)
        body.addLayout(left, 1)

        side = QVBoxLayout()
        side.setContentsMargins(0, 0, 0, 0)
        side.setSpacing(16)
        side.addWidget(self._build_crop())
        side.addWidget(self._build_science())
        side.addWidget(self._build_decision(), 1)
        self.side, self.side_holder = side, QWidget()
        self.side_holder.setLayout(side)
        self.side_holder.setFixedWidth(SIDE_WIDTH)
        body.addWidget(self.side_holder)
        layout.addLayout(body, 1)

        self._stored: tuple[float, pd.DataFrame] | None = None
        self._day_timer = QTimer(self)
        self._day_timer.setInterval(60_000)
        self._day_timer.timeout.connect(self._draw_day)
        self._day_timer.start()
        feed.changed.connect(self.refresh_live)
        feed.ticked.connect(self._tick)
        theme.notifier().changed.connect(self._theme_changed)
        self.refresh_live()
        self._draw_day()

    # ---- construction ----------------------------------------------------------------

    def _build_actions(self, row: QHBoxLayout) -> None:
        row.addWidget(label("Refresh every", "muted"))
        self.interval_box = QComboBox()
        self.interval_box.setFixedWidth(96)
        current = int(round(self.feed.interval))
        for seconds in sorted(set(INTERVALS) | {current}):
            if MIN_INTERVAL <= seconds <= MAX_INTERVAL:
                self.interval_box.addItem(f"{seconds} s" if seconds < 60 else f"{seconds // 60} min",
                                          seconds)
        self.interval_box.setCurrentIndex(self.interval_box.findData(current))
        self.interval_box.setToolTip("How often the Pi is asked for new readings.")
        self.interval_box.currentIndexChanged.connect(
            lambda: self.feed.set_interval(self.interval_box.currentData()))
        row.addWidget(self.interval_box)
        self.retry_button = QPushButton("  Retry now")
        self.retry_button.setToolTip("Read the stored sign-in again and reconnect.")
        self.retry_button.clicked.connect(self.feed.start)
        row.addWidget(self.retry_button)

    def _build_banner(self) -> QWidget:
        self.banner = QFrame()
        self.banner.setObjectName("bannerWarning")
        row = QHBoxLayout(self.banner)
        row.setContentsMargins(18, 14, 18, 14)
        row.setSpacing(14)
        self.banner_icon = label()
        self.banner_icon.setFixedSize(36, 36)
        self.banner_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.banner_icon, 0, Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(4)
        title = QHBoxLayout()
        title.setSpacing(10)
        self.state_label = label("", "cardTitle")
        title.addWidget(self.state_label)
        self.state_chip = status_chip("", "warning")
        title.addWidget(self.state_chip)
        title.addStretch(1)
        text.addLayout(title)
        self.status_label = label("", "muted", wrap=True)
        text.addWidget(self.status_label)
        row.addLayout(text, 1)
        self.session_sign_in = QPushButton("Sign in for this session…")
        self.session_sign_in.setToolTip("Only needed when no sign-in is stored in the .env file.")
        self.session_sign_in.clicked.connect(self._ask_sign_in)
        row.addWidget(self.session_sign_in, 0, Qt.AlignmentFlag.AlignVCenter)
        last = QVBoxLayout()
        last.setSpacing(2)
        self.last_known_title = label("Last known", "muted")
        self.last_known_title.setAlignment(Qt.AlignmentFlag.AlignRight)
        last.addWidget(self.last_known_title)
        self.summary = label("", "", rich=True)
        self.summary.setAlignment(Qt.AlignmentFlag.AlignRight)
        last.addWidget(self.summary)
        row.addLayout(last)
        return self.banner

    def _metric(self, source: str) -> MetricCard:
        sensor = SENSOR_BY_SOURCE[source]
        mini = source in NUTRIENTS
        name = TILE_NAMES[source]
        metric = MetricCard(name, sensor.unit, theme.METRIC_ICON[source],
                            theme.METRIC_COLOUR[source],
                            UNIT_NOTES.get(source, f"{sensor.label}, {sensor.device}."),
                            compact=source not in MAIN_GRID[:4], mini=mini)
        metric.context.setVisible(False)
        metric.value.setToolTip(f"{SHORT_LABELS[source]} · recorded range {recorded_range(self.session, sensor)}")
        metric.title.setToolTip(UNIT_NOTES.get(source, f"{SHORT_LABELS[source]}: {sensor.label}, {sensor.device}."))
        if source in UNIT_NOTES:
            metric.unit.setToolTip(UNIT_NOTES[source])
        self.cards[source] = metric
        return metric

    def _build_chemistry(self) -> QWidget:
        self.nutrient_heading, layout = card((18, 14, 18, 16), 12)
        self.chem_state = status_chip("", "neutral")
        self.chem_state.setVisible(False)
        layout.addLayout(card_title("Soil chemistry", ("flask", "teal"), "Nutrients, pH and EC from the soil probe",
                                    right=[self.chem_state]))
        self.nutrient_grid = FlowGrid(min_width=110, max_columns=5, allowed=(5, 3, 1))
        for source in NUTRIENTS:
            self.nutrient_grid.add(self._metric(source))
        layout.addWidget(self.nutrient_grid)
        return self.nutrient_heading

    def _build_crop(self) -> QWidget:
        frame, layout = card((18, 16, 18, 16), 10)
        self.rig_chip = status_chip("", "neutral")
        layout.addLayout(card_title("Buckwheat bed", ("sprout", "green"), right=[self.rig_chip]))
        row = QHBoxLayout()
        row.setSpacing(16)
        self.day_ring = Ring(100, 9)
        row.addWidget(self.day_ring)
        text = QVBoxLayout()
        text.setSpacing(3)
        self.crop_age = label("", "kpiValue")
        text.addWidget(self.crop_age)
        self.crop_after = label("", "muted", wrap=True)
        text.addWidget(self.crop_after)
        self.crop_note = label("", "muted", wrap=True)
        text.addWidget(self.crop_note)
        text.addStretch(1)
        row.addLayout(text, 1)
        layout.addLayout(row)
        sowing = QHBoxLayout()
        sowing.setSpacing(8)
        self.sowing_edit = QDateEdit()
        self.sowing_edit.setToolTip("The day the crop was sown")
        self.sowing_edit.setMinimumWidth(130)
        self.sowing_edit.setCalendarPopup(True)
        self.sowing_edit.setDisplayFormat("d MMM yyyy")
        sowing.addWidget(self.sowing_edit, 1)
        save = QPushButton("Save")
        save.setToolTip("Save the sowing date")
        save.clicked.connect(self._save_sowing)
        sowing.addWidget(save)
        self.twin_button = QPushButton("  3D")
        self.twin_button.setObjectName("primary")
        self.twin_button.setToolTip("Open the 3D Digital Twin: the plants grow as the growth model predicts.")
        self.twin_button.clicked.connect(lambda: self.open_page.emit("twin"))
        sowing.addWidget(self.twin_button)
        layout.addLayout(sowing)
        self._fill_crop()
        self._paint_icons()
        return frame

    def _build_science(self) -> QWidget:
        frame, layout = card((18, 14, 18, 16), 10)
        layout.addLayout(card_title("Plant science", ("leaf", "teal")))
        row = QHBoxLayout()
        row.setSpacing(10)
        self.science_tiles = {}
        for key, name, unit in (("vpd", "VPD", "kPa"), ("dli", "DLI", "mol/m²"), ("gdd", "GDD", "°C·day")):
            tile = QFrame()
            tile.setObjectName("inset")
            column = QVBoxLayout(tile)
            column.setContentsMargins(12, 10, 12, 10)
            column.setSpacing(2)
            head = QHBoxLayout()
            head.addWidget(label(name, "metricLabel"))
            head.addStretch(1)
            dot = StatusDot(4)
            head.addWidget(dot)
            column.addLayout(head)
            value = label("–", "kpiValue")
            column.addWidget(value)
            column.addWidget(label(unit, "caption"))
            row.addWidget(tile, 1)
            self.science_tiles[key] = (value, dot, tile)
        layout.addLayout(row)
        return frame

    def _build_decision(self) -> QWidget:
        frame, layout = card((18, 14, 18, 16), 8)
        self.decision_chip = status_chip("", "neutral")
        layout.addLayout(card_title("Top decision", ("ok", "teal"), right=[self.decision_chip]))
        self.decision_title = label("Waiting for the crop models…", "sectionTitle", wrap=True)
        layout.addWidget(self.decision_title)
        self.decision_why = label("", "muted", wrap=True)
        layout.addWidget(self.decision_why)
        self.decision_more = QFrame()
        self.decision_more.setObjectName("inset")
        more = QVBoxLayout(self.decision_more)
        more.setContentsMargins(12, 9, 12, 9)
        more.setSpacing(2)
        more.addWidget(label("ALSO TODAY", "metricLabel"))
        self.decision_next = label("", "muted", wrap=True)
        more.addWidget(self.decision_next)
        layout.addWidget(self.decision_more)
        self.decision_more.setVisible(False)
        layout.addStretch(1)
        self.decisions_button = QPushButton("See all decisions")
        self.decisions_button.clicked.connect(lambda: self.open_page.emit("decisions"))
        layout.addWidget(self.decisions_button, 0, Qt.AlignmentFlag.AlignLeft)
        return frame

    def _build_day_chart(self) -> QWidget:
        frame, layout = card((18, 14, 18, 10), 6)
        self.day_range = Segmented([(key, text, None) for key, text, _ in DAY_RANGES], DAY_RANGES[0][0])
        self.day_range.chosen.connect(lambda _: self._draw_day())
        self.day_legend = label("", "", rich=True)
        title = card_title("Last 24 hours", ("activity", "teal"), right=[self.day_legend, self.day_range])
        self.day_title = title.title
        self.day_note = label("", "cardTitleNote")
        title.insertWidget(2, self.day_note)
        layout.addLayout(title)
        self.day_plot = charts.day_plot(190)
        layout.addWidget(self.day_plot, 1)
        return frame

    # ---- the crop models (attached once the window has built them) ------------------

    def attach_crop(self, crop) -> None:
        self.crop_state = crop
        crop.updated.connect(self._crop_changed)
        crop.decisions_changed.connect(self._crop_changed)
        self._crop_changed()

    def _crop_changed(self) -> None:
        crop = self.crop_state
        if crop is None:
            return
        self._fill_crop()
        from ..analysis import science
        summary = crop.today_summary()
        values, _, _ = crop.latest_values()
        t, rh = values.get("air_temp"), values.get("humidity")
        vpd = float(science.vpd(t, rh)) if t is not None and rh is not None else None
        states = {"vpd": (vpd, 2, science.vpd_state(vpd)[1]),
                  "dli": (summary["dli_week"], 1, science.dli_state(summary["dli_week"])[1]
                          if summary["dli_week"] is not None else "neutral"),
                  "gdd": (summary["gdd"], 0, "good" if summary["gdd"] is not None else "neutral")}
        for key, (value, digits, level) in states.items():
            text, dot, tile = self.science_tiles[key]
            text.setText("–" if value is None or not np.isfinite(value) else f"{value:,.{digits}f}")
            dot.set_state({"good": "green", "warning": "amber", "critical": "red"}.get(level, "slate"), False)
        open_ = getattr(crop, "open_decisions", None)       # leaves out decisions marked done or snoozed
        decisions = list((open_ if open_ is not None else getattr(crop, "decisions", [])) or [])
        order = {"critical": 0, "warning": 1, "info": 2, "good": 3}
        decisions.sort(key=lambda d: order.get(d.level, 4))
        if decisions:
            top = decisions[0]
            from .decisions_page import LEVEL_TEXT
            set_status(self.decision_chip, LEVEL_TEXT.get(top.level, ""), top.level)
            self.decision_chip.setVisible(True)
            self.decision_title.setText(top.title)
            self.decision_why.setText(" ".join(top.reasons[:2]))
            others = [d for d in decisions[1:] if d.level in ("critical", "warning", "info")]
            self.decision_more.setVisible(bool(others))
            if others:
                self.decision_next.setText(others[0].title)
            self.decisions_button.setText(f"See all {len(decisions)} decisions")
        else:
            self.decision_chip.setVisible(False)

    def _stored_day(self) -> pd.DataFrame:
        """The stored live readings of the last 24 hours (re-read at most once a minute)."""
        if self._stored is None or time.monotonic() - self._stored[0] > 55:
            frame = pd.DataFrame()
            store = getattr(self.session, "store", None)
            if store is not None:
                try:
                    frame = store.load_live(since=pd.Timestamp.now() - pd.Timedelta(hours=24))
                except Exception:          # an older database without the live table
                    frame = pd.DataFrame()
            self._stored = (time.monotonic(), frame)
        return self._stored[1]

    def _spark_values(self, source: str) -> list[float]:
        """The last day of stored live readings, thinned, then the newest readings."""
        name = SENSOR_BY_SOURCE[source].name
        frame = self._stored_day()
        recent = self.feed.series(source)
        if name not in frame or frame[name].dropna().size < 2:
            return recent
        values = frame[name].dropna().to_numpy(dtype="float64")
        step = max(1, len(values) // SPARK_POINTS)
        return list(values[::step]) + recent[-3:]

    def _day_frame(self, hours: int) -> tuple[pd.DataFrame, str]:
        """Stored live readings over the last `hours`; the last recorded `hours` of the
        dataset when there are too few live ones."""
        frame = pd.DataFrame()
        store = getattr(self.session, "store", None)
        if store is not None:
            try:
                frame = (self._stored_day() if hours == 24 else
                         store.load_live(since=pd.Timestamp.now() - pd.Timedelta(hours=hours)))
            except Exception:
                frame = pd.DataFrame()
        if "air_temp" in frame and frame["air_temp"].dropna().size >= 6:
            return frame, "stored live readings"
        readings, clean = self.session.readings, self.session.clean
        if not len(readings):
            return pd.DataFrame(), ""
        last = readings["timestamp"].max()
        keep = (readings["timestamp"] >= last - pd.Timedelta(hours=hours)).to_numpy()
        recorded = clean.loc[keep].copy()
        recorded["timestamp"] = readings.loc[keep, "timestamp"].to_numpy()
        return recorded, f"recorded up to {last.day} {last:%b}"

    def _draw_day(self) -> None:
        key = self.day_range.current() or DAY_RANGES[0][0]
        name, hours = next((text, h) for k, text, h in DAY_RANGES if k == key)
        self.day_title.setText({24: "Last 24 hours", 168: "Last 7 days", 720: "Last 30 days"}[hours])
        plot = self.day_plot
        plot.clear()
        box = charts.second_axis(plot)
        p = theme.current()
        self.day_legend.setText(theme.legend_html([("Temperature °C", p.accent), ("Humidity %", p.slate)]))
        frame, note = self._day_frame(hours)
        self.day_note.setText(note)
        if frame.empty or "air_temp" not in frame:
            return
        times = pd.DatetimeIndex(frame["timestamp"])
        temps = frame["air_temp"].to_numpy(dtype="float64")
        finite = temps[np.isfinite(temps)]
        low = float(np.floor(min(finite.min(), COMFORT[0]) - 2)) if finite.size else 0.0
        high = float(np.ceil(max(finite.max(), COMFORT[1]) + 2)) if finite.size else 40.0
        charts.band(plot, *COMFORT)
        charts.line(plot, times, temps, "teal", fill=True, fill_level=low)
        plot.setYRange(low, high, padding=0)
        if "humidity" in frame:
            import pyqtgraph as pg
            pen = pg.mkPen(theme.qcolor(p.slate), width=2, style=Qt.PenStyle.DashLine)
            box.addItem(pg.PlotDataItem(charts.seconds(times), frame["humidity"].to_numpy(dtype="float64"),
                                        pen=pen, connect="finite"))
            box.setYRange(0, 100, padding=0.02)

    def _paint_icons(self) -> None:
        p = theme.current()
        self.twin_button.setIcon(icons.icon("box", p.on_accent, size=16))
        self.retry_button.setIcon(icons.icon("refresh", p.tx2, size=15))

    # ---- the crop (manual data) ------------------------------------------------------

    def _fill_crop(self) -> None:
        sown = self.session.sowing_date
        readings = self.session.readings
        shown = sown if sown is not None else (readings["timestamp"].min().normalize()
                                               if len(readings) else pd.Timestamp(date.today()))
        self.sowing_edit.setDate(QDate(shown.year, shown.month, shown.day))
        if sown is None:
            self.day_ring.set_value(0, "teal", "–", "days")
            self.crop_age.setText("Sowing date not set")
            self.crop_after.setText("Enter the day the crop was sown.")
            self.crop_note.setText("")
            return
        today = (pd.Timestamp(date.today()) - sown).days
        summary = self.crop_state.today_summary() if self.crop_state is not None else {}
        harvest = summary.get("harvest")
        season = (harvest - sown).days if harvest is not None else 75
        self.day_ring.set_value(today / max(season, 1), "teal", f"{today}", "days")
        self.crop_age.setText(summary.get("stage") or f"Day {today}")
        sown_text = f"Sown {sown.day} {sown:%b}"
        self.crop_after.setText(f"{sown_text} · harvest about {harvest.day} {harvest:%b}"
                                if harvest is not None else sown_text)
        if summary.get("height") is not None:
            self.crop_note.setText(f"{summary['height']:.1f} in · {summary['leaves']:.1f} leaves · "
                                   f"{summary['branches']:.1f} branches")
        else:
            self.crop_note.setText(f"Day {today} after sowing")

    def _save_sowing(self) -> None:
        chosen = self.sowing_edit.date()
        self.session.set_sowing_date(pd.Timestamp(year=chosen.year(), month=chosen.month(),
                                                  day=chosen.day()))
        self._fill_crop()
        self.sowing_changed.emit()

    def refresh(self) -> None:
        """Re-read the dataset facts (after photos are measured or labelled)."""
        self._fill_crop()

    # ---- live readings ---------------------------------------------------------------

    def _ask_sign_in(self) -> None:
        from .live_sign_in import SignInDialog

        dialog = SignInDialog(self.feed.url, "", self)
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.feed.use_credentials(dialog.username.text().strip(), dialog.password.text())
        finally:
            dialog.password.clear()
            dialog.deleteLater()

    def refresh_live(self) -> None:
        online = self.feed.state == LIVE and not self.feed.stale
        set_status(self.rig_chip, "Rig online" if online else "Rig offline", "good" if online else "warning")
        snapshot = self.feed.last_snapshot
        if snapshot is not None:
            self.show_snapshot(snapshot)
        else:
            self._waiting()
        self._show_banner()
        self._tick()

    def _show_banner(self) -> None:
        feed, state = self.feed, self.feed.state
        snapshot = feed.last_snapshot
        p = theme.current()
        self.session_sign_in.setVisible(state in (OFF, REJECTED))
        if state == LIVE and not feed.stale:
            self.state_label.setText("Live")
            self.banner.setVisible(False)
            return
        self.banner.setVisible(True)
        if state == CONNECTING:
            look = ("Connecting to the greenhouse", "Signing in", "accent", "banner", "wifi")
        elif state == REJECTED:
            look = ("Sign-in refused", "Action needed", "critical", "bannerCritical", "alert")
        elif state == OFF:
            look = ("Live readings are not set up", "No sign-in stored", "neutral", "bannerWarning",
                    "wifioff")
        elif state == STOPPED:
            look = ("Live readings are paused", "Paused", "neutral", "bannerWarning", "wifioff")
        elif snapshot is not None:
            look = ("Offline: showing the last readings",
                    "No answer" if state == RETRYING else "Stale", "warning", "bannerWarning", "wifioff")
        else:
            look = ("Reconnecting", "No answer", "warning", "bannerWarning", "wifioff")
        title, chip_text, level, name, icon_name = look
        self.state_label.setText(title)
        set_status(self.state_chip, chip_text, level)
        repolish(self.banner, name)
        colour = {"bannerCritical": p.red, "banner": p.accent}.get(name, p.amber)
        self.banner_icon.setStyleSheet(f"background: {theme.tint(colour, .18)}; border-radius: 10px;")
        self.banner_icon.setPixmap(icons.pixmap(icon_name, colour, 20))
        has_last = snapshot is not None and state != CONNECTING
        self.last_known_title.setVisible(has_last)
        self.summary.setVisible(has_last)

    def _banner_text(self) -> str:
        feed = self.feed
        parts = []
        if feed.state == RETRYING:
            parts.append(f"{feed.message} Trying again in {feed.retry_in:.0f} s.")
        elif feed.message:
            parts.append(feed.message)
        if feed.last_snapshot is not None and feed.state != CONNECTING:
            parts.append(f"Last reading {received_text(feed.last_snapshot.received)}, "
                         f"{age_text(feed.age())} ago. These values are not current.")
        return " · ".join(parts)

    def _waiting(self) -> None:
        text = "Waiting for the first reading…" if self.feed.state == CONNECTING else "No reading yet"
        for metric in self.cards.values():
            metric.setVisible(True)
            metric.set_value("–", True)
            metric.set_flag("", "neutral")
            metric.value.setToolTip(text)
            metric.time.setText("")
            metric.time_dot.setVisible(False)
        self.summary.setText("")

    def show_snapshot(self, snapshot: LiveSnapshot) -> None:
        stale = self.feed.stale
        present = {item.source for item in snapshot.fields if item.present}
        for source, metric in self.cards.items():
            metric.setVisible(source in present)
            if source not in present:
                continue
            item = snapshot.by_source(source)
            numeric = isinstance(item.value, (int, float)) and not isinstance(item.value, bool)
            metric.set_value(display_value(item.value) if item.state != STATE_MISSING else "No value",
                             stale or item.state != STATE_OK)
            metric.value.setToolTip(f"{SHORT_LABELS[source]}: {item.text} {SENSOR_BY_SOURCE[source].unit} "
                                    f"(exact value received) · recorded range "
                                    f"{recorded_range(self.session, SENSOR_BY_SOURCE[source])}")
            metric.spark.set_values(self._spark_values(source))
            flag, level = self._flag(source, item, numeric)
            metric.set_flag(flag, level)
            metric.flag.setToolTip(self._flag_sentence(source, item, flag) if flag else "")
            metric.time.setText(received_text(snapshot.received))
            metric.time_dot.setVisible(not metric.compact)
            metric.time_dot.set_state("amber" if stale else "green", False)
        self.nutrient_heading.setVisible(any(source in present for source in NUTRIENTS))
        self.grid.relayout()
        self.soil_grid.relayout()
        self.nutrient_grid.relayout()
        ec = snapshot.by_source("ec") if "ec" in present else None
        if ec is not None and isinstance(ec.value, (int, float)) and not isinstance(ec.value, bool) \
                and ec.state == STATE_OK:
            text, level = (("EC low · feed lightly", "warning") if ec.value < 100 else
                           ("EC high · flush with water", "warning") if ec.value > 2500 else
                           ("In range", "good"))
            set_status(self.chem_state, text, level)
            self.chem_state.setVisible(True)
        else:
            self.chem_state.setVisible(False)
        self.summary.setText(self._summary(snapshot))
        if not getattr(self, "_day_drawn", False):
            self._day_drawn = True
            self._draw_day()

    def _flag(self, source: str, item, numeric: bool) -> tuple[str, str]:
        if item.state == STATE_MISSING:
            return "No value", "neutral"
        if item.state == STATE_OUT_OF_RANGE:
            return "Implausible", "critical"
        if not numeric:
            return "Not a number", "warning"
        low, high = self.thresholds.get(source, (None, None))
        if low is not None and item.value < low:
            return "Below range", "warning"
        if high is not None and item.value > high:
            return "Above range", "warning"
        return "", "neutral"

    def _flag_sentence(self, source: str, item, flag: str) -> str:
        sensor = SENSOR_BY_SOURCE[source]
        if flag == "Implausible":
            limits = _limits(sensor.minimum, sensor.maximum)
            return f"{item.text} is outside what the {sensor.device} can measure ({limits} {sensor.unit})."
        if flag in ("Below range", "Above range"):
            return (f"{item.text} is outside the range set in config.toml "
                    f"({_limits(*self.thresholds[source])}).")
        if flag == "No value":
            return "The Pi sent no value."
        return f"The Pi sent “{item.text}”, which is not a number."

    def _summary(self, snapshot: LiveSnapshot) -> str:
        """The last reading in two short lines, from the reading alone."""
        def value(source: str) -> str:
            item = snapshot.by_source(source)
            if not item.present or item.state != STATE_OK:
                return ""
            unit = SENSOR_BY_SOURCE[source].unit
            return f"<b>{display_value(item.value)}{'' if unit.startswith('%') else ' '}{unit}</b>"

        humidity = value("humidity").replace(" RH</b>", "</b> RH")
        soil = " / ".join(v for v in (value("soilTemp1"), value("soilTemp2")) if v)
        first = [part for part in ((f"Air {value('airTemperature')}" if value("airTemperature") else ""),
                                   humidity, (f"CO₂ {value('co2')}" if value("co2") else "")) if part]
        second = [part for part in ((f"Light {value('par')}" if value("par") else ""),
                                    (f"Soil {soil}" if soil else "")) if part]
        return "<br>".join(" · ".join(line) for line in (first, second) if line)

    def _tick(self) -> None:
        self.status_label.setText(self._banner_text())
        stale = self.feed.stale
        if stale != self._shown_stale and self.feed.last_snapshot is not None:
            self._shown_stale = stale
            self.show_snapshot(self.feed.last_snapshot)
            self._show_banner()

    def _theme_changed(self) -> None:
        self._paint_icons()
        self.refresh_live()
        self._draw_day()


def _limits(low, high) -> str:
    if low is None:
        return f"up to {high:g}"
    if high is None:
        return f"{low:g} or more"
    return f"{low:g} to {high:g}"
