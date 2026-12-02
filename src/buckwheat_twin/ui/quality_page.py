"""Data Integrity: how complete and reliable the recorded greenhouse data is.

The Summary tab explains each check in plain words, with a status that says
whether it found a confirmed problem, missing information, nothing wrong, or
could not be evaluated from the records (see data/integrity.py for the rules).
The other tabs list every issue, gap and file, and hold the photo tools.
Problems are reported here and never corrected in the recorded files.
"""

from __future__ import annotations

import pandas as pd
import pyqtgraph as pg
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (QBoxLayout, QComboBox, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QProgressBar, QPushButton, QScrollArea,
                               QTableView, QTabWidget, QVBoxLayout, QWidget)

from ..analysis.photo_pipeline import analyse_photos, write_position_sheet
from ..data import integrity
from ..data.schema import SENSORS
from . import theme
from .session import Session
from .table_model import DataFrameModel
from .widgets import (Badge, Card, FlowGrid, PageHeader, Ring, Spinner, StatusDot, card,
                      card_title, chip, clear_layout, discard, label, page_layout, status_chip)

ISSUE_TEXT = {"MISSING_VALUE": "Empty value", "OUT_OF_RANGE": "Impossible value",
              "NOT_A_NUMBER": "Unreadable value", "DUPLICATE_TIMESTAMP": "Duplicate time",
              "DAMAGED_FILE": "Damaged file"}
SHOWS_BED = (("Not labelled", None), ("Shows the bed", True), ("Does not show the bed", False))
# Badge (icon, colour) for each check, by title.
CHECK_BADGES = {
    "Readings received": ("db", "violet"), "Logging gaps": ("clock", "amber"),
    "Sampling regularity": ("activity", "blue"), "Duplicate times": ("layers", "teal"),
    "Empty sensor values": ("cpu", "cyan"), "Impossible values": ("alert", "red"),
    "Unreadable values": ("alert", "red"), "File damage": ("file", "orange"),
    "Photo collection": ("camera", "violet"), "Photo light and camera positions": ("sun", "amber"),
}
KPI = ((integrity.CONSISTENT, "ok", "green"), (integrity.MISSING, "q", "amber"),
       (integrity.CONFIRMED, "x", "red"), (integrity.NOT_EVALUATED, "clock", "slate"))
WIDE = 1500


def availability_colour(share: float) -> str:
    """≥95 % green, 50–95 % amber, below 50 % red."""
    return "green" if share >= 0.95 else "amber" if share >= 0.5 else "red"


class _PhotoWorker(QThread):
    progressed = Signal(int, int)
    failed = Signal(str)

    def __init__(self, session: Session):
        super().__init__()
        self._session = session

    def run(self) -> None:
        try:
            analysis = analyse_photos(self._session.settings, store=self._session.store,
                                      progress=self.progressed.emit)
            write_position_sheet(analysis, self._session.settings.project_root
                                 / "reports" / "camera_positions.jpg")
        except Exception as error:            # shown to the user, not swallowed
            self.failed.emit(f"{type(error).__name__}: {error}")


def _table() -> QTableView:
    view = QTableView()
    view.setAlternatingRowColors(False)
    view.setShowGrid(False)
    view.setSelectionBehavior(QTableView.SelectRows)
    view.setSelectionMode(QTableView.SingleSelection)
    view.setEditTriggers(QTableView.NoEditTriggers)
    view.verticalHeader().setVisible(False)
    view.verticalHeader().setDefaultSectionSize(34)
    view.horizontalHeader().setStretchLastSection(True)
    view.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    view.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    view.setMinimumHeight(200)
    return view


