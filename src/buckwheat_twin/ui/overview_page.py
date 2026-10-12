"""The first page: what the dataset contains, in a handful of numbers."""

from __future__ import annotations

import pandas as pd
from PySide6.QtCore import QDate, Signal
from PySide6.QtWidgets import (QDateEdit, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QPushButton, QVBoxLayout, QWidget)

from ..data import photos as photo_tools
from .session import Session


def _tile(label: str, value: str, note: str = "") -> QFrame:
    card = QFrame()
    card.setObjectName("card")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(16, 12, 16, 12)
    layout.setSpacing(2)
    caption = QLabel(label)
    caption.setObjectName("tileLabel")
    number = QLabel(value)
    number.setObjectName("tileValue")
    layout.addWidget(caption)
    layout.addWidget(number)
    detail = QLabel(note)
    detail.setObjectName("caption")
    detail.setWordWrap(True)
    layout.addWidget(detail)
    layout.addStretch(1)
    return card


class OverviewPage(QWidget):
    sowing_changed = Signal()

    def __init__(self, session: Session):
        super().__init__()
        self.setObjectName("page")
        self.session = session
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(22, 18, 22, 16)
        self._layout.setSpacing(12)
        self._content: QWidget | None = None
        self.refresh()

    def refresh(self) -> None:
        if self._content is not None:
            self._content.setParent(None)
        self._content = QWidget()
        layout = QVBoxLayout(self._content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        self._layout.addWidget(self._content)

        session = self.session
        readings, result, photos = session.readings, session.result, session.photos
        title = QLabel("Greenhouse buckwheat bed")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        if len(readings) == 0:
            layout.addWidget(QLabel("No readings were found in the sensor folder."))
            layout.addStretch(1)
            return
        first, last = readings["timestamp"].min(), readings["timestamp"].max()
        note = QLabel(f"Recorded from {first:%d %B %Y, %H:%M} to {last:%d %B %Y, %H:%M}.  "
                      f"Sensor files: {session.settings.sensor_root}")
        note.setObjectName("pageNote")
        note.setWordWrap(True)
        layout.addWidget(note)

        slots = (last - first).total_seconds() / 300 + 1
        gaps = result.gaps
        longest = f"longest {gaps['minutes'].max() / 60:.1f} hours" if len(gaps) else ""
        issues = result.issues["code"].value_counts()
        with_photo = int((photos["photo_status"] == photo_tools.PHOTO_OK).sum())
        daylight = int((photos["light"] == photo_tools.LIGHT_DAY).sum())

        grid = QGridLayout()
        grid.setSpacing(12)
        tiles = [
            _tile("Readings", f"{len(readings):,}", f"one every five minutes, {len(result.files)} daily files"),
            _tile("Time covered", f"{len(readings) / slots:.0%}", "of five-minute slots in the period"),
            _tile("Logging gaps", f"{len(gaps)}", longest),
            _tile("Impossible values", f"{int(issues.get('OUT_OF_RANGE', 0))}",
                  "kept in the files, hidden from charts by default"),
            _tile("Readings with a photo", f"{with_photo:,}",
                  f"{len(photos) - with_photo:,} readings have no usable photo"),
            _tile("Daylight photos", f"{daylight:,}" if session.photos_measured else "not measured",
                  "usable for judging plant cover" if session.photos_measured
                  else "open Data quality and choose Measure photos"),
            _tile("Camera positions", f"{len(session.positions)}" if session.photos_measured else "not measured",
                  "plant size can only be compared within one position"),
            _tile("Missing values", f"{int(issues.get('MISSING_VALUE', 0))}",
                  "readings where a probe reported nothing"),
        ]
        for number, tile in enumerate(tiles):
            grid.addWidget(tile, number // 4, number % 4)
        layout.addLayout(grid)

        layout.addWidget(self._sowing_card(first, last))

        points = QLabel(
            "<b>Reading these data</b><br>"
            "Soil moisture is in raw sensor counts, where lower means wetter and 0 means saturated.<br>"
            "The nutrient probe reports nitrogen, phosphorus and potassium in a fixed ratio, "
            "so it carries one signal, not three.<br>"
            "No plant heights or leaf counts were recorded in this period, "
            "and no watering record exists.")
        points.setObjectName("card")
        points.setWordWrap(True)
        points.setContentsMargins(16, 12, 16, 12)
        layout.addWidget(points)
        layout.addStretch(1)

    # ---- sowing date (manual data) --------------------------------------------

    def _sowing_card(self, first: pd.Timestamp, last: pd.Timestamp) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        row = QHBoxLayout(card)
        row.setContentsMargins(16, 10, 16, 10)
        row.setSpacing(8)
        manual = QLabel("Manual")
        manual.setObjectName("chipManual")
        manual.setToolTip("Entered by a person, not recorded by the rig.")
        row.addWidget(manual)
        row.addWidget(QLabel("Sowing date"))
        sown = self.session.sowing_date
        self.sowing_edit = QDateEdit()
        self.sowing_edit.setCalendarPopup(True)
        self.sowing_edit.setDisplayFormat("d MMMM yyyy")
        shown = sown if sown is not None else first.normalize()
        self.sowing_edit.setDate(QDate(shown.year, shown.month, shown.day))
        row.addWidget(self.sowing_edit)
        save = QPushButton("Save sowing date")
        save.clicked.connect(self._save_sowing)
        row.addWidget(save)
        if sown is None:
            self.sowing_note = QLabel("Not set. With it, each reading shows the age of the crop.")
        else:
            self.sowing_note = QLabel(
                f"Readings cover day {self.session.days_after_sowing(first)} to day "
                f"{self.session.days_after_sowing(last)} after sowing.")
        self.sowing_note.setObjectName("caption")
        row.addWidget(self.sowing_note, 1)
        return card

    def _save_sowing(self) -> None:
        date = self.sowing_edit.date()
        self.session.set_sowing_date(pd.Timestamp(year=date.year(), month=date.month(), day=date.day()))
        self.refresh()
        self.sowing_changed.emit()
