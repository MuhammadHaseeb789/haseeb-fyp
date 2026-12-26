"""AI Decisions: what to do in the greenhouse now, each with its reasons.

The decisions come from analysis/decisions.py: the newest readings (live when
connected), the plant-science numbers of the last days, the climate forecast
model, the growth model and the flower count. Every card says what to do,
why (with the numbers), what it should bring, and how sure the advice is.
They are worked out again with every live reading.

Each card that asks for an action has three buttons: Done (it was done), Snooze
(remind me in 1 hour, 3 hours or tomorrow morning) and Not needed. The card is
then set aside for a while (see analysis/decision_log.py) and listed under
"Handled today" with the time, where it can be undone. A set-aside decision
comes back early if it becomes more urgent. Everything is kept in the
application database, so it survives a restart.

Under the cards, "Next 24 hours" shows the air temperature the forecast models
expect at the canopy, hour by hour (the model forecast for the first hours
when it starts from a current reading, the typical day of the recording after
that), with the actions placed at the hours they fit.
"""

from __future__ import annotations

import pandas as pd
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QMenu, QProgressBar, QPushButton, QVBoxLayout, QWidget

from ..analysis import decision_log
from ..analysis.decisions import Decision, decision_key
from . import icons, theme
from .crop import CropState
from .widgets import (Badge, Card, FlowGrid, PageHeader, card, card_title, clear_layout, label, page_layout,
                      set_status, status_chip)

LEVEL_TEXT = {"critical": "Act now", "warning": "Today", "info": "Suggested", "good": "On track"}
LEVEL_COLOUR = {"critical": "red", "warning": "amber", "info": "blue", "good": "green"}
TILE_OFFSETS = (1, 2, 3, 4, 6, 8, 12, 16, 20, 23)      # hours from now shown in "Next 24 hours"


def _when(moment: pd.Timestamp, now: pd.Timestamp) -> str:
    """A time of day, with the day when it is not today."""
    if moment.normalize() == now.normalize():
        return f"{moment:%H:%M}"
    if moment.normalize() == now.normalize() + pd.Timedelta(days=1):
        return f"tomorrow {moment:%H:%M}"
    return f"{moment:%d %b %H:%M}"


