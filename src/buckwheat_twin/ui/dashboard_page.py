"""Live Monitoring: the home page.

What the greenhouse sensors read right now, with the connection state, the
crop's sowing date and the recorded dataset at a glance. Every number on the
page is a live reading from the Pi, the recorded dataset, or the manually
entered sowing date, and says which. Nothing is estimated here.

When the Pi does not answer, the last readings stay on screen, greyed, under a
banner that says why, when the next try is, and that the values are not current.
A sensor missing from the Pi's answer is not shown.

Under the readings, "Last 24 hours" draws the stored live readings of one
measure (the last recorded day when there are no live readings yet), and each
reading's sparkline starts from the stored live readings of the last day.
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
from .widgets import (FlowGrid, MetricCard, PageHeader, Ring, Segmented, card, card_title, chip, label,
                      page_layout, repolish, set_status, status_chip)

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
INTERVALS = (2, 5, 10, 15, 30, 60, 120, 300)
DAY_MEASURES = (("airTemperature", "Temperature"), ("humidity", "Humidity"), ("par", "Light"),
                ("co2", "CO₂"))
COMFORT = {"airTemperature": (18, 28), "humidity": (40, 80)}      # shaded on the day chart
SPARK_POINTS = 96
SIDE_WIDTH = 370
WIDE = 1500        # narrower than this, the crop and dataset cards move below the readings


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

        body = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        body.setSpacing(16)
        self.body = body
        left = QVBoxLayout()
        left.setSpacing(16)
        self.cards: dict[str, MetricCard] = {}
        self.grid = FlowGrid(min_width=240, max_columns=4, allowed=(4, 2, 1))
        for source in MAIN_GRID:
            self.grid.add(self._metric(source))
        left.addWidget(self.grid)
        self.nutrient_heading = QWidget()
        heading = QHBoxLayout(self.nutrient_heading)
        heading.setContentsMargins(0, 2, 0, 0)
        heading.setSpacing(10)
        heading.addWidget(label("Soil chemistry", "sectionTitle"))
        heading.addWidget(label("Nutrients, pH and EC from the soil probe", "muted"))
        heading.addStretch(1)
        left.addWidget(self.nutrient_heading)
        self.nutrient_grid = FlowGrid(min_width=170, max_columns=5, allowed=(5, 3, 1))
        for source in NUTRIENTS:
            self.nutrient_grid.add(self._metric(source))
        left.addWidget(self.nutrient_grid)
        left.addWidget(self._build_day_chart(), 1)
        body.addLayout(left, 1)

        side = QBoxLayout(QBoxLayout.Direction.TopToBottom)
        side.setContentsMargins(0, 0, 0, 0)
        side.setSpacing(16)
        side.addWidget(self._build_crop(), 0, Qt.AlignmentFlag.AlignTop)
        side.addWidget(self._build_dataset(), 0, Qt.AlignmentFlag.AlignTop)
        side.addStretch(1)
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

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        wide = event.size().width() >= WIDE
        if wide == (self.body.direction() == QBoxLayout.Direction.LeftToRight):
            return
        if wide:
            self.body.setDirection(QBoxLayout.Direction.LeftToRight)
            self.side.setDirection(QBoxLayout.Direction.TopToBottom)
            self.side_holder.setFixedWidth(SIDE_WIDTH)
            for index, factor in enumerate((0, 0, 1)):
                self.side.setStretch(index, factor)
        else:
            for index, factor in enumerate((1, 1, 0)):
                self.side.setStretch(index, factor)
            self.body.setDirection(QBoxLayout.Direction.TopToBottom)
            self.side.setDirection(QBoxLayout.Direction.LeftToRight)
            self.side_holder.setMinimumWidth(0)
            self.side_holder.setMaximumWidth(16777215)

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
        metric = MetricCard(SHORT_LABELS[source], sensor.unit, theme.METRIC_ICON[source],
                            theme.METRIC_COLOUR[source],
                            UNIT_NOTES.get(source, f"{sensor.label}, {sensor.device}."),
                            compact=source not in MAIN_GRID[:4])
        metric.context.setText(recorded_range(self.session, sensor))
        metric.context.setToolTip("The range recorded in the dataset, for comparison.")
        if source in UNIT_NOTES:
            metric.unit.setToolTip(UNIT_NOTES[source])
        self.cards[source] = metric
        return metric

    def _build_crop(self) -> QWidget:
        frame, layout = card((18, 16, 18, 16), 8)
        layout.addLayout(card_title("Buckwheat crop", ("sprout", "green")))
        age = QHBoxLayout()
        age.setSpacing(10)
        self.crop_age = label("", "heroValue")
        age.addWidget(self.crop_age, 0, Qt.AlignmentFlag.AlignBaseline)
        self.crop_after = label("after sowing", "muted")
        age.addWidget(self.crop_after, 0, Qt.AlignmentFlag.AlignBaseline)
        age.addStretch(1)
        layout.addLayout(age)
        self.crop_note = label("", "muted", wrap=True)
        layout.addWidget(self.crop_note)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(label("Sowing date", "muted"))
        self.sowing_edit = QDateEdit()
        self.sowing_edit.setCalendarPopup(True)
        self.sowing_edit.setDisplayFormat("d MMM yyyy")
        row.addWidget(self.sowing_edit, 1)
        save = QPushButton("Save")
        save.clicked.connect(self._save_sowing)
        row.addWidget(save)
        layout.addSpacing(4)
        layout.addLayout(row)
        layout.addSpacing(6)
        self.twin_button = QPushButton("  Open the 3D Digital Twin")
        self.twin_button.setObjectName("primary")
        self.twin_button.setMinimumHeight(42)
        self.twin_button.clicked.connect(lambda: self.open_page.emit("twin"))
        layout.addWidget(self.twin_button)
        layout.addWidget(label("Walk into the 3D greenhouse: the plants grow as the growth model, "
                               "trained on the measured plants and the greenhouse weather, predicts.",
                               "faint", wrap=True))
        self._fill_crop()
        self._paint_icons()
        return frame

    def _build_dataset(self) -> QWidget:
        frame, layout = card((18, 16, 18, 16), 10)
        layout.addLayout(card_title("Recorded dataset", ("db", "violet")))
        readings = self.session.readings
        facts = integrity.overview(self.session.result)
        if len(readings):
            row = QHBoxLayout()
            row.setSpacing(16)
            self.ring = Ring(86, 9)
            self.ring.set_value(facts.completeness, availability_colour(facts.completeness))
            row.addWidget(self.ring)
            text = QVBoxLayout()
            text.setSpacing(0)
            text.addWidget(label(f"{len(readings):,}", "bigValue"))
            first, last = facts.first, facts.last
            span = (f"{first.day} – {last.day} {last:%b %Y}" if first.month == last.month
                    else f"{first.day} {first:%b} – {last.day} {last:%b %Y}")
            text.addWidget(label(f"readings · {span}", "muted"))
            text.addWidget(label("one every five minutes", "muted"))
            row.addLayout(text, 1)
            layout.addLayout(row)
            gaps = self.session.result.gaps
            longest = f"{gaps['minutes'].max() / 60:.1f} h" if len(gaps) else "none"
            kv = QGridLayout()
            kv.setHorizontalSpacing(16)
            kv.setVerticalSpacing(10)
            facts_rows = (("Expected readings received", f"{facts.completeness:.0%}"),
                          ("Logging gaps", f"{len(gaps)}"), ("Longest gap", longest))
            for number, (name, value) in enumerate(facts_rows):
                kv.addWidget(label(name, "muted"), number, 0)
                value_label = label(value, "strong")
                value_label.setAlignment(Qt.AlignmentFlag.AlignRight)
                kv.addWidget(value_label, number, 1)
            layout.addSpacing(4)
            layout.addLayout(kv)
        else:
            layout.addWidget(label("No readings were found in the sensor folder.", "muted", wrap=True))
        layout.addSpacing(4)
        for text, key in (("Explore growing conditions  →", "history"),
                          ("Check data integrity  →", "integrity")):
            link = QPushButton(text)
            link.setObjectName("link")
            link.setCursor(Qt.CursorShape.PointingHandCursor)
            link.clicked.connect(lambda _=False, k=key: self.open_page.emit(k))
            layout.addWidget(link)
        return frame

    def _build_day_chart(self) -> QWidget:
        frame, layout = card((18, 14, 18, 10), 6)
        self.day_measure = Segmented([(key, text, None) for key, text in DAY_MEASURES], DAY_MEASURES[0][0])
        self.day_measure.chosen.connect(lambda _: self._draw_day())
        title = card_title("Last 24 hours", ("activity", "teal"), right=[self.day_measure])
        self.day_note = label("", "cardTitleNote")
        title.insertWidget(2, self.day_note)
        layout.addLayout(title)
        self.day_plot = charts.day_plot(150)
        layout.addWidget(self.day_plot, 1)
        return frame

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

    def _draw_day(self) -> None:
        source = self.day_measure.current() or DAY_MEASURES[0][0]
        sensor = SENSOR_BY_SOURCE[source]
        plot = self.day_plot
        plot.clear()
        frame = self._stored_day()
        if sensor.name in frame and frame[sensor.name].dropna().size >= 6:
            times, values = frame["timestamp"], frame[sensor.name]
            self.day_note.setText(f"{sensor.unit} · stored live readings")
        else:
            readings, clean = self.session.readings, self.session.clean
            if not len(readings) or sensor.name not in clean:
                self.day_note.setText("No readings yet")
                return
            last = readings["timestamp"].max()
            keep = readings["timestamp"] >= last - pd.Timedelta(hours=24)
            times, values = readings.loc[keep, "timestamp"], clean.loc[keep, sensor.name]
            self.day_note.setText(f"{sensor.unit} · last recorded day, {last.day} {last:%b}")
        band = COMFORT.get(source)
        if band is not None:
            import pyqtgraph as pg
            shade = theme.qcolor(theme.current().accent)
            shade.setAlphaF(0.06)
            region = pg.LinearRegionItem(values=band, orientation="horizontal", movable=False, brush=shade,
                                         pen=pg.mkPen(None))
            region.setZValue(-10)
            plot.addItem(region)
        charts.line(plot, pd.DatetimeIndex(times), np.asarray(values, dtype="float64"), "teal", fill=True)

    def _paint_icons(self) -> None:
        p = theme.current()
        self.twin_button.setIcon(icons.icon("box", p.on_accent, size=17))
        self.retry_button.setIcon(icons.icon("refresh", p.tx2, size=15))

    # ---- the crop (manual data) ------------------------------------------------------

    def _fill_crop(self) -> None:
        sown = self.session.sowing_date
        readings = self.session.readings
        shown = sown if sown is not None else (readings["timestamp"].min().normalize()
                                               if len(readings) else pd.Timestamp(date.today()))
        self.sowing_edit.setDate(QDate(shown.year, shown.month, shown.day))
        if sown is None:
            self.crop_age.setText("Not set")
            self.crop_after.setVisible(False)
            self.crop_note.setText("Enter the day the crop was sown.")
            return
        today = (pd.Timestamp(date.today()) - sown).days
        self.crop_age.setText(f"Day {today}")
        self.crop_after.setVisible(True)
        note = f"Sown on {sown:%d %B %Y}."
        if len(readings):
            first = self.session.days_after_sowing(readings["timestamp"].min())
            last = self.session.days_after_sowing(readings["timestamp"].max())
            note += f" The recorded dataset covers day {first} to day {last}."
        self.crop_note.setText(note.replace("day -", "day −"))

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
            metric.value.setToolTip(f"Exact value received: {item.text}")
            metric.spark.set_values(self._spark_values(source))
            flag, level = self._flag(source, item, numeric)
            metric.set_flag(flag, level)
            metric.flag.setToolTip(self._flag_sentence(source, item, flag) if flag else "")
            metric.time.setText(received_text(snapshot.received))
            metric.time_dot.setVisible(True)
            metric.time_dot.set_state("amber" if stale else "green", False)
        self.nutrient_heading.setVisible(any(source in present for source in NUTRIENTS))
        self.grid.relayout()
        self.nutrient_grid.relayout()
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
