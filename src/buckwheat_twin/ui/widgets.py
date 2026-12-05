"""Reusable interface pieces in the design system's look: cards, card titles,
chips, gradient icon badges, availability rings, status dots, sparklines,
metric cards, page headers, segmented controls, a table bar column and a
spinner, plus the small animations.

Colours are always read from the current theme when painting, so every piece
follows a theme switch. Animations are short and never hold up data; they are
off when Windows' "Animation effects" setting is off, or with
animations = false under [ui] in config.toml.
"""

from __future__ import annotations

import math
import re

from PySide6.QtCore import (QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRect, QRectF, QSize, Qt, QTimer,
                            QVariantAnimation, Signal)
from PySide6.QtGui import (QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QGraphicsDropShadowEffect, QGraphicsEffect,
                               QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton,
                               QScrollArea, QSizePolicy, QStyledItemDelegate, QVBoxLayout, QWidget)

from . import icons, theme

_motion_override: bool | None = None


def set_motion(enabled: bool | None) -> None:
    """None follows Windows' setting; True or False forces it (config.toml)."""
    global _motion_override
    _motion_override = enabled


def motion_enabled() -> bool:
    if _motion_override is not None:
        return _motion_override
    if QApplication.instance() is None:
        return False
    try:
        return bool(QApplication.isEffectEnabled(Qt.UIEffect.UI_General))
    except (AttributeError, TypeError):
        return True


def fade_in(widget: QWidget, milliseconds: int = 170) -> None:
    """Fade a widget in. The effect is removed afterwards so it costs nothing."""
    if not motion_enabled() or not widget.isVisible():
        return
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(0.0)
    widget.setGraphicsEffect(effect)
    animation = QPropertyAnimation(effect, b"opacity", widget)
    animation.setDuration(milliseconds)
    animation.setStartValue(0.0)
    animation.setEndValue(1.0)
    animation.setEasingCurve(QEasingCurve.Type.OutCubic)
    animation.finished.connect(lambda: widget.setGraphicsEffect(None))
    animation.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)


def cross_fade(host: QWidget, change, milliseconds: int = 220) -> None:
    """Run change() under a snapshot of host that then fades away, so a page or
    theme switch dissolves instead of jumping. Nothing is held up meanwhile."""
    if not motion_enabled() or not host.isVisible():
        change()
        return
    overlay = QLabel(host)
    overlay.setPixmap(host.grab())
    overlay.setGeometry(host.rect())
    overlay.show()
    overlay.raise_()
    change()
    effect = QGraphicsOpacityEffect(overlay)
    overlay.setGraphicsEffect(effect)
    animation = QPropertyAnimation(effect, b"opacity", overlay)
    animation.setDuration(milliseconds)
    animation.setStartValue(1.0)
    animation.setEndValue(0.0)
    animation.setEasingCurve(QEasingCurve.Type.InOutQuad)
    animation.finished.connect(overlay.deleteLater)
    animation.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)


def discard(widget: QWidget) -> None:
    """Remove a widget now: hidden and detached at once, deleted when Qt is ready,
    so it never shows as a ghost in the meantime."""
    widget.hide()
    widget.setParent(None)
    widget.deleteLater()


def clear_layout(layout) -> None:
    """Remove every widget and nested layout from a layout."""
    while layout.count():
        item = layout.takeAt(0)
        if item.widget() is not None:
            discard(item.widget())
        elif item.layout() is not None:
            clear_layout(item.layout())


def repolish(widget: QWidget, name: str) -> None:
    """Change a widget's object name (its style sheet class) and restyle it."""
    if widget.objectName() != name:
        widget.setObjectName(name)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


# ---- text pieces ---------------------------------------------------------------------

def label(text: str = "", name: str = "", wrap: bool = False, rich: bool = False) -> QLabel:
    widget = QLabel(text)
    if name:
        widget.setObjectName(name)
    widget.setWordWrap(wrap)
    if rich:
        widget.setTextFormat(Qt.TextFormat.RichText)
    return widget


