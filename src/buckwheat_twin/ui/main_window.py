"""The main window: a floating sidebar grouped by task, a floating top bar, and
one page per task.

    Monitor              Live Monitoring       live readings from the Pi
                         AI Decisions          what to do now, with reasons
    Analyse              Growing Conditions    the recorded sensor history and photos
                         Plant Science         VPD, DLI and growing degree days
                         Data Integrity        how complete the records are
    Predict & simulate   Crop Timeline         past, now and the days ahead
                         Forecasts             machine-learning forecasts of the climate
                         Scenario Lab          what-if from today (growth model), the
                                               rule-based scenario engine and its 3D bed
                         Flowers & Yield       flowers in the photos and the seed yield
                         3D Digital Twin       the walk-in greenhouse

The top bar shows where you are, the live connection, the date and time, and
the Light | Dark switch. The sidebar's "Buckwheat bed" card shows the crop's
day after sowing (manual sowing date) and whether the rig is answering.
"""

from __future__ import annotations

from datetime import datetime

import pandas as pd
from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QLinearGradient, QPainter
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QMainWindow,
                               QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from . import icons, theme
from .dashboard_page import DashboardPage
from .forecast_page import ForecastPage
from .history_page import HistoryPage
from .live_feed import CONNECTING, LIVE, OFF, REJECTED, LiveFeed, received_text
from .quality_page import QualityPage
from .crop import CropState
from .decisions_page import DecisionsPage
from .science_page import SciencePage
from .session import Session
from .timeline_page import TimelinePage
from .scenario_lab import ScenarioLabPage
from .yield_page import YieldPage
from .twin_page import TwinPage
from .widgets import Badge, Segmented, StatusDot, cross_fade, label

NAVIGATION = (
    ("MONITOR", "Monitor", (("Live Monitoring", "dashboard", "activity"),
                            ("AI Decisions", "decisions", "ok"))),
    ("ANALYSE", "Analyse", (("Growing Conditions", "history", "chart"),
                            ("Plant Science", "science", "leaf"),
                            ("Data Integrity", "quality", "shield"))),
    ("PREDICT & SIMULATE", "Predict & simulate", (("Crop Timeline", "timeline", "cal"),
                                                  ("Forecasts", "forecasts", "trend"),
                                                  ("Scenario Lab", "scenario_lab", "flask"),
                                                  ("Flowers & Yield", "yields", "sprout"),
                                                  ("3D Digital Twin", "twin", "box"))),
)


def connection_text(feed: LiveFeed) -> tuple[str, str, bool]:
    """(text, colour token, pulsing) describing the live connection in a few words."""
    if feed.state == LIVE and not feed.stale:
        return "Connected", "green", True
    if feed.state == CONNECTING:
        return "Connecting…", "slate", False
    if feed.state == REJECTED:
        return "Sign-in refused", "red", False
    if feed.state == OFF:
        return "Live readings not set up", "slate", False
    if feed.last_snapshot is not None:
        return f"Offline · last reading {received_text(feed.last_snapshot.received)}", "amber", False
    return "Offline · no reading yet", "amber", False


