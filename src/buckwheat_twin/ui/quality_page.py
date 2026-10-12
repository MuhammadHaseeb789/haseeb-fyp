"""Data quality: every problem found, the gaps, the files and the camera positions."""

from __future__ import annotations

import pandas as pd
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QProgressBar, QPushButton, QTableView, QTabWidget,
                               QVBoxLayout, QWidget)

from ..analysis.photo_pipeline import analyse_photos, write_position_sheet
from ..data.schema import SENSORS
from .session import Session
from .table_model import DataFrameModel

SHOWS_BED = (("Not labelled", None), ("Shows the bed", True), ("Does not show the bed", False))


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
    view.setSelectionBehavior(QTableView.SelectRows)
    view.setSelectionMode(QTableView.SingleSelection)
    view.setEditTriggers(QTableView.NoEditTriggers)
    view.verticalHeader().setVisible(False)
    view.horizontalHeader().setStretchLastSection(True)
    view.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    return view


class QualityPage(QWidget):
    photos_changed = Signal()

    def __init__(self, session: Session):
        super().__init__()
        self.setObjectName("page")
        self.session = session
        self._worker: _PhotoWorker | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 16)
        layout.setSpacing(10)
        title = QLabel("Data quality")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        note = QLabel("Problems are reported here and never corrected in the recorded files.")
        note.setObjectName("pageNote")
        layout.addWidget(note)

        self.tabs = QTabWidget()
        self.issue_table, self.gap_table, self.file_table = _table(), _table(), _table()
        self.tabs.addTab(self.issue_table, "Problems")
        self.tabs.addTab(self.gap_table, "Gaps")
        self.tabs.addTab(self.file_table, "Files")
        self.tabs.addTab(self._build_positions(), "Camera positions")
        layout.addWidget(self.tabs, 1)
        self.refresh()

    def _build_positions(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(8)

        run_row = QHBoxLayout()
        self.measure_button = QPushButton("Measure photos")
        self.measure_button.setToolTip("Measures any photo not yet measured and finds camera positions.")
        self.measure_button.clicked.connect(self._measure)
        run_row.addWidget(self.measure_button)
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        run_row.addWidget(self.progress, 1)
        self.run_note = QLabel()
        self.run_note.setObjectName("caption")
        run_row.addWidget(self.run_note, 2)
        layout.addLayout(run_row)

        self.position_table = _table()
        self.position_table.clicked.connect(self._position_selected)
        layout.addWidget(self.position_table, 1)

        edit_row = QHBoxLayout()
        manual = QLabel("Manual")
        manual.setObjectName("chipManual")
        manual.setToolTip("Labels are entered by a person and stored as manual data.")
        edit_row.addWidget(manual)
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
        self.tabs.setTabText(0, f"Problems ({len(issues)})")
        self.tabs.setTabText(1, f"Gaps ({len(result.gaps)})")
        self._refresh_positions()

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
        self.tabs.setTabText(3, f"Camera positions ({len(positions)})")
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
        if not failed:
            self.session.reload_photos()
            self._refresh_positions()
            self.run_note.setText("Photos measured. A sheet of the positions is in reports\\camera_positions.jpg.")
            self.photos_changed.emit()

    def wait_for_worker(self) -> None:
        """Used by tests and on close: let a running measurement finish."""
        if self._worker is not None:
            self._worker.wait()