CHIP_TOOLTIPS = {
    "Observed": "Recorded by the greenhouse rig.",
    "Live": "Read from the greenhouse Raspberry Pi while the application is open.",
    "Predicted": "Output of models trained on the recorded data, shown with their measured error.",
    "Simulated": "Computed from rules with assumed parameters. Not a measurement or a prediction.",
    "Manual": "Entered by a person, not recorded by the rig.",
}


class DotChip(QLabel):
    """A quiet rounded tag; its status colour is only a small dot before the text
    (glass theme: calm colours, the word carries the meaning)."""

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        name = self.objectName()
        kind = name[6:] if name.startswith("status") else name[4:] if name.startswith("chip") else ""
        token = theme.STATUS_DOT.get(kind)
        if not token or not self.text():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.qcolor(theme.colour(token)))
        painter.drawEllipse(QPointF(13.5, self.height() / 2), 3.6, 3.6)


def chip(text: str, kind: str = "") -> QLabel:
    """A small rounded label saying what kind of value is shown (Observed, ...)."""
    kind = kind or text
    widget = DotChip(text)
    widget.setObjectName(f"chip{kind}" if kind in CHIP_TOOLTIPS else "chip")
    if kind in CHIP_TOOLTIPS:
        widget.setToolTip(CHIP_TOOLTIPS[kind])
    widget.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    return widget


STATUS_NAMES = {"good": "statusGood", "warning": "statusWarning", "critical": "statusCritical",
                "neutral": "statusNeutral", "info": "statusInfo", "accent": "statusAccent"}


def status_chip(text: str, level: str) -> QLabel:
    widget = DotChip(text)
    widget.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    set_status(widget, text, level)
    return widget


def set_status(widget: QLabel, text: str, level: str) -> None:
    widget.setText(text)
    repolish(widget, STATUS_NAMES.get(level, "statusNeutral"))


# ---- cards ---------------------------------------------------------------------------

class SoftShadow(QGraphicsEffect):
    """Spatial depth: one soft shadow below the surface, as if the card floated a
    little in front of the glass window. Drawn once per size and theme and cached."""

    _cache: dict = {}

    def __init__(self, parent=None, distance: int = 7, blur: int = 16, radius: float = 22):
        super().__init__(parent)
        self.distance, self.blur, self.radius = 4, 12, radius

    def boundingRectFor(self, rect: QRectF) -> QRectF:
        pad = self.distance + self.blur
        return rect.adjusted(-pad, -pad, pad, pad)

    def _shadow(self, width: int, height: int) -> QPixmap:
        p = theme.current()
        key = (width, height, p.name, self.distance, self.blur, self.radius)
        cached = SoftShadow._cache.get(key)
        if cached is not None:
            return cached
        pixmap = shadow_pixmap(width, height, self.radius, self.blur, self.distance, p.shade)
        if len(SoftShadow._cache) > 400:
            SoftShadow._cache.clear()
        SoftShadow._cache[key] = pixmap
        return pixmap

    def draw(self, painter: QPainter) -> None:
        rect = self.sourceBoundingRect(Qt.CoordinateSystem.LogicalCoordinates)
        if rect.width() > 4 and rect.height() > 4:
            pad = self.distance + self.blur
            painter.drawPixmap(int(rect.left()) - pad, int(rect.top()) - pad,
                               self._shadow(int(rect.width()), int(rect.height())))
        self.drawSource(painter)