class DecisionCard(Card):
    acted = Signal(object, str, object)      # (decision, action, hours or None)

    def __init__(self, decision: Decision, returned: decision_log.Action | None = None):
        super().__init__()
        self.decision = decision
        self.setMinimumWidth(300)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)
        top = QHBoxLayout()
        top.setSpacing(14)
        top.addWidget(Badge(decision.icon, LEVEL_COLOUR.get(decision.level, "slate")), 0, Qt.AlignmentFlag.AlignTop)
        title_col = QVBoxLayout()
        title_col.setSpacing(6)
        title_col.addWidget(label(decision.title, "sectionTitle", wrap=True))
        chips = QHBoxLayout()
        chips.setSpacing(6)
        chips.addWidget(status_chip(LEVEL_TEXT.get(decision.level, ""), decision.level))
        if decision.area:
            chips.addWidget(status_chip(decision.area, "neutral"))
        chips.addStretch(1)
        title_col.addLayout(chips)
        top.addLayout(title_col, 1)
        layout.addLayout(top)
        why = QFrame()
        why.setObjectName("inset")
        why_layout = QVBoxLayout(why)
        why_layout.setContentsMargins(14, 10, 14, 10)
        why_layout.setSpacing(4)
        why_layout.addWidget(label("WHY", "metricLabel"))
        for reason in decision.reasons:
            why_layout.addWidget(label(f"•&nbsp; {reason}", "muted", wrap=True, rich=True))
        layout.addWidget(why)
        if decision.expected:
            layout.addWidget(label(f"<b>Expected:</b> {decision.expected}", "muted", wrap=True, rich=True))
        if returned is not None:
            layout.addWidget(label(
                f'<span style="color:{theme.colour("amber")}">Back on the list: it was marked '
                f"{returned.text.lower()} at {returned.at:%H:%M} and has become more urgent since.</span>",
                "muted", wrap=True, rich=True))
        layout.addStretch(1)
        bottom = QHBoxLayout()
        bottom.setSpacing(10)
        bottom.addWidget(label("CONFIDENCE", "metricLabel"))
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(int(decision.confidence * 100))
        bottom.addWidget(bar, 1)
        bottom.addWidget(label(f"{decision.confidence:.0%}", "strong"))
        layout.addLayout(bottom)
        if decision_log.actionable(decision):
            layout.addLayout(self._buttons())

    def _buttons(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        done = QPushButton("Done")
        done.setObjectName("primary")
        done.setIcon(icons.icon("check", theme.current().on_accent, size=16))
        done.setToolTip("It has been done: set this aside until midnight "
                        "(two hours for an Act now decision)")
        done.clicked.connect(lambda: self.acted.emit(self.decision, decision_log.DONE, None))
        snooze = QPushButton("Snooze")
        snooze.setIcon(icons.icon("clock", theme.current().tx2, size=16))
        snooze.setToolTip("Remind me later")
        menu = QMenu(snooze)
        for text, hours in decision_log.SNOOZE_CHOICES:
            menu.addAction(text, lambda h=hours: self.acted.emit(self.decision, decision_log.SNOOZED, h))
        snooze.setMenu(menu)
        dismiss = QPushButton("Not needed")
        dismiss.setObjectName("ghost")
        dismiss.setToolTip("Not needed now: set this aside for 24 hours")
        dismiss.clicked.connect(lambda: self.acted.emit(self.decision, decision_log.DISMISSED, None))
        self.buttons = {decision_log.DONE: done, decision_log.SNOOZED: snooze, decision_log.DISMISSED: dismiss}
        for button in (done, snooze, dismiss):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            row.addWidget(button)
        row.addStretch(1)
        return row


class HandledRow(QFrame):
    """One action of today in the log: what was done, when, until when, and Undo."""
    undo = Signal(int)

    def __init__(self, action: decision_log.Action, now: pd.Timestamp, still_set_aside: bool):
        super().__init__()
        self.setObjectName("inset")
        self.action = action
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 8, 10, 8)
        row.setSpacing(12)
        kind = {decision_log.DONE: "good", decision_log.SNOOZED: "info"}.get(action.action, "neutral")
        row.addWidget(status_chip(action.text, kind))
        row.addWidget(label(action.title, "strong", wrap=True), 1)
        if still_set_aside:
            back = "back tomorrow" if action.until.normalize() > now.normalize() and action.until.hour == 0 \
                else f"back {_when(action.until, now)}"
            row.addWidget(label(f"{action.at:%H:%M} · {back}", "faint"))
        else:
            row.addWidget(label(f"{action.at:%H:%M} · showing again", "faint"))
        button = QPushButton("Undo")
        button.setObjectName("link")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(lambda: self.undo.emit(action.id))
        row.addWidget(button)


class HourTile(QFrame):
    """One hour of the next day: time, sun or moon, the expected temperature and the
    action that fits that hour."""

    def __init__(self):
        super().__init__()
        self.setObjectName("inset")
        self.setMinimumWidth(78)
        column = QVBoxLayout(self)
        column.setContentsMargins(6, 10, 6, 10)
        column.setSpacing(4)
        self.time = label("", "caption")
        self.icon = label()
        self.value = label("–", "kpiValue")
        self.tag = status_chip("", "info")
        for widget in (self.time, self.icon, self.value):
            widget.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            column.addWidget(widget, 0, Qt.AlignmentFlag.AlignHCenter)
        column.addWidget(self.tag, 0, Qt.AlignmentFlag.AlignHCenter)
        keep = self.tag.sizePolicy()
        keep.setRetainSizeWhenHidden(True)
        self.tag.setSizePolicy(keep)
        self.tag.setVisible(False)
        self.icon_name = "sun"

    def fill(self, when: pd.Timestamp, value: float | None, icon_name: str, tag: str) -> None:
        self.time.setText(f"{when:%H:%M}")
        self.value.setText("–" if value is None else f"{value:.1f}°")
        self.icon_name = icon_name
        self.icon.setPixmap(icons.pixmap(icon_name, theme.current().tx2, 20))
        self.tag.setText(tag)
        self.tag.setVisible(bool(tag))



