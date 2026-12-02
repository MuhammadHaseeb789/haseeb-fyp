"""AI Decisions: what to do in the greenhouse now, each with its reasons.

The decisions come from analysis/decisions.py: the newest readings (live when
connected), the plant-science numbers of the last days, the climate forecast
model, the growth model and the flower count. Every card says what to do,
why (with the numbers), what it should bring, and how sure the advice is.
They are worked out again with every live reading.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QProgressBar, QScrollArea, QVBoxLayout, QWidget

from ..analysis.decisions import Decision
from . import theme
from .crop import CropState
from .widgets import Badge, Card, PageHeader, card, clear_layout, label, page_layout, status_chip

LEVEL_TEXT = {"critical": "Act now", "warning": "Today", "info": "Suggested", "good": "On track"}
LEVEL_COLOUR = {"critical": "red", "warning": "amber", "info": "blue", "good": "green"}


class DecisionCard(Card):
    def __init__(self, decision: Decision):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(Badge(decision.icon, LEVEL_COLOUR.get(decision.level, "slate")), 0, Qt.AlignmentFlag.AlignTop)
        title_col = QVBoxLayout()
        title_col.setSpacing(4)
        title = label(decision.title, "cardTitle", wrap=True)
        title_col.addWidget(title)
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
        why_layout.setSpacing(5)
        why_layout.addWidget(label("Why", "caption"))
        for reason in decision.reasons:
            why_layout.addWidget(label(f"•&nbsp; {reason}", "muted", wrap=True, rich=True))
        layout.addWidget(why)
        if decision.expected:
            layout.addWidget(label(f"<b>Expected:</b> {decision.expected}", "muted", wrap=True, rich=True))
        bottom = QHBoxLayout()
        bottom.addWidget(label("Confidence", "caption"))
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(int(decision.confidence * 100))
        bar.setFixedWidth(120)
        bottom.addWidget(bar)
        bottom.addWidget(label(f"{decision.confidence:.0%}", "caption"))
        bottom.addStretch(1)
        layout.addLayout(bottom)


class DecisionsPage(QWidget):
    def __init__(self, crop: CropState):
        super().__init__()
        self.setObjectName("page")
        self.crop = crop
        outer = page_layout(self)
        outer.addWidget(PageHeader(
            "AI Decisions",
            "What to do in the greenhouse now. Each decision is worked out from the newest readings, the "
            "forecast and growth models and the flower count, and explains itself."))
        summary, summary_layout = card((20, 14, 20, 14), 6, horizontal=True)
        self.summary = label("", "cardTitle", wrap=True)
        summary_layout.addWidget(self.summary, 1)
        self.basis = label("", "faint", wrap=True)
        self.basis.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        summary_layout.addWidget(self.basis, 1)
        outer.addWidget(summary)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        holder = QWidget()
        holder.setObjectName("pageBody")
        self.grid = QGridLayout(holder)
        self.grid.setContentsMargins(14, 10, 14, 14)
        self.grid.setSpacing(22)
        scroll.setWidget(holder)
        outer.addWidget(scroll, 1)
        crop.decisions_changed.connect(self.refresh)
        crop.updated.connect(self.refresh)
        theme.notifier().changed.connect(self.refresh)
        self._shown: list = []
        self.refresh()

    def refresh(self) -> None:
        decisions = self.crop.decisions
        signature = [(d.title, d.level, tuple(d.reasons)) for d in decisions]
        if signature == self._shown and self.grid.count():
            return
        self._shown = signature
        clear_layout(self.grid)
        values, when, live = self.crop.latest_values()
        urgent = sum(d.level in ("critical", "warning") for d in decisions)
        self.summary.setText(f"{urgent} action{'s' if urgent != 1 else ''} for today" if urgent
                             else "The greenhouse is on track")
        self.basis.setText((f"Based on the live reading of {when:%d %b %H:%M}" if live else
                            f"Based on the latest recorded reading, {when:%d %b %H:%M}") if when is not None else "")
        columns = 2
        for index, decision in enumerate(decisions):
            self.grid.addWidget(DecisionCard(decision), index // columns, index % columns)
        for column in range(columns):
            self.grid.setColumnStretch(column, 1)
        self.grid.setRowStretch(len(decisions) // columns + 1, 1)
