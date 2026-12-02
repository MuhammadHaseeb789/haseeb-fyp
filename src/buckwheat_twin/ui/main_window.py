"""The main window, in glass and spatial UI: a blurred greenhouse photo fills the
window, a floating navigation capsule sits on the left, each page lies on a
large frosted-glass window, and a floating status bar sits at the bottom.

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

The navigation capsule shows one icon per page (the page name is its tooltip,
and above each page's title). The status bar shows the live connection, the date
and time, and the Light | Dark switch. The logo's tooltip gives the crop's day
after sowing (manual sowing date) and whether the rig is answering.
"""

from __future__ import annotations

from datetime import datetime

import pandas as pd
from pathlib import Path

from PySide6.QtCore import QPoint, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QPainter, QPixmap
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
from .widgets import PageHeader, Segmented, StatusDot, cross_fade, label, shadow_pixmap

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


ASSETS = Path(__file__).with_name("assets")


class Logo(QWidget):
    """The accent rounded square with a leaf."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(48, 48)
        theme.notifier().changed.connect(self.update)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        p = theme.current()
        painter.setBrush(theme.qcolor(p.accent))
        painter.drawRoundedRect(QRectF(0, 0, 48, 48), 16, 16)
        painter.drawPixmap(12, 12, icons.pixmap("leaf", p.on_accent, 24, 2.2))


class Backdrop(QWidget):
    """The window's background: a blurred, toned photo of the greenhouse bed (one
    for each theme, made in advance so nothing is blurred while running), and the
    soft shadows under the floating pieces of the shell."""

    def __init__(self):
        super().__init__()
        self.setObjectName("content")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.floating: list[tuple[QWidget, float]] = []     # (widget, corner radius)
        self._images: dict[str, QPixmap] = {}
        self._scaled: tuple | None = None
        self._shadows: dict = {}
        theme.notifier().changed.connect(self.update)

    def _image(self) -> QPixmap | None:
        name = theme.current().name
        if name not in self._images:
            self._images[name] = QPixmap(str(ASSETS / f"backdrop_{name}.jpg"))
        image = self._images[name]
        return None if image.isNull() else image

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p = theme.current()
        painter.fillRect(self.rect(), theme.qcolor(p.bg))
        image = self._image()
        if image is not None:
            key = (p.name, self.width(), self.height())
            if self._scaled is None or self._scaled[0] != key:
                scaled = image.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                      Qt.TransformationMode.SmoothTransformation)
                self._scaled = (key, scaled)
            scaled = self._scaled[1]
            painter.drawPixmap((self.width() - scaled.width()) // 2, (self.height() - scaled.height()) // 2,
                               scaled)
        for widget, radius in self.floating:
            if not widget.isVisible():
                continue
            top_left = widget.mapTo(self, QPoint(0, 0))
            size = widget.size()
            blur, distance = (40, 22) if radius > 30 and size.height() > 300 else (22, 10)
            key = (p.name, size.width(), size.height(), radius)
            if key not in self._shadows:
                if len(self._shadows) > 24:
                    self._shadows.clear()
                self._shadows[key] = shadow_pixmap(size.width(), size.height(), radius, blur, distance,
                                                   p.shade)
            pad = blur + distance
            painter.drawPixmap(top_left.x() - pad, top_left.y() - pad, self._shadows[key])


class Pill(QFrame):
    """A rounded label in the top bar; clickable when it leads somewhere."""
    clicked = Signal()

    def __init__(self, quiet: bool = False):
        super().__init__()
        self.setObjectName("pillQuiet" if quiet else "pill")
        self.setFixedHeight(40)
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(14, 0, 14, 0)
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
        self.text.setText(f"{now:%a} {now.day} {now:%b} · {now:%H:%M}")
        self.icon.setPixmap(icons.pixmap("clock", theme.current().tx2, 17))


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

        central = self.backdrop = Backdrop()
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

        # left: the floating navigation capsule
        sidebar_host = self.sidebar_host = QWidget()
        sidebar_host.setObjectName("sidebarHost")
        sidebar_host.setFixedWidth(104)
        host_layout = QVBoxLayout(sidebar_host)
        host_layout.setContentsMargins(28, 16, 0, 16)
        host_layout.addStretch(1)
        self.nav_rail = self._build_sidebar()
        host_layout.addWidget(self.nav_rail)
        host_layout.addStretch(1)
        layout.addWidget(sidebar_host)

        # right: the glass window with the page, and the floating status bar under it
        right = QWidget()
        self.column = column = QVBoxLayout(right)
        column.setContentsMargins(32, 30, 36, 18)
        column.setSpacing(0)
        self.window_frame = QFrame()
        self.window_frame.setObjectName("window")
        frame_layout = QVBoxLayout(self.window_frame)
        frame_layout.setContentsMargins(2, 2, 2, 2)
        frame_layout.addWidget(self.pages)
        column.addWidget(self.window_frame, 1)
        self.top_bar = self._build_top_bar()          # kept under its old name: the status bar
        column.addWidget(self.top_bar)
        layout.addWidget(right, 1)
        self.pages.setStyleSheet("QStackedWidget { background: transparent; }")
        self.backdrop.floating = [(self.nav_rail, 38), (self.window_frame, 34), (self.status_bar, 28)]
        self._set_sections()

        self._buttons.button(0).setChecked(True)
        self.setProperty("data-theme", theme.current().name)
        theme.notifier().changed.connect(self._theme_changed)
        self.live_feed.changed.connect(self._refresh_bed)
        self.live_feed.ticked.connect(self._refresh_bed)
        self._refresh_bed()

    # ---- construction ----------------------------------------------------------------

    def _build_sidebar(self) -> QWidget:
        """The navigation capsule: the logo, then one round icon button per page,
        grouped by section with thin rules between the groups."""
        rail = QFrame()
        rail.setObjectName("navRail")
        rail.setFixedWidth(76)
        column = QVBoxLayout(rail)
        column.setContentsMargins(12, 14, 12, 14)
        column.setSpacing(6)
        self.logo = Logo()
        column.addWidget(self.logo, 0, Qt.AlignmentFlag.AlignHCenter)
        column.addSpacing(8)

        self._buttons = QButtonGroup(self)
        self._nav: list[tuple[QPushButton, str, str, str]] = []   # button, icon, section, title
        index = 0
        for number, (heading, section, entries) in enumerate(NAVIGATION):
            if number:
                rule = QFrame()
                rule.setObjectName("navRule")
                rule.setFixedSize(32, 1)
                column.addWidget(rule, 0, Qt.AlignmentFlag.AlignHCenter)
            for title, attribute, icon_name in entries:
                self.pages.addWidget(getattr(self, attribute))
                button = QPushButton()
                button.setObjectName("navIcon")
                button.setFixedSize(52, 52)
                button.setIconSize(QSize(22, 22))
                button.setToolTip(title)
                button.setAccessibleName(title)
                button.setCheckable(True)
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.clicked.connect(lambda _=False, i=index: self.show_page(i))
                self._buttons.addButton(button, index)
                column.addWidget(button, 0, Qt.AlignmentFlag.AlignHCenter)
                self._nav.append((button, icon_name, section, title))
                index += 1

        # the crop and the rig, as the logo's tooltip
        self.bed_age = label("")
        self.rig_text = label("")
        self.rig_dot = StatusDot(7)
        readings = self.session.readings
        self._recorded = ""
        if len(readings):
            first, last = readings["timestamp"].min(), readings["timestamp"].max()
            self._recorded = f"Recorded data: {first.day} {first:%b} – {last.day} {last:%b %Y}"
        self._paint_icons()
        return rail

    def _build_top_bar(self) -> QWidget:
        """The floating status bar under the window, with a grab handle above it."""
        area = QWidget()
        column = QVBoxLayout(area)
        column.setContentsMargins(0, 12, 0, 0)
        column.setSpacing(10)
        grab = QFrame()
        grab.setObjectName("grab")
        grab.setFixedSize(120, 6)
        column.addWidget(grab, 0, Qt.AlignmentFlag.AlignHCenter)
        bar = self.status_bar = QFrame()
        bar.setObjectName("floatBar")
        bar.setFixedHeight(56)
        row = QHBoxLayout(bar)
        row.setContentsMargins(8, 0, 8, 0)
        row.setSpacing(4)
        self.crumb = label("", "crumb", rich=True)           # the page's place, for tests and tooltips
        self.crumb.setVisible(False)
        self.live_pill = LivePill(self.live_feed)
        self.live_pill.clicked.connect(lambda: self.show_page(self.pages.indexOf(self.dashboard)))
        row.addWidget(self.live_pill)
        row.addWidget(self._bar_rule())
        self.clock = ClockPill()
        row.addWidget(self.clock)
        row.addWidget(self._bar_rule())
        self.theme_switch = Segmented([(theme.LIGHT, "Light", "sun"), (theme.DARK, "Dark", "moon")],
                                      theme.current().name)
        self.theme_switch.setToolTip("Switch between the light and dark themes. The choice is remembered.")
        self.theme_switch.chosen.connect(self.set_theme)
        row.addWidget(self.theme_switch)
        column.addWidget(bar, 0, Qt.AlignmentFlag.AlignHCenter)
        return area

    @staticmethod
    def _bar_rule() -> QFrame:
        rule = QFrame()
        rule.setObjectName("barRule")
        rule.setFixedSize(1, 24)
        return rule

    def _set_sections(self) -> None:
        """Each page's title gets its navigation section above it (MONITOR, ...)."""
        for button, _, section, title in self._nav:
            page = self.pages.widget(self._nav.index((button, _, section, title)))
            for header in page.findChildren(PageHeader):
                header.set_section(section)

    # ---- navigation ------------------------------------------------------------------

    def show_page(self, index: int) -> None:
        if index < 0:
            return
        self._buttons.button(index).setChecked(True)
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
        self.backdrop.update()

    def _paint_icons(self) -> None:
        p = theme.current()
        for button, icon_name, _, _ in self._nav:
            button.setIcon(icons.icon(icon_name, p.mu, p.accent, 22))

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
        lines = ["Buckwheat Twin", self.bed_age.text(), self.rig_text.text(), self._recorded]
        self.logo.setToolTip("\n".join(line for line in lines if line))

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
        """Full screen for the 3D twin: the navigation, the status bar and the glass
        window's frame step aside."""
        self.sidebar_host.setVisible(not on)
        self.top_bar.setVisible(not on)
        self.column.setContentsMargins(*((0, 0, 0, 0) if on else (32, 30, 36, 18)))
        self.window_frame.layout().setContentsMargins(*((0, 0, 0, 0) if on else (2, 2, 2, 2)))
        from .widgets import repolish
        repolish(self.window_frame, "windowBare" if on else "window")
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