class DecisionsPage(QWidget):
    def __init__(self, crop: CropState):
        super().__init__()
        self.setObjectName("page")
        self.crop = crop
        outer = page_layout(self)
        header = PageHeader(
            "AI Decisions",
            "What to do in the greenhouse now. Every decision is worked out from the newest readings, the "
            "forecast and growth models and the flower count, and shows the readings behind it.")
        summary, summary_layout = card((18, 10, 18, 10), 0)
        summary_layout.addWidget(label("TODAY", "metricLabel"))
        self.summary = label("", "sectionTitle")
        summary_layout.addWidget(self.summary)
        header.actions.addWidget(summary)
        outer.addWidget(header)
        self.basis = label("", "faint", wrap=True)
        outer.addWidget(self.basis)

        self.flow = FlowGrid(min_width=330, max_columns=3, allowed=(3, 2, 1))
        outer.addWidget(self.flow)

        handled, handled_layout = card((20, 14, 20, 16), 8)
        handled_layout.addLayout(card_title("Handled today", ("check", "green"),
                                            "Decisions marked Done, Snoozed or Not needed. They come back "
                                            "when their time is up, or sooner if they become more urgent."))
        self.handled_rows = QVBoxLayout()
        self.handled_rows.setSpacing(6)
        handled_layout.addLayout(self.handled_rows)
        self.handled_card = handled
        outer.addWidget(handled)

        hours, hours_layout = card((20, 14, 20, 16), 12)
        self.peak = status_chip("", "warning")
        hours_layout.addLayout(card_title("Next 24 hours", ("clock", "teal"),
                                          "What the forecast model expects at the canopy, and when each "
                                          "action fits in", right=[self.peak]))
        row = QHBoxLayout()
        row.setSpacing(10)
        self.tiles = [HourTile() for _ in TILE_OFFSETS]
        for tile in self.tiles:
            row.addWidget(tile, 1)
        hours_layout.addLayout(row)
        self.hours_note = label("", "faint", wrap=True)
        hours_layout.addWidget(self.hours_note)
        outer.addWidget(hours)
        outer.addStretch(1)
        crop.decisions_changed.connect(self.refresh)
        crop.updated.connect(self.refresh)
        theme.notifier().changed.connect(lambda: self.refresh(force=True))
        self._shown: list = []
        self.refresh()

    @property
    def grid(self):
        """The layout holding the decision cards (kept under its old name)."""
        return self.flow._grid

    def refresh(self, force: bool = False) -> None:
        now = pd.Timestamp.now()
        view = self.crop.view(now)
        self._hours(view.open)
        signature = ([(d.title, d.level, tuple(d.reasons)) for d in view.open],
                     [(a.id, a.until > now) for a in view.log], sorted(view.returned))
        if signature == self._shown and self.flow._items and not force:
            return
        self._shown = signature
        for widget in self.flow._items:
            widget.setParent(None)
            widget.deleteLater()
        self.flow._items = []
        values, when, live = self.crop.latest_values()
        urgent = len(view.to_do)
        fine = sum(d.level == "good" for d in view.open)
        handled = len(view.set_aside)
        parts = [f"{urgent} action{'s' if urgent != 1 else ''}"]
        if handled:
            parts.append(f"{handled} handled")
        parts.append(f"{fine} on track")
        self.summary.setText(" · ".join(parts))
        self.basis.setText((f"Based on the live reading of {when:%d %b %H:%M}" if live else
                            f"Based on the latest recorded reading, {when:%d %b %H:%M}") if when is not None else "")
        for decision in view.open:
            card_ = DecisionCard(decision, view.returned.get(decision.key))
            card_.acted.connect(self.crop.act)
            self.flow.add(card_)
        self.flow.relayout()
        self._fill_handled(view, now)

    def _fill_handled(self, view: decision_log.View, now: pd.Timestamp) -> None:
        clear_layout(self.handled_rows)
        held = {a.id for _, a in view.set_aside}
        latest = {}
        for action in view.log:                  # newest first: one row per decision
            latest.setdefault(action.key, action)
        if not latest:
            self.handled_rows.addWidget(label("Nothing marked yet today. Use Done, Snooze or Not needed "
                                              "on a decision card.", "faint", wrap=True))
            return
        for action in latest.values():
            row = HandledRow(action, now, action.id in held or action.until > now)
            row.undo.connect(self.crop.undo)
            self.handled_rows.addWidget(row)

    # ---- the next 24 hours ------------------------------------------------------------------

    def _expected(self) -> tuple[dict, dict, str]:
        """hour of day -> expected air temperature and light, and how they were found."""
        try:
            forward = self.crop.session.store.load_forward()
        except Exception:
            forward = None
        if forward is None or forward.values.empty:
            return {}, {}, ""
        temps, light = {}, {}
        for target, out in (("air_temp", temps), ("par", light)):
            typical = forward.part(target, "typical")
            if not typical.empty:
                by_hour = typical.groupby(pd.DatetimeIndex(typical["time"]).hour)["value"].mean()
                out.update({int(h): float(v) for h, v in by_hour.items()})
        note = "Typical day of the recording at each hour"
        now = pd.Timestamp.now()
        if forward.origin is not None and abs(now - forward.origin) < pd.Timedelta(hours=2):
            model = forward.part("air_temp", "model")
            for row in model.itertuples():
                temps[pd.Timestamp(row.time).hour] = float(row.value)
            if not model.empty:
                note = "Forecast model for the next hours, typical day of the recording after that"
        return temps, light, note

    def _hours(self, decisions) -> None:
        temps, light, note = self._expected()
        start = pd.Timestamp.now().floor("h")
        times = [start + pd.Timedelta(hours=h) for h in TILE_OFFSETS]
        values = [temps.get(t.hour) for t in times]
        tags = self._tags(decisions, times, values)
        for tile, when, value, tag in zip(self.tiles, times, values, tags):
            par = light.get(when.hour)
            icon_name = ("sun" if (par is not None and par > 120) or (par is None and 8 <= when.hour < 17)
                         else "cloud" if par is not None and par > 15 else "moon")
            tile.fill(when, value, icon_name, tag)
        known = [(v, t) for v, t in zip(values, times) if v is not None]
        if known:
            peak, at = max(known)
            day = "today" if at.normalize() == start.normalize() else "tomorrow"
            set_status(self.peak, f"Peak {peak:.1f} °C {day} {at:%H:%M}", "warning" if peak > 30 else "good")
            self.peak.setVisible(True)
            self.hours_note.setText(note + ".")
        else:
            self.peak.setVisible(False)
            self.hours_note.setText("Train the climate models on the Forecasts page to see the next 24 hours.")

    @staticmethod
    def _tags(decisions, times, values) -> list[str]:
        """Each action still to do at the hour it fits (the peak for shading, the evening
        for the grow light, mid-morning for pollination)."""
        tags = [""] * len(times)

        def place(text: str, hours: range) -> None:
            for i, when in enumerate(times):
                if when.hour in hours and not tags[i]:
                    tags[i] = text
                    return

        keys = {getattr(d, "key", "") or decision_key(d.title) for d in decisions if d.level != "good"}
        if keys & {"shade", "cool"}:
            known = [(v, i) for i, v in enumerate(values) if v is not None]
            if known:
                tags[max(known)[1]] = "Shade"
        if "grow_light" in keys:
            place("Light on", range(16, 20))
            place("Light off", range(0, 4))
        if "pollinate" in keys:
            place("Pollinate", range(9, 12))
        if "water" in keys:
            place("Water", range(6, 10))
        if "feed" in keys:
            place("Feed", range(7, 11))
        return tags
