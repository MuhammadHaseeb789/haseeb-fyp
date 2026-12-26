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
                         Scenario Lab          predictive scenario analysis (growth model), the
                                               rule-based scenario engine and its 3D bed
                         Flowers & Yield       flowers in the photos and the seed yield
                         3D Digital Twin       the walk-in greenhouse

The navigation capsule runs down the left side: one icon per page (the page
name is its tooltip, and above each page's title), and at its foot the live
connection, the time and the Light | Dark switch. Each page scrolls when the
window is smaller than its content, so nothing is squeezed. The logo's tooltip gives the crop's day
after sowing (manual sowing date) and whether the rig is answering.
"""

from __future__ import annotations

from datetime import datetime

import pandas as pd
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QMainWindow,
                               QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget)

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
from .widgets import PageHeader, PageScroll, StatusDot, cross_fade, label, shadow_pixmap

SHELL_MARGINS = (28, 24, 28, 24)
UNSCROLLED = {"twin", "scenario_lab"}      # pages with a 3D view, or scrolling parts of their own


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


class RailButton(QPushButton):
    """A round button at the foot of the navigation capsule."""

    def __init__(self, tooltip: str):
        super().__init__()
        self.setObjectName("navIcon")
        self.setFixedSize(44, 44)
        self.setIconSize(QSize(20, 20))
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)


class LivePill(RailButton):
    """The live connection at a glance: a signal icon with a coloured dot (green:
    live, amber: offline, grey: not set up). The tooltip says it in words; a click
    opens Live Monitoring."""
    clicked_live = Signal()

    def __init__(self, feed: LiveFeed):
        super().__init__("Live connection")
        self.feed = feed
        self.text = label("")                   # the words, also shown as the tooltip
        self.colour = "slate"
        feed.changed.connect(self.refresh)
        feed.ticked.connect(self.refresh)
        theme.notifier().changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        text, colour, _ = connection_text(self.feed)
        self.text.setText(text)
        self.colour = colour
        self.setToolTip(f"{text}\nClick to open Live Monitoring")
        p = theme.current()
        self.setIcon(icons.icon("wifi" if colour == "green" else "wifioff", p.mu, p.accent, 20))
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        p = theme.current()
        painter.setPen(theme.qcolor(p.card) if theme.is_dark() else Qt.GlobalColor.white)
        painter.setBrush(theme.qcolor(theme.colour(self.colour)))
        painter.drawEllipse(QPointF(self.width() - 13, 13), 4.5, 4.5)


class CloudPill(RailButton):
    """The cloud copy (Cloudflare R2) at a glance: a cloud with a coloured dot (green:
    up to date, blue: checking or new data waiting, amber: could not be read). A click
    checks now, or restarts the application when newer readings are waiting."""

    def __init__(self, feed):
        super().__init__("Cloud copy")
        self.feed = feed
        self.colour = "slate"
        feed.changed.connect(self.refresh)
        theme.notifier().changed.connect(self.refresh)
        self.clicked.connect(self._clicked)
        self.refresh()

    def refresh(self) -> None:
        from .cloud_feed import CHECKING, FAILED, SYNCED
        state = self.feed.state
        self.colour = ("blue" if self.feed.new_data or state == CHECKING else "amber" if state == FAILED
                       else "green" if state == SYNCED else "slate")
        hint = ("Click to restart and load them" if self.feed.new_data else "Click to check now")
        self.setToolTip(f"{self.feed.text}\n{hint}")
        p = theme.current()
        self.setIcon(icons.icon("cloud", p.mu, p.accent, 20))
        self.update()

    def _clicked(self) -> None:
        if self.feed.new_data:
            from PySide6.QtWidgets import QMessageBox
            from .cloud_feed import restart_application
            answer = QMessageBox.question(
                self.window(), "Newer data downloaded",
                "Newer readings were downloaded from the cloud copy. Restart the application now to load them?")
            if answer == QMessageBox.StandardButton.Yes:
                restart_application()
            return
        self.feed.check()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        p = theme.current()
        painter.setPen(theme.qcolor(p.card) if theme.is_dark() else Qt.GlobalColor.white)
        painter.setBrush(theme.qcolor(theme.colour(self.colour)))
        painter.drawEllipse(QPointF(self.width() - 13, 13), 4.5, 4.5)


class ClockPill(QWidget):
    """The time and today's date, as this computer's clock gives them."""

    def __init__(self):
        super().__init__()
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 2, 0, 2)
        column.setSpacing(0)
        self.time = label("", "railTime")
        self.date = label("", "railDate")
        for item in (self.time, self.date):
            item.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            column.addWidget(item)
        self.text = label("")
        self._timer = QTimer(self)
        self._timer.setInterval(15000)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()
        self.refresh()

    def refresh(self) -> None:
        now = datetime.now()
        self.time.setText(f"{now:%H:%M}")
        self.date.setText(f"{now.day} {now:%b}")
        self.text.setText(f"{now:%a} {now.day} {now:%b} · {now:%H:%M}")
        self.setToolTip(f"{now:%A} {now.day} {now:%B %Y}")


class ThemeToggle(RailButton):
    """Light | Dark in one round button: a moon in the light theme (click for dark),
    a sun in the dark theme (click for light)."""
    chosen = Signal(str)

    def __init__(self, current: str):
        super().__init__("Switch to the dark theme")
        self._current = current
        self.clicked.connect(lambda: self.chosen.emit(theme.LIGHT if self._current == theme.DARK else theme.DARK))
        self.set_current(current)

    def current(self) -> str:
        return self._current

    def set_current(self, name: str) -> None:
        self._current = name
        dark = name == theme.DARK
        self.setToolTip("Switch to the light theme" if dark else "Switch to the dark theme")
        p = theme.current()
        self.setIcon(icons.icon("sun" if dark else "moon", p.mu, p.accent, 20))


class MainWindow(QMainWindow):
    def __init__(self, session: Session, bridge_factory=None, live_feed: LiveFeed | None = None,
                 cloud_feed=None):
        """bridge_factory and live_feed let tests replace the embedded browser and
        the greenhouse connection with stand-ins. The live feed is started by
        start_live() (app.py does this), never by building the window. cloud_feed
        is the cloud copy's feed (ui/cloud_feed.py), when one is set up."""
        super().__init__()
        theme.follow(self)
        self.cloud_feed = cloud_feed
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
        self.pages.setStyleSheet("QStackedWidget { background: transparent; }")   # before the pages go in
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
        self.scenario_lab.opened.connect(lambda: self.show_page(self._index(self.scenario_lab)))
        self.scenario_lab.to_twin.connect(self._result_in_twin)
        self.twin.immersive.connect(self.set_immersive)
        from PySide6.QtGui import QKeySequence, QShortcut
        leave = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        leave.setContext(Qt.ShortcutContext.ApplicationShortcut)
        leave.activated.connect(lambda: self.twin._full and self.twin.set_full(False))
        self.timeline.show_day_in_3d.connect(self._show_day_in_3d)
        self.dashboard.sowing_changed.connect(self._sowing_changed)
        self.dashboard.open_page.connect(self._open_from_dashboard)
        self.dashboard.attach_crop(self.crop)

        # left: the floating navigation capsule
        sidebar_host = self.sidebar_host = QWidget()
        sidebar_host.setObjectName("sidebarHost")
        sidebar_host.setFixedWidth(104)
        host_layout = QVBoxLayout(sidebar_host)
        host_layout.setContentsMargins(24, 24, 0, 24)
        self.nav_rail = self._build_sidebar()
        host_layout.addWidget(self.nav_rail, 1)
        layout.addWidget(sidebar_host)

        # right: the glass window with the page, and the floating status bar under it
        right = QWidget()
        self.column = column = QVBoxLayout(right)
        column.setContentsMargins(*SHELL_MARGINS)
        column.setSpacing(0)
        self.window_frame = QFrame()
        self.window_frame.setObjectName("window")
        frame_layout = QVBoxLayout(self.window_frame)
        frame_layout.setContentsMargins(2, 2, 2, 2)
        frame_layout.addWidget(self.pages)
        column.addWidget(self.window_frame, 1)
        self.top_bar = QWidget()                     # the old status bar now lives in the capsule
        self.top_bar.setVisible(False)
        layout.addWidget(right, 1)
        self.backdrop.floating = [(self.nav_rail, 36), (self.window_frame, 34)]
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
        rail.setFixedWidth(72)
        column = QVBoxLayout(rail)
        column.setContentsMargins(10, 12, 10, 12)
        column.setSpacing(3)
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
                rule.setFixedSize(28, 1)
                column.addSpacing(3)
                column.addWidget(rule, 0, Qt.AlignmentFlag.AlignHCenter)
                column.addSpacing(3)
            for title, attribute, icon_name in entries:
                page = getattr(self, attribute)
                self.pages.addWidget(page if attribute in UNSCROLLED else PageScroll(page))
                button = QPushButton()
                button.setObjectName("navIcon")
                button.setFixedSize(46, 46)
                button.setIconSize(QSize(21, 21))
                button.setToolTip(title)
                button.setAccessibleName(title)
                button.setCheckable(True)
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.clicked.connect(lambda _=False, i=index: self._nav_clicked(i))
                self._buttons.addButton(button, index)
                column.addWidget(button, 0, Qt.AlignmentFlag.AlignHCenter)
                self._nav.append((button, icon_name, section, title))
                index += 1

        # at the foot of the capsule: the live connection, the time, Light | Dark
        column.addStretch(1)
        rule = QFrame()
        rule.setObjectName("navRule")
        rule.setFixedSize(28, 1)
        column.addWidget(rule, 0, Qt.AlignmentFlag.AlignHCenter)
        column.addSpacing(6)
        self.live_pill = LivePill(self.live_feed)
        self.live_pill.clicked.connect(lambda: self.show_page(self._index(self.dashboard)))
        column.addWidget(self.live_pill, 0, Qt.AlignmentFlag.AlignHCenter)
        self.cloud_pill = None
        if self.cloud_feed is not None and self.cloud_feed.enabled:
            self.cloud_pill = CloudPill(self.cloud_feed)
            column.addWidget(self.cloud_pill, 0, Qt.AlignmentFlag.AlignHCenter)
        self.clock = ClockPill()
        column.addWidget(self.clock, 0, Qt.AlignmentFlag.AlignHCenter)
        self.theme_switch = ThemeToggle(theme.current().name)
        self.theme_switch.chosen.connect(self.set_theme)
        column.addWidget(self.theme_switch, 0, Qt.AlignmentFlag.AlignHCenter)
        self.crumb = label("", "crumb", rich=True)
        self.crumb.setVisible(False)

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

    def _set_sections(self) -> None:
        """Each page's title gets its navigation section above it (MONITOR, ...)."""
        for button, _, section, title in self._nav:
            page = self.pages.widget(self._nav.index((button, _, section, title)))
            page = getattr(page, "page", page)
            for header in page.findChildren(PageHeader):
                header.set_section(section)

    # ---- navigation ------------------------------------------------------------------

    def _index(self, page: QWidget) -> int:
        """The stack position of a page (pages that scroll sit inside a PageScroll)."""
        for i in range(self.pages.count()):
            widget = self.pages.widget(i)
            if widget is page or getattr(widget, "page", None) is page:
                return i
        return -1

    def _nav_clicked(self, index: int) -> None:
        # opened from the side bar, the 3D twin shows the crop as it is now (a day picked
        # on another page, or a what-if result, stays until the side bar opens it again)
        if self.pages.widget(index) is self.twin and index != self.pages.currentIndex():
            self.twin.follow_today()
        self.show_page(index)

    def show_page(self, index: int) -> None:
        if index < 0:
            return
        self._buttons.button(index).setChecked(True)
        if index == self.pages.currentIndex():
            return
        page = self.pages.widget(index)
        if page is not self.twin and self.twin._full:
            self.twin.set_full(False)
        # switch at once: a fade would grab the whole page and repaint every chart for
        # each frame of the animation, which made switching feel slow
        self.pages.setCurrentIndex(index)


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
            button.setIcon(icons.icon(icon_name, p.mu, p.accent, 21))
        if hasattr(self, "live_pill"):
            self.live_pill.refresh()
            self.theme_switch.set_current(p.name)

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
        if self.cloud_feed is not None:
            self.cloud_feed.start()
        self.crop.start()
        self.forecasts.start_live_updates()
        if not self.session.store.has_forecasts():
            self.forecasts._train()          # first start: train the climate models in the background

    # ---- links between pages ---------------------------------------------------------

    def _open_from_dashboard(self, key: str) -> None:
        page = {"twin": self.twin, "history": self.history, "integrity": self.quality,
                "decisions": self.decisions}[key]
        self.show_page(self._index(page))

    def _result_in_twin(self, kind: str, result: dict) -> None:
        self.twin.show_result(kind, result)
        self.show_page(self._index(self.twin))

    def set_immersive(self, on: bool) -> None:
        """Full screen for the 3D twin: the navigation, the status bar and the glass
        window's frame step aside."""
        self.sidebar_host.setVisible(not on)
        self.column.setContentsMargins(*((0, 0, 0, 0) if on else SHELL_MARGINS))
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
        self.show_page(self._index(self.twin))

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