class Logo(QWidget):
    """The green rounded-square logo with a leaf."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(50, 50)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        p = theme.current()
        shade = theme.qcolor(p.accent_deep)
        shade.setAlpha(45)
        painter.setBrush(shade)
        painter.drawRoundedRect(QRectF(2, 6, 46, 44), 14, 14)
        gradient = QLinearGradient(4, 2, 46, 44)
        gradient.setColorAt(0, theme.qcolor(p.accent))
        gradient.setColorAt(1, theme.qcolor(p.accent_deep))
        painter.setBrush(gradient)
        painter.drawRoundedRect(QRectF(4, 2, 42, 42), 12, 12)
        painter.drawPixmap(14, 12, icons.pixmap("leaf", "#ffffff", 22, 2.2))


class Pill(QFrame):
    """A rounded label in the top bar; clickable when it leads somewhere."""
    clicked = Signal()

    def __init__(self, quiet: bool = False):
        super().__init__()
        self.setObjectName("pillQuiet" if quiet else "pill")
        self.setFixedHeight(34)
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(12, 0, 14, 0)
        self.row.setSpacing(6)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class LivePill(Pill):
    """The live connection at a glance. Click to open Live Monitoring."""

    def __init__(self, feed: LiveFeed):
        super().__init__()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Open Live Monitoring")
        self.feed = feed
        self.dot = StatusDot(8)
        self.row.addWidget(self.dot)
        self.text = label("", "pillText")
        self.row.addWidget(self.text)
        feed.changed.connect(self.refresh)
        feed.ticked.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        text, colour, pulsing = connection_text(self.feed)
        self.text.setText(text)
        self.dot.set_state(colour, pulsing)


class ClockPill(Pill):
    """Today's date and the time, as this computer's clock gives them."""

    def __init__(self):
        super().__init__(quiet=True)
        self.icon = label()
        self.row.addWidget(self.icon)
        self.text = label("", "pillText")
        self.row.addWidget(self.text)
        self._timer = QTimer(self)
        self._timer.setInterval(15000)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()
        theme.notifier().changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        now = datetime.now()
        self.text.setText(f"{now:%a} {now.day} {now:%b %Y · %H:%M}")
        self.icon.setPixmap(icons.pixmap("clock", theme.current().mu, 15))


class MainWindow(QMainWindow):
    def __init__(self, session: Session, bridge_factory=None, live_feed: LiveFeed | None = None):
        """bridge_factory and live_feed let tests replace the embedded browser and
        the greenhouse connection with stand-ins. The live feed is started by
        start_live() (app.py does this), never by building the window."""
        super().__init__()
        self.session = session
        self.setWindowTitle("Buckwheat Digital Twin")
        self.resize(1600, 960)
        self.setMinimumSize(1280, 720)
        self.live_feed = live_feed or LiveFeed(session.settings)
        self.live_feed.store = session.store            # every live reading is kept
        self.crop = CropState(session, self.live_feed)
        self.crop.ensure_sowing()

        central = QWidget()
        central.setObjectName("content")
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setCentralWidget(central)

        self.pages = QStackedWidget()
        self.dashboard = DashboardPage(session, self.live_feed)
        self.history = HistoryPage(session)
        self.quality = QualityPage(session)
        self.forecasts = ForecastPage(session)
        self.decisions = DecisionsPage(self.crop)
        self.science = SciencePage(self.crop)
        self.timeline = TimelinePage(session, self.crop)
        self.scenario_lab = ScenarioLabPage(session, self.crop, bridge_factory, self.live_feed)
        self.whatif = self.scenario_lab.whatif
        self.scenarios = self.scenario_lab.scenarios
        self.yields = YieldPage(self.crop)
        self.twin = TwinPage(session, bridge_factory, self.live_feed, self.crop)
        self.quality.photos_changed.connect(self._photos_changed)
        self.history.show_day.connect(self._show_day_in_3d)
        self.scenario_lab.opened.connect(lambda: self.show_page(self.pages.indexOf(self.scenario_lab)))
        self.scenario_lab.to_twin.connect(self._result_in_twin)
        self.twin.immersive.connect(self.set_immersive)
        from PySide6.QtGui import QKeySequence, QShortcut
        leave = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        leave.setContext(Qt.ShortcutContext.ApplicationShortcut)
        leave.activated.connect(lambda: self.twin._full and self.twin.set_full(False))
        self.timeline.show_day_in_3d.connect(self._show_day_in_3d)
        self.dashboard.sowing_changed.connect(self._sowing_changed)
        self.dashboard.open_page.connect(self._open_from_dashboard)

        sidebar_host = self.sidebar_host = QWidget()
        sidebar_host.setObjectName("sidebarHost")
        host_layout = QVBoxLayout(sidebar_host)
        host_layout.setContentsMargins(16, 16, 10, 16)
        host_layout.addWidget(self._build_sidebar())
        layout.addWidget(sidebar_host)
        right = QWidget()
        column = QVBoxLayout(right)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        self.top_bar = self._build_top_bar()
        column.addWidget(self.top_bar)
        column.addWidget(self.pages, 1)
        layout.addWidget(right, 1)
        self.pages.setStyleSheet("QStackedWidget { background: transparent; }")

        self._buttons.button(0).setChecked(True)
        self._update_crumb(0)
        self.setProperty("data-theme", theme.current().name)
        theme.notifier().changed.connect(self._theme_changed)
        self.live_feed.changed.connect(self._refresh_bed)
        self.live_feed.ticked.connect(self._refresh_bed)
        self._refresh_bed()

    # ---- construction ----------------------------------------------------------------

    def _build_sidebar(self) -> QWidget:
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(256)
        from .widgets import SoftShadow
        sidebar.setGraphicsEffect(SoftShadow(sidebar, distance=8, blur=18, radius=26))
        column = QVBoxLayout(sidebar)
        column.setContentsMargins(14, 18, 14, 18)
        column.setSpacing(0)

        brand = QHBoxLayout()
        brand.setContentsMargins(4, 0, 8, 14)
        brand.setSpacing(10)
        brand.addWidget(Logo())
        names = QVBoxLayout()
        names.setSpacing(1)
        names.addStretch(1)
        names.addWidget(label("Buckwheat Twin", "brandName"))
        names.addWidget(label("Greenhouse digital twin", "brandNote"))
        names.addStretch(1)
        brand.addLayout(names, 1)
        column.addLayout(brand)

        self._buttons = QButtonGroup(self)
        self._nav: list[tuple[QPushButton, str, str, str]] = []   # button, icon, section, title
        index = 0
        for heading, section, entries in NAVIGATION:
            column.addWidget(label(heading, "navSection"))
            for title, attribute, icon_name in entries:
                self.pages.addWidget(getattr(self, attribute))
                button = QPushButton("  " + title.replace("&", "&&"))
                button.setObjectName("nav")
                button.setCheckable(True)
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.clicked.connect(lambda _=False, i=index: self.show_page(i))
                self._buttons.addButton(button, index)
                column.addWidget(button)
                self._nav.append((button, icon_name, section, title))
                index += 1
        column.addStretch(1)

        bed = QFrame()
        bed.setObjectName("sideCard")
        row = QHBoxLayout(bed)
        row.setContentsMargins(12, 12, 12, 12)
        row.setSpacing(8)
        row.addWidget(Badge("sprout", "green", small=True), 0, Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(label("Buckwheat bed", "sideCardTitle"))
        self.bed_age = label("", "sideCardNote")
        text.addWidget(self.bed_age)
        status = QHBoxLayout()
        status.setSpacing(2)
        self.rig_dot = StatusDot(7)
        status.addWidget(self.rig_dot)
        self.rig_text = label("", "sideCardNote")
        status.addWidget(self.rig_text)
        status.addStretch(1)
        text.addLayout(status)
        row.addLayout(text, 1)
        column.addWidget(bed)
        readings = self.session.readings
        if len(readings):
            first, last = readings["timestamp"].min(), readings["timestamp"].max()
            column.addWidget(label(f"Recorded data: {first.day} {first:%b} – {last.day} {last:%b %Y}",
                                   "sideFoot"))
        self._paint_icons()
        return sidebar

    def _build_top_bar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("topBar")
        bar.setFixedHeight(84)
        outer = QHBoxLayout(bar)
        outer.setContentsMargins(18, 16, 28, 4)
        panel = QFrame()
        panel.setObjectName("topPanel")
        from .widgets import SoftShadow
        panel.setGraphicsEffect(SoftShadow(panel, distance=6, blur=14, radius=22))
        outer.addWidget(panel)
        row = QHBoxLayout(panel)
        row.setContentsMargins(22, 0, 12, 0)
        row.setSpacing(14)
        self.crumb = label("", "crumb", rich=True)
        row.addWidget(self.crumb)
        row.addStretch(1)
        self.live_pill = LivePill(self.live_feed)
        self.live_pill.clicked.connect(lambda: self.show_page(self.pages.indexOf(self.dashboard)))
        row.addWidget(self.live_pill)
        self.clock = ClockPill()
        row.addWidget(self.clock)
        self.theme_switch = Segmented([(theme.LIGHT, "Light", "sun"), (theme.DARK, "Dark", "moon")],
                                      theme.current().name)
        self.theme_switch.setToolTip("Switch between the light and dark themes. The choice is remembered.")
        self.theme_switch.chosen.connect(self.set_theme)
        row.addWidget(self.theme_switch)
        return bar

    # ---- navigation ------------------------------------------------------------------

    def show_page(self, index: int) -> None:
        if index < 0:
            return
        self._buttons.button(index).setChecked(True)
        self._update_crumb(index)
        if index == self.pages.currentIndex():
            return
        page = self.pages.widget(index)
        if page is not self.twin and self.twin._full:
            self.twin.set_full(False)
        browsers = (self.twin, self.scenario_lab)
        if page in browsers or self.pages.currentWidget() in browsers:
            self.pages.setCurrentIndex(index)       # pages with a 3D view draw themselves; no fade
        else:
            cross_fade(self.pages, lambda: self.pages.setCurrentIndex(index), 160)

    def _update_crumb(self, index: int) -> None:
        _, _, section, title = self._nav[index]
        self.crumb.setText(f'{section} &nbsp;/&nbsp; <b style="color:{theme.current().tx}">{title}</b>')

    # ---- theme -----------------------------------------------------------------------

    @property
    def theme_button(self):
        """The control that switches theme (kept under its old name)."""
        return self.theme_switch

    def toggle_theme(self) -> None:
        self.set_theme(theme.LIGHT if theme.is_dark() else theme.DARK)

    def set_theme(self, name: str) -> None:
        """Switch theme with a short cross-fade, and remember the choice."""
        if name == theme.current().name:
            self.theme_switch.set_current(name)
            return
        cross_fade(self.centralWidget(), lambda: theme.apply(QApplication.instance(), name), 260)
        theme.save_theme(self.session.store, name)

    def _theme_changed(self, name: str) -> None:
        self.setProperty("data-theme", name)
        self.theme_switch.set_current(name)
        self._paint_icons()
        self._update_crumb(self.pages.currentIndex())

    def _paint_icons(self) -> None:
        p = theme.current()
        for button, icon_name, _, _ in self._nav:
            button.setIcon(icons.icon(icon_name, p.tx2, p.active_tx, 18))

    # ---- the sidebar's bed card ----------------------------------------------------

    def _refresh_bed(self) -> None:
        sown = self.session.sowing_date
        if sown is None:
            self.bed_age.setText("Sowing date not set")
        else:
            day = (pd.Timestamp.now().normalize() - sown).days
            self.bed_age.setText(f"Day {day} · sown {sown.day} {sown:%b %Y}")
        feed = self.live_feed
        if feed.state == LIVE and not feed.stale:
            self.rig_text.setText("Rig online")
            self.rig_dot.set_state("green", False)
        elif feed.state == CONNECTING:
            self.rig_text.setText("Connecting to the rig")
            self.rig_dot.set_state("slate", False)
        elif feed.state == OFF:
            self.rig_text.setText("Live readings not set up")
            self.rig_dot.set_state("slate", False)
        else:
            self.rig_text.setText("Rig offline")
            self.rig_dot.set_state("amber", False)

    # ---- live readings ---------------------------------------------------------------

    def start_live(self) -> None:
        self.live_feed.start()
        self.crop.start()
        self.forecasts.start_live_updates()
        if self.session.store.load_forecasts() is None:
            self.forecasts._train()          # first start: train the climate models in the background

    # ---- links between pages ---------------------------------------------------------

    def _open_from_dashboard(self, key: str) -> None:
        page = {"twin": self.twin, "history": self.history, "integrity": self.quality}[key]
        self.show_page(self.pages.indexOf(page))

    def _result_in_twin(self, kind: str, result: dict) -> None:
        self.twin.show_result(kind, result)
        self.show_page(self.pages.indexOf(self.twin))

    def set_immersive(self, on: bool) -> None:
        """Full screen for the 3D twin: the sidebar and top bar step aside."""
        self.sidebar_host.setVisible(not on)
        self.top_bar.setVisible(not on)
        if on:
            self._was_maximized = self.isMaximized()
            self.showFullScreen()
        else:
            self.showMaximized() if getattr(self, "_was_maximized", True) else self.showNormal()

    def _show_day_in_3d(self, day) -> None:
        self.twin.show_day(day)
        self.show_page(self.pages.indexOf(self.twin))

    def _sowing_changed(self) -> None:
        self.history.set_index(self.history.index, force=True)
        self.crop.refresh()
        self.scenario_lab.sowing_changed()
        self._refresh_bed()

    def _photos_changed(self) -> None:
        self.dashboard.refresh()
        self.history.set_index(self.history.index, force=True)

    def closeEvent(self, event) -> None:
        self.live_feed.shut_down()
        self.quality.wait_for_worker()
        self.forecasts.wait_for_worker()
        self.crop.shut_down()
        self.scenario_lab.shut_down()
        self.twin.shut_down()
        super().closeEvent(event)