class QualityPage(QWidget):
    photos_changed = Signal()

    def __init__(self, session: Session):
        super().__init__()
        self.setObjectName("page")
        self.session = session
        self._worker: _PhotoWorker | None = None

        layout = page_layout(self)
        layout.addWidget(PageHeader(
            "Data Integrity",
            "How complete and reliable the recorded greenhouse data is, and what it cannot tell "
            "you. Problems are reported here and never corrected in the recorded files.",
            ("Observed", "Manual")))
        layout.addWidget(self._build_kpis())

        self.tabs = QTabWidget()
        self.issue_table, self.gap_table, self.file_table = _table(), _table(), _table()
        self.tabs.addTab(self._build_summary(), "Summary")
        for view in (self.issue_table, self.gap_table, self.file_table):
            holder = QWidget()
            box = QVBoxLayout(holder)
            box.setContentsMargins(0, 14, 0, 0)
            box.addWidget(view)
            self.tabs.addTab(holder, "")
        self.tabs.setTabText(3, "Files")
        self.tabs.addTab(self._build_positions(), "Camera positions")
        layout.addWidget(self.tabs, 1)
        theme.notifier().changed.connect(self._fill_summary)
        self.refresh()

    # ---- the KPI row and the summary --------------------------------------------

    def _build_kpis(self) -> QWidget:
        self.kpis = FlowGrid(min_width=210, max_columns=5)
        frame, row = card((18, 14, 18, 14), 14, horizontal=True)
        self.ring = Ring(58, 7)
        row.addWidget(self.ring)
        text = QVBoxLayout()
        text.setSpacing(0)
        text.addWidget(label("Expected readings recorded", "muted"))
        self.kpi_received = label("", "kpiValue", rich=True)
        text.addWidget(self.kpi_received)
        row.addLayout(text, 1)
        self.kpis.add(frame)
        self.kpi_counts: dict[str, QLabel] = {}
        for status, icon_name, colour in KPI:
            frame, row = card((18, 14, 18, 14), 14, horizontal=True)
            row.addWidget(Badge(icon_name, colour, size=48))
            text = QVBoxLayout()
            text.setSpacing(0)
            text.addWidget(label(integrity.STATUS_TEXT[status], "muted"))
            count = label("", "kpiValue")
            text.addWidget(count)
            row.addLayout(text, 1)
            self.kpi_counts[status] = count
            self.kpis.add(frame)
        return self.kpis

    def _build_summary(self) -> QWidget:
        page = QWidget()
        self.summary_body = QBoxLayout(QBoxLayout.Direction.LeftToRight, page)
        self.summary_body.setContentsMargins(0, 16, 0, 0)
        self.summary_body.setSpacing(16)
        # Two fixed columns in an area with its own scroll bar (always shown, so the
        # width never changes as it appears): the page itself does not scroll.
        self.checks_area = QScrollArea()
        self.checks_area.setWidgetResizable(True)
        self.checks_area.setFrameShape(QFrame.Shape.NoFrame)
        self.checks_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.checks_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        self.checks = QGridLayout(holder)
        self.checks.setContentsMargins(0, 0, 8, 0)
        self.checks.setSpacing(16)
        self.checks.setColumnStretch(0, 1)
        self.checks.setColumnStretch(1, 1)
        self.checks_area.setWidget(holder)
        self.summary_body.addWidget(self.checks_area, 1)
        side = QVBoxLayout()
        side.setSpacing(16)
        side.addWidget(self._build_per_day())
        side.addWidget(self._build_gap_list())
        side.addStretch(1)
        self.summary_side = QWidget()
        self.summary_side.setLayout(side)
        side.setContentsMargins(0, 0, 0, 0)
        self.summary_side.setFixedWidth(450)
        self.summary_body.addWidget(self.summary_side)
        return page

    def _build_per_day(self) -> QWidget:
        frame, layout = card((18, 16, 18, 14), 8, shadow=False)
        layout.addLayout(card_title("Readings per day", note="% of expected"))
        self.day_plot = pg.PlotWidget()
        self.day_plot.setMinimumHeight(150)
        self.day_plot.setMouseEnabled(x=False, y=False)
        self.day_plot.showGrid(x=False, y=True)
        theme.style_plot(self.day_plot, left_width=34)
        self.day_plot.setYRange(0, 105, padding=0)
        self.day_plot.getPlotItem().getAxis("left").setTicks([[(0, "0"), (50, "50"), (100, "100")]])
        layout.addWidget(self.day_plot)
        self.day_legend = label("", "", rich=True)
        layout.addWidget(self.day_legend)
        return frame

    def _build_gap_list(self) -> QWidget:
        frame, layout = card((18, 16, 18, 14), 0)
        self.all_gaps = QPushButton("All  →")
        self.all_gaps.setObjectName("link")
        self.all_gaps.setCursor(Qt.CursorShape.PointingHandCursor)
        self.all_gaps.clicked.connect(lambda: self.tabs.setCurrentIndex(2))
        layout.addLayout(card_title("Longest gaps", right=[self.all_gaps]))
        layout.addSpacing(6)
        self.gap_rows = QVBoxLayout()
        self.gap_rows.setSpacing(0)
        layout.addLayout(self.gap_rows)
        layout.addSpacing(8)
        layout.addWidget(label("Pauses in logging are normal for a field rig (maintenance, network or "
                               "power breaks); the sensors themselves read consistently.", "faint", wrap=True))
        return frame

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        wide = event.size().width() >= WIDE
        if hasattr(self, "summary_body"):
            self.summary_body.setDirection(QBoxLayout.Direction.LeftToRight if wide
                                           else QBoxLayout.Direction.TopToBottom)
            if wide:
                self.summary_side.setFixedWidth(450)
            else:
                self.summary_side.setMinimumWidth(0)
                self.summary_side.setMaximumWidth(16777215)

    def _fill_summary(self) -> None:
        session = self.session
        found = integrity.findings(session.result, session.photos, session.photos_measured)
        facts = integrity.overview(session.result)
        p = theme.current()
        self.ring.set_value(facts.completeness, availability_colour(facts.completeness))
        self.kpi_received.setText(f"{facts.received:,} <span style='font-size:14px; font-weight:500; "
                                  f"color:{p.mu}'>of {facts.expected:,}</span>")
        for status, count_label in self.kpi_counts.items():
            count = sum(f.status == status for f in found)
            count_label.setText(f"{count} check{'s' if count != 1 else ''}")

        clear_layout(self.checks)
        for number, finding in enumerate(found):
            self.checks.addWidget(_finding_card(finding), number // 2, number % 2)

        days = integrity.readings_per_day(session.result)
        plot = self.day_plot
        plot.clear()
        if len(days):
            x = list(range(len(days)))
            shares = (days["share"] * 100).tolist()
            brushes = [pg.mkBrush(theme.qcolor(theme.colour(availability_colour(v / 100))))
                       for v in shares]
            plot.addItem(pg.BarGraphItem(x=x, height=shares, width=0.62, brushes=brushes,
                                         pens=[pg.mkPen(None)] * len(x)))
            ticks = [(i, f"{day.day}") for i, day in enumerate(days["day"]) if i % 2 == 0]
            plot.getPlotItem().getAxis("bottom").setTicks([ticks])
            plot.setXRange(-0.7, len(days) - 0.3, padding=0)
            plot.setToolTip("\n".join(f"{row.day:%d %b}: {row.received} of {row.expected} "
                                      f"({row.share:.0%})" for row in days.itertuples()))
        keys = (("green", "≥ 95%"), ("amber", "50 – 95%"), ("red", "&lt; 50%"))
        self.day_legend.setText("&nbsp;&nbsp;&nbsp;".join(
            f'<span style="color:{theme.qcolor(theme.colour(c)).name()}">&#9632;</span> '
            f'<span style="color:{p.mu}; font-size:12px">{text}</span>' for c, text in keys))

        clear_layout(self.gap_rows)
        gaps = integrity.longest_gaps(session.result)
        self.all_gaps.setText(f"All {len(session.result.gaps)}  →")
        if gaps.empty:
            self.gap_rows.addWidget(label("No logging gaps.", "muted"))
        for number, gap in enumerate(gaps.itertuples()):
            row_widget = QFrame()
            row = QHBoxLayout(row_widget)
            row.setContentsMargins(0, 9, 0, 9)
            row.setSpacing(10)
            dot = StatusDot(8)
            dot.set_state("red" if number == 0 else "amber", False)
            row.addWidget(dot)
            start, end = gap.start, gap.end
            row.addWidget(label(f"{start.day} {start:%b %H:%M}  →  {end.day} {end:%b %H:%M}", ""), 1)
            row.addWidget(label(f"{gap.minutes / 60:.1f} h", "strong"))
            row_widget.setObjectName("gapRow")
            if number < len(gaps) - 1:
                row_widget.setStyleSheet(f"#gapRow {{ border-bottom: 1px solid {theme.qss(p.line)}; }}")
            self.gap_rows.addWidget(row_widget)

    def _build_positions(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 14, 0, 0)
        layout.setSpacing(10)

        run_row = QHBoxLayout()
        self.measure_button = QPushButton("Measure photos")
        self.measure_button.setObjectName("primary")
        self.measure_button.setToolTip("Measures any photo not yet measured and finds camera positions.")
        self.measure_button.clicked.connect(self._measure)
        run_row.addWidget(self.measure_button)
        self.spinner = Spinner()
        run_row.addWidget(self.spinner)
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        run_row.addWidget(self.progress, 1)
        self.run_note = label("", "muted")
        run_row.addWidget(self.run_note, 2)
        layout.addLayout(run_row)

        self.position_table = _table()
        self.position_table.setMinimumHeight(200)
        self.position_table.clicked.connect(self._position_selected)
        layout.addWidget(self.position_table, 1)

        edit_row = QHBoxLayout()
        self.selected_note = QLabel("Select a position to describe it.")
        edit_row.addWidget(self.selected_note)
        self.label_edit = QLineEdit()
        self.label_edit.setPlaceholderText("What this view shows, for example: whole bed from the left")
        edit_row.addWidget(self.label_edit, 1)
        self.bed_choice = QComboBox()
        for text, value in SHOWS_BED:
            self.bed_choice.addItem(text, value)
        edit_row.addWidget(self.bed_choice)
        self.save_button = QPushButton("Save label")
        self.save_button.setEnabled(False)
        self.save_button.clicked.connect(self._save_label)
        edit_row.addWidget(self.save_button)
        layout.addLayout(edit_row)
        return page

    def refresh(self) -> None:
        result = self.session.result
        labels = {sensor.name: sensor.label for sensor in SENSORS}
        issues = result.issues.copy()
        issues["column"] = issues["column"].map(lambda name: labels.get(name, name))
        issues["code"] = issues["code"].map(lambda code: ISSUE_TEXT.get(code, code))
        self._models = [
            DataFrameModel(issues, {"timestamp": "Time", "column": "Measurement", "code": "Problem",
                                    "value": "Recorded value", "detail": "Detail"}),
            DataFrameModel(result.gaps, {"start": "Last reading before", "end": "First reading after",
                                         "minutes": "Minutes", "missing_readings": "Readings missed"}),
            DataFrameModel(result.files, {"file": "File", "rows": "Readings", "skipped_lines": "Lines skipped",
                                          "nul_bytes": "Damaged bytes"}),
        ]
        for view, model in zip((self.issue_table, self.gap_table, self.file_table), self._models):
            view.setModel(model)
            view.resizeColumnsToContents()
        self.tabs.setTabText(1, f"Issue log ({len(issues)})")
        self.tabs.setTabText(2, f"Gaps ({len(result.gaps)})")
        self._refresh_positions()
        self._fill_summary()

    def _refresh_positions(self) -> None:
        positions = self.session.positions.copy()
        positions["shows_bed"] = positions["shows_bed"].map(
            lambda v: "" if pd.isna(v) else ("yes" if v else "no"))
        positions = positions.drop(columns=["labelled_by"])
        self._position_model = DataFrameModel(positions, {
            "position_id": "Position", "first_timestamp": "First frame", "last_timestamp": "Last frame",
            "frames": "Frames", "daylight_frames": "Daylight frames", "median_green": "Median green share",
            "label": "Label", "shows_bed": "Shows the bed"})
        self.position_table.setModel(self._position_model)
        self.position_table.resizeColumnsToContents()
        self.tabs.setTabText(4, f"Camera positions ({len(positions)})")
        if not self.session.photos_measured:
            self.run_note.setText("Photos have not been measured yet.")
        self.save_button.setEnabled(False)
        self.selected_note.setText("Select a position to describe it.")

    # ---- manual labels --------------------------------------------------------

    def _selected_position(self) -> int | None:
        rows = self.position_table.selectionModel().selectedRows()
        if not rows:
            return None
        return int(self._position_model.frame().iloc[rows[0].row()]["position_id"])

    def _position_selected(self) -> None:
        position = self._selected_position()
        if position is None:
            return
        row = self.session.positions.set_index("position_id").loc[position]
        self.selected_note.setText(f"Position {position}")
        self.label_edit.setText(row["label"])
        value = None if pd.isna(row["shows_bed"]) else bool(row["shows_bed"])
        self.bed_choice.setCurrentIndex([v for _, v in SHOWS_BED].index(value))
        self.save_button.setEnabled(True)

    def _save_label(self) -> None:
        position = self._selected_position()
        if position is None:
            return
        self.session.store.label_position(position, self.label_edit.text().strip(),
                                          self.bed_choice.currentData())
        self.session.reload_photos()
        self._refresh_positions()
        self.run_note.setText(f"Saved the label for position {position}.")
        self.photos_changed.emit()

    # ---- measuring photos -----------------------------------------------------

    def _measure(self) -> None:
        self.measure_button.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        self.spinner.start()
        self.run_note.setText("Measuring photos. The rest of the window stays usable.")
        self._worker = _PhotoWorker(self.session)
        self._worker.progressed.connect(self._progress)
        self._worker.failed.connect(lambda text: self.run_note.setText(f"Measuring failed: {text}"))
        self._worker.finished.connect(self._measured)
        self._worker.start()

    def _progress(self, done: int, total: int) -> None:
        self.progress.setRange(0, total)
        self.progress.setValue(done)

    def _measured(self) -> None:
        failed = self.run_note.text().startswith("Measuring failed")
        self.measure_button.setEnabled(True)
        self.progress.setVisible(False)
        self.spinner.stop()
        if not failed:
            self.session.reload_photos()
            self._refresh_positions()
            self.refresh()
            self.run_note.setText("Photos measured. A sheet of the positions is in reports\\camera_positions.jpg.")
            self.photos_changed.emit()

    def wait_for_worker(self) -> None:
        """Used by tests and on close: let a running measurement finish."""
        if self._worker is not None:
            self._worker.wait()


def _finding_card(finding: integrity.Finding) -> QWidget:
    frame = Card()
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(18, 16, 18, 14)
    layout.setSpacing(7)
    icon_name, colour = CHECK_BADGES.get(finding.title, ("info", "slate"))
    layout.addLayout(card_title(finding.title, (icon_name, colour),
                                right=[status_chip(integrity.STATUS_TEXT[finding.status],
                                                   integrity.STATUS_LEVEL[finding.status])]))
    layout.addWidget(label(finding.value, "cardTitle", wrap=True))
    meaning = label(finding.meaning, "", wrap=True)
    meaning.setStyleSheet(f"color: {theme.current().tx2}; font-size: 13px;")
    layout.addWidget(meaning)
    layout.addWidget(label(f"<b style='color:{theme.current().tx2}'>Why it matters.</b> {finding.why}",
                           "muted", wrap=True, rich=True))
    layout.addStretch(1)
    layout.addWidget(label(f"Rule: {finding.rule[0].lower()}{finding.rule[1:]}", "rule", wrap=True))
    return frame