def shadow_pixmap(width: int, height: int, radius: float, blur: int, distance: int, colour: str) -> QPixmap:
    """A soft shadow for a rounded rectangle of the given size, offset downwards by
    distance, padded by distance + blur on every side."""
    pad = distance + blur
    pixmap = QPixmap(width + 2 * pad, height + 2 * pad)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    base = theme.qcolor(colour)
    strength = base.alphaF()
    steps = max(6, blur // 2)
    for k in range(steps, 0, -1):
        grow = blur * k / steps
        share = (1 - k / (steps + 1)) ** 1.6
        c = QColor(base)
        c.setAlphaF(min(1.0, strength * share / steps * 2.6))
        painter.setBrush(c)
        painter.drawRoundedRect(QRectF(pad - grow * 0.6, pad + distance - grow * 0.6,
                                       width + grow * 1.2, height + grow * 1.2),
                                radius + grow * 0.6, radius + grow * 0.6)
    painter.end()
    return pixmap


class Card(QFrame):
    """A rounded card raised out of the page (soft-UI shadows)."""

    def __init__(self, shadow: bool = True):
        super().__init__()
        self.setObjectName("card")
        self._wants_shadow = shadow
        self._paint_shadow()
        theme.notifier().changed.connect(self._paint_shadow)

    def _paint_shadow(self) -> None:
        """The soft shadow is drawn by the page behind the card (see PageScroll), from a
        cached picture, instead of by a graphics effect that re-rendered the whole card
        on every repaint."""
        self.casts_shadow = bool(self._wants_shadow and theme.current().shadow)
        if self.parentWidget() is not None:
            self.parentWidget().update()

    def set_selected(self, selected: bool) -> None:
        repolish(self, "cardSelected" if selected else "card")


def card(margins: tuple[int, int, int, int] = (18, 16, 18, 16), spacing: int = 10,
         horizontal: bool = False, shadow: bool = True) -> tuple[Card, QVBoxLayout | QHBoxLayout]:
    frame = Card(shadow)
    layout = QHBoxLayout(frame) if horizontal else QVBoxLayout(frame)
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    return frame, layout


def card_title(title: str, badge: tuple[str, str] | None = None, note: str = "",
               right: list[QWidget] | None = None) -> QHBoxLayout:
    """A card's title row: optional icon badge, title, muted note, and right-hand pieces."""
    row = QHBoxLayout()
    row.setSpacing(10)
    if badge is not None:
        row.addWidget(Badge(badge[0], badge[1], small=True))
    heading = label(title, "cardTitle")
    row.addWidget(heading)
    if note:
        row.addWidget(label(note, "cardTitleNote"))
    row.addStretch(1)
    for widget in right or []:
        row.addWidget(widget)
    row.title = heading
    return row


class PageHeader(QWidget):
    """Title with its value-kind chips, a one-line description, and page actions on the right."""

    def __init__(self, title: str, note: str = "", chips: tuple[str, ...] = ()):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(16)
        text = QVBoxLayout()
        text.setSpacing(4)
        self.section = label("", "crumbSmall")
        self.section.setVisible(False)
        text.addWidget(self.section)
        heading = QHBoxLayout()
        heading.setSpacing(12)
        self.title = label(title, "pageTitle")
        heading.addWidget(self.title)
        self.chips = []          # value-kind labels are not shown
        for widget in self.chips:
            heading.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)
        heading.addStretch(1)
        text.addLayout(heading)
        self.note = label(note, "pageNote", wrap=True)
        self.note.setVisible(bool(note))
        text.addWidget(self.note)
        row.addLayout(text, 1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(10)
        row.addLayout(self.actions)
        row.setAlignment(self.actions, Qt.AlignmentFlag.AlignBottom)

    def set_section(self, text: str) -> None:
        """The navigation section above the title (MONITOR, ANALYSE, ...)."""
        self.section.setText(text.upper())
        self.section.setVisible(bool(text))


def page_layout(widget: QWidget) -> QVBoxLayout:
    """The page's content layout. Pages never scroll: they fill the window, and
    charts, tables and the 3D view take the height that is left. (A scrolling page
    whose cards re-wrap with its width can make Qt lay it out forever.)"""
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(30, 26, 30, 24)
    layout.setSpacing(16)
    return layout


class Segmented(QFrame):
    """A row of exclusive choices in a sunken pill (Light | Dark, view presets, periods)."""
    chosen = Signal(str)

    def __init__(self, choices: list[tuple[str, str, str | None]], current: str | None = None):
        """choices: (key, text, icon name or None)."""
        super().__init__()
        self.setObjectName("seg")
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        row = QHBoxLayout(self)
        row.setContentsMargins(3, 3, 3, 3)
        row.setSpacing(2)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self.buttons: dict[str, QPushButton] = {}
        self._icons = {}
        for key, text, icon_name in choices:
            button = QPushButton(("  " if icon_name else "") + text)
            button.setObjectName("segButton")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, k=key: self.chosen.emit(k))
            self._group.addButton(button)
            row.addWidget(button)
            self.buttons[key] = button
            self._icons[key] = icon_name
        if current in self.buttons:
            self.buttons[current].setChecked(True)
        self.paint_icons()
        theme.notifier().changed.connect(self.paint_icons)

    def set_current(self, key: str | None) -> None:
        if key in self.buttons:
            self.buttons[key].setChecked(True)
        else:
            self._group.setExclusive(False)
            for button in self.buttons.values():
                button.setChecked(False)
            self._group.setExclusive(True)
        self.paint_icons()

    def current(self) -> str | None:
        for key, button in self.buttons.items():
            if button.isChecked():
                return key
        return None

    def paint_icons(self) -> None:
        p = theme.current()
        for key, button in self.buttons.items():
            name = self._icons.get(key)
            if name:
                button.setIcon(icons.icon(name, p.mu, p.seg_on_tx, 15))


# ---- graphics ------------------------------------------------------------------------

class Badge(QWidget):
    """A round gradient badge in a metric's colour, with a white line icon or a letter."""

    def __init__(self, icon_name: str, colour: str, small: bool = False, size: int | None = None):
        super().__init__()
        self.icon_name, self.colour_name = icon_name, colour
        self._size = size or (34 if small else 46)
        self.setFixedSize(self._size + 10, self._size + 10)
        theme.notifier().changed.connect(self.update)

    def set_badge(self, icon_name: str, colour: str) -> None:
        self.icon_name, self.colour_name = icon_name, colour
        self.update()

    def paintEvent(self, event) -> None:
        """A rounded square in a light tint of the accent with the icon in the accent
        (glass theme: one calm colour for every badge)."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        p = theme.current()
        accent = theme.qcolor(p.accent)
        side = self._size - 4
        box = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)
        tint = QColor(accent)
        tint.setAlphaF(0.12 if not theme.is_dark() else 0.16)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(tint)
        painter.drawRoundedRect(box, side * 0.32, side * 0.32)
        if self.icon_name in ("N", "P", "K", "pH", "EC"):         # letters instead of an icon
            font = QFont(theme.FONT_FAMILY)
            font.setPixelSize(int(side * (0.42 if len(self.icon_name) == 1 else 0.34)))
            font.setWeight(QFont.Weight.Bold)
            painter.setFont(font)
            painter.setPen(accent)
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, self.icon_name)
        else:
            icon_side = int(side * 0.52)
            image = icons.pixmap(self.icon_name, p.accent, icon_side, 1.9)
            painter.drawPixmap(QPointF(box.center().x() - icon_side / 2, box.center().y() - icon_side / 2), image)


class Ring(QWidget):
    """An availability ring: a coloured arc for the share, with the percentage inside."""

    def __init__(self, size: int = 86, stroke: int = 9):
        super().__init__()
        self._size, self._stroke = size, stroke
        self.share, self.colour_name, self.text, self.subtext = 0.0, "amber", "", ""
        self.setFixedSize(size, size)
        theme.notifier().changed.connect(self.update)

    def set_value(self, share: float, colour: str, text: str | None = None, subtext: str = "") -> None:
        self.share, self.colour_name = max(0.0, min(share, 1.0)), colour
        self.text = f"{share:.0%}" if text is None else text
        self.subtext = subtext
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        p = theme.current()
        inset = self._stroke / 2 + 1
        rect = QRectF(inset, inset, self._size - 2 * inset, self._size - 2 * inset)
        track = QPen(theme.qcolor(p.grid) if not theme.is_dark() else QColor(255, 255, 255, 22),
                     self._stroke)
        painter.setPen(track)
        painter.drawEllipse(rect)
        arc = QPen(theme.qcolor(theme.colour(self.colour_name)), self._stroke)
        arc.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(arc)
        painter.drawArc(rect, 90 * 16, int(-360 * 16 * self.share))
        font = QFont(theme.FONT_FAMILY)
        font.setPixelSize(max(11, int(self._size / (5.6 if self.subtext and len(self.text) > 4 else 4.4))))
        font.setWeight(QFont.Weight.Bold)
        painter.setFont(font)
        painter.setPen(theme.qcolor(p.tx))
        if not self.subtext:
            painter.drawText(QRectF(0, 0, self._size, self._size), Qt.AlignmentFlag.AlignCenter, self.text)
            return
        painter.drawText(QRectF(0, 0, self._size, self._size * 0.56), Qt.AlignmentFlag.AlignHCenter
                         | Qt.AlignmentFlag.AlignBottom, self.text)
        small = QFont(theme.FONT_FAMILY)
        small.setPixelSize(max(10, int(self._size / 9.5)))
        small.setWeight(QFont.Weight.DemiBold)
        painter.setFont(small)
        painter.setPen(theme.qcolor(p.mu))
        painter.drawText(QRectF(0, self._size * 0.58, self._size, self._size * 0.3),
                         Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, self.subtext)


class StatusDot(QWidget):
    """A coloured dot with a soft halo. When pulsing (a live connection) the halo grows."""

    def __init__(self, size: int = 8):
        super().__init__()
        self._size = size
        self._colour = "slate"
        self._phase = 0.0
        self.setFixedSize(size * 2 + 6, size * 2 + 6)
        self._animation = QVariantAnimation(self)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.setDuration(1800)
        self._animation.setLoopCount(-1)
        self._animation.valueChanged.connect(self._step)
        theme.notifier().changed.connect(self.update)

    def set_state(self, colour: str, pulsing: bool) -> None:
        """colour: a theme token name (green, amber, red, slate) or a colour value."""
        self._colour = colour
        if pulsing and motion_enabled():
            if self._animation.state() != QVariantAnimation.State.Running:
                self._animation.start()
        else:
            self._animation.stop()
            self._phase = 0.0
        self.update()

    @property
    def pulsing(self) -> bool:
        return self._animation.state() == QVariantAnimation.State.Running

    def _step(self, value) -> None:
        self._phase = float(value)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = theme.qcolor(theme.colour(self._colour))
        centre = QPointF(self.width() / 2, self.height() / 2)
        radius = self._size / 2
        halo = QColor(c)
        grown = radius + 3 + radius * 0.9 * self._phase
        halo.setAlphaF(0.22 * (1 - self._phase) if self._phase else 0.22)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(halo)
        painter.drawEllipse(centre, grown, grown)
        painter.setBrush(c)
        painter.drawEllipse(centre, radius, radius)


class Spinner(QWidget):
    """A small turning arc for work in progress (connecting, training, measuring)."""

    def __init__(self, size: int = 16):
        super().__init__()
        self.setFixedSize(size, size)
        self._angle = 0
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._turn)
        self.setVisible(False)

    def start(self) -> None:
        self.setVisible(True)
        if motion_enabled():
            self._timer.start()

    def stop(self) -> None:
        self._timer.stop()
        self.setVisible(False)

    def _turn(self) -> None:
        self._angle = (self._angle + 8) % 360
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        p = theme.current()
        rect = QRectF(2, 2, self.width() - 4, self.height() - 4)
        painter.setPen(QPen(theme.qcolor(p.line2), 2))
        painter.drawEllipse(rect)
        pen = QPen(theme.qcolor(p.accent), 2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawArc(rect, -self._angle * 16, 100 * 16)


class Sparkline(QWidget):
    """Recent values as a line with a fading area under it and the latest point
    marked. It draws only the real values it is given; with fewer than two, nothing."""

    def __init__(self, height: int = 64):
        super().__init__()
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._values: list[float] = []
        self.colour_name = "blue"
        self.muted = False
        theme.notifier().changed.connect(self.update)

    def set_values(self, values: list[float], colour: str | None = None) -> None:
        self._values = [v for v in values if v is not None and not math.isnan(v)]
        if colour:
            self.colour_name = colour
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(260, self.height())

    def paintEvent(self, event) -> None:
        values = self._values
        if len(values) < 2:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        low, high = min(values), max(values)
        span = high - low
        width, height = self.width() - 8, self.height() - 10
        top = 5
        points = [QPointF(2 + width * i / (len(values) - 1),
                          top + (height - (v - low) / span * height if span else height / 2))
                  for i, v in enumerate(values)]
        c = theme.qcolor(theme.current().mu2 if self.muted else theme.colour(self.colour_name))
        area = QPainterPath(QPointF(points[0].x(), self.height()))
        for point in points:
            area.lineTo(point)
        area.lineTo(QPointF(points[-1].x(), self.height()))
        fill = QLinearGradient(0, top, 0, self.height())
        start = QColor(c)
        start.setAlphaF(0.16)
        end = QColor(c)
        end.setAlphaF(0.0)
        fill.setColorAt(0, start)
        fill.setColorAt(1, end)
        painter.fillPath(area, fill)
        line = QPainterPath(points[0])
        for point in points[1:]:
            line.lineTo(point)
        pen = QPen(c, 2)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawPath(line)
        painter.setPen(QPen(QColor("#ffffff"), 1.5))
        painter.setBrush(c)
        painter.drawEllipse(points[-1], 3.5, 3.5)


class MetricCard(Card):
    """One live reading: badge, name, value with unit, the readings received since
    the application opened, and a footer with the reading time and the recorded range."""

    def __init__(self, title: str, unit: str, icon_name: str, colour: str, tooltip: str = "",
                 compact: bool = False, mini: bool = False):
        """compact: a smaller card with the name and value only (soil readings);
        mini: the same as a soft inset tile inside another card (soil chemistry)."""
        super().__init__(shadow=not mini)
        compact = compact or mini
        self.compact = compact
        if mini:
            self.setObjectName("inset")
        self.setMinimumWidth(140 if compact else 190)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*((16, 12, 16, 12) if compact else (18, 16, 18, 12)))
        layout.setSpacing(4 if compact else 6)
        top = QHBoxLayout()
        top.setSpacing(10)
        self.badge = Badge(icon_name, colour, size=36)
        top.addWidget(self.badge)
        self.badge.setVisible(not compact)
        self.title = label(re.sub(r"\bPH\b", "pH", title.upper()), "metricLabel")
        if tooltip:
            self.title.setToolTip(tooltip)
        top.addWidget(self.title, 1)
        self.flag = status_chip("", "neutral")
        self.flag.setVisible(False)
        top.addWidget(self.flag)
        layout.addLayout(top)
        value_row = QHBoxLayout()
        value_row.setSpacing(6)
        self.value = label("–", "metricValue")
        self.value.setProperty("compact", compact)
        self.value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        value_row.addWidget(self.value, 0, Qt.AlignmentFlag.AlignBaseline)
        self.unit = label(unit, "metricUnit")
        value_row.addWidget(self.unit, 0, Qt.AlignmentFlag.AlignBaseline)
        value_row.addStretch(1)
        layout.addLayout(value_row)
        self.spark = Sparkline(52)
        self.spark.colour_name = colour
        layout.addWidget(self.spark)
        self.spark.setVisible(not compact)
        foot = QHBoxLayout()
        foot.setSpacing(6)
        self.time_dot = StatusDot(7)
        foot.addWidget(self.time_dot)
        self.time = label("", "caption")
        foot.addWidget(self.time)
        foot.addStretch(1)
        self.context = label("", "faint")
        foot.addWidget(self.context)
        layout.addLayout(foot)
        for widget in (self.time_dot, self.time, self.context):
            widget.setVisible(not compact)
        if compact:
            self.setToolTip(tooltip)

    def set_value(self, text: str, muted: bool) -> None:
        self.value.setText(text)
        repolish(self.value, "metricValueMuted" if muted else "metricValue")
        self.spark.muted = muted
        self.spark.update()

    def set_flag(self, text: str, level: str) -> None:
        self.flag.setVisible(bool(text))
        if text:
            set_status(self.flag, text, level)


class BarDelegate(QStyledItemDelegate):
    """A table column drawn as a small progress bar followed by the percentage text."""

    def __init__(self, colour: str = "amber", parent=None):
        super().__init__(parent)
        self.colour_name = colour

    def paint(self, painter, option, index) -> None:
        text = str(index.data() or "")
        try:
            share = float(text.rstrip("%")) / 100
        except ValueError:
            super().paint(painter, option, index)
            return
        p = theme.current()
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = option.rect
        bar = QRectF(rect.left() + 10, rect.center().y() - 3, max(30, min(110, rect.width() - 64)), 6)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.qcolor(p.grid) if not theme.is_dark() else QColor(255, 255, 255, 20))
        painter.drawRoundedRect(bar, 3, 3)
        painter.setBrush(theme.qcolor(theme.colour(self.colour_name)))
        painter.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * max(0.0, min(share, 1.0)),
                                       bar.height()), 3, 3)
        painter.setPen(theme.qcolor(p.tx2))
        painter.drawText(QRectF(bar.right() + 8, rect.top(), 48, rect.height()),
                         Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
        painter.restore()

    def sizeHint(self, option, index) -> QSize:
        return QSize(190, 34)


class FlowGrid(QWidget):
    """Cards in equal columns that wrap: as many columns as fit at min_width each,
    up to max_columns, so narrow windows get fewer, wider cards instead of clipping."""

    def __init__(self, min_width: int = 250, max_columns: int = 4, spacing: int = 16,
                 allowed: tuple[int, ...] | None = None):
        """allowed: the column counts that may be used (for example 4, 2, 1 so four
        cards never wrap as three and one); any count up to max_columns if None."""
        super().__init__()
        self._allowed = sorted(allowed or range(1, max_columns + 1), reverse=True)
        from PySide6.QtWidgets import QGridLayout

        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(spacing)
        self._items: list[QWidget] = []
        self._min_width, self._max_columns, self._spacing = min_width, max_columns, spacing
        self._columns = 0

    def add(self, widget: QWidget) -> None:
        self._items.append(widget)
        self._place(self._columns or self._max_columns, force=True)

    def _place(self, columns: int, force: bool = False) -> None:
        if columns == self._columns and not force:
            return
        self._columns = columns
        for widget in self._items:
            self._grid.removeWidget(widget)
        for column in range(self._max_columns):
            self._grid.setColumnStretch(column, 1 if column < columns else 0)
        index = 0
        for widget in self._items:
            hidden = widget.isHidden() and widget.testAttribute(Qt.WidgetAttribute.WA_WState_ExplicitShowHide)
            if not hidden:
                self._grid.addWidget(widget, index // columns, index % columns)
                index += 1
            else:
                self._grid.addWidget(widget, 999, 0)
        self.updateGeometry()

    def minimumSizeHint(self) -> QSize:
        """Narrow enough for one column: the grid wraps instead of forcing the page wider."""
        widest = max((w.minimumSizeHint().width() for w in self._items), default=0)
        height = self.heightForWidth(self.width()) if self.width() > 0 else self._grid.minimumSize().height()
        return QSize(widest, max(height, self._grid.minimumSize().height()))

    def sizeHint(self) -> QSize:
        return self.minimumSizeHint()

    def heightForWidth(self, width: int) -> int:
        """The grid's height at this width: the cards wrapped into the columns that fit,
        each row as tall as its tallest card (wrapped text included)."""
        fits = max(1, (width + self._spacing) // (self._min_width + self._spacing))
        columns = next((c for c in self._allowed if c <= fits), self._allowed[-1])
        shown = [w for w in self._items
                 if not (w.isHidden() and w.testAttribute(Qt.WidgetAttribute.WA_WState_ExplicitShowHide))]
        if not shown:
            return 0
        column_width = max(1, (width - self._spacing * (columns - 1)) // columns)
        total, rows = 0, 0
        for start in range(0, len(shown), columns):
            row = shown[start:start + columns]
            heights = []
            for item in row:
                if item.hasHeightForWidth():
                    heights.append(max(item.heightForWidth(column_width), item.minimumSizeHint().height()))
                else:
                    heights.append(item.minimumSizeHint().height())
            total += max(heights)
            rows += 1
        return total + self._spacing * (rows - 1)

    def relayout(self) -> None:
        """Call after showing or hiding cards so the rest close up."""
        self._place(self._columns or self._max_columns, force=True)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        width = event.size().width()
        fits = max(1, (width + self._spacing) // (self._min_width + self._spacing))
        self._place(next((c for c in self._allowed if c <= fits), self._allowed[-1]))
        height = self.heightForWidth(width)
        if height != getattr(self, "_last_height", None):       # wrapped text changed the rows' height
            self._last_height = height
            QTimer.singleShot(0, self.updateGeometry)


_SHADOWS: dict = {}


class PageScroll(QScrollArea):
    """Holds a page so that it scrolls up and down instead of being squeezed when the
    window is smaller than the page's content. The page always gets the full width
    first (so pages that rearrange themselves when narrow can do so); only when it
    still cannot fit does a sideways scroll bar appear."""

    def __init__(self, page: QWidget):
        super().__init__()
        self.page = page
        self.setObjectName("pageScroll")
        self.setWidgetResizable(False)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.viewport().setAutoFillBackground(False)
        from PySide6.QtWidgets import QLayout
        page.layout().setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.setWidget(page)
        page.installEventFilter(self)
        self._fitting = False
        self._cards: list | None = None
        self._fit_queued = False
        self._fitted_width = -1

    def eventFilter(self, watched, event) -> bool:
        from PySide6.QtCore import QEvent
        if watched is self.page:
            kind = event.type()
            if kind == QEvent.Type.LayoutRequest:
                self._cards = None
                if not self._fit_queued:
                    self._fit_queued = True
                    QTimer.singleShot(0, self._fit)
            elif kind == QEvent.Type.Paint:
                self._paint_shadows(event)
        return super().eventFilter(watched, event)

    def _paint_shadows(self, event) -> None:
        """Soft shadows under the page's cards, painted once per frame from cached
        pictures before the cards themselves are drawn."""
        if self._cards is None:
            self._cards = list(self.page.findChildren(Card))
        painter = None
        clip = event.rect()
        p = theme.current()
        pad = 16
        for card_widget in self._cards:
            try:
                if not getattr(card_widget, "casts_shadow", False) or not card_widget.isVisible():
                    continue
                top_left = card_widget.mapTo(self.page, QPoint(0, 0))
            except RuntimeError:            # deleted meanwhile
                self._cards = None
                continue
            size = card_widget.size()
            if not clip.intersects(QRect(top_left.x() - pad, top_left.y() - pad, size.width() + 2 * pad,
                                         size.height() + 2 * pad)):
                continue
            if painter is None:
                painter = QPainter(self.page)
            key = (size.width(), size.height(), p.name)
            pixmap = _SHADOWS.get(key)
            if pixmap is None:
                if len(_SHADOWS) > 300:
                    _SHADOWS.clear()
                pixmap = shadow_pixmap(size.width(), size.height(), 22, 12, 4, p.shade)
                _SHADOWS[key] = pixmap
            painter.drawPixmap(top_left.x() - pad, top_left.y() - pad, pixmap)
        if painter is not None:
            painter.end()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        self._fit_queued = False
        if self._fitting:
            return
        self._fitting = True
        try:
            view = self.viewport().size()
            width = view.width()
            layout = self.page.layout()
            if width != self._fitted_width:            # a new width: the page may rearrange itself
                self._fitted_width = width
                old = self.page.size()
                self.page.resize(width, max(self.page.height(), 1))
                from PySide6.QtGui import QResizeEvent
                QApplication.sendEvent(self.page, QResizeEvent(self.page.size(), old))
                layout.invalidate()
                layout.activate()
            width = max(view.width(), self.page.minimumSizeHint().width())
            if layout.hasHeightForWidth():
                height = layout.totalHeightForWidth(width)
            else:
                height = self.page.minimumSizeHint().height()
            self.page.resize(width, max(view.height(), height))
        finally:
            self._fitting = False
