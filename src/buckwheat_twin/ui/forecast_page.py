"""Forecasts: machine-learning models trained on the recorded data, how well
they did on days they never saw, and what the best of them forecast past the
end of the recording."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pyqtgraph as pg
from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QHeaderView, QLabel,
                               QProgressBar, QPushButton, QTableView, QTabWidget, QVBoxLayout,
                               QWidget)

from ..ml import dataset
from ..ml.evaluate import evaluate, summary_sentence
from ..ml.forward import ForwardForecast, forward_forecast, forward_sentence
from ..ml.models import MODEL_BY_KEY, deep_learning_available
from . import theme
from .session import Session, to_seconds, with_breaks
from .table_model import DataFrameModel

REFERENCE_COLOUR = "#898781"
TYPICAL_BAND = (137, 135, 129, 46)


class _TrainingWorker(QThread):
    progressed = Signal(int, int, str)
    failed = Signal(str)

    def __init__(self, session: Session):
        super().__init__()
        self._session = session

    def run(self) -> None:
        try:
            jobs = len(dataset.TARGETS) * len(dataset.HORIZONS_HOURS)

            def progress(done: int, total: int, label: str) -> None:
                self.progressed.emit(done, total + 1, label)

            result = evaluate(self._session.clean, progress=progress)
            self._session.store.save_forecasts(result)
            self.progressed.emit(jobs, jobs + 1, "forecasting past the end of the recording")
            forward = forward_forecast(self._session.clean, result.metrics,
                                       include_deep=result.deep_learning)
            self._session.store.save_forward(forward)
            self.progressed.emit(jobs + 1, jobs + 1, "done")
        except Exception as error:            # shown on the page, not swallowed
            self.failed.emit(f"{type(error).__name__}: {error}")


class _BoldRowModel(DataFrameModel):
    """A table model that shows one row in bold (the lowest error)."""

    def __init__(self, frame, headers, bold_row: int | None):
        super().__init__(frame, headers)
        self._bold_row = bold_row

    def data(self, index, role=Qt.DisplayRole):
        if role == Qt.FontRole and index.row() == self._bold_row:
            font = QFont()
            font.setBold(True)
            return font
        return super().data(index, role)


def _percent(value: float) -> str:
    """A skill score as words: 0.22 -> '22% lower', -0.08 -> '8% higher'."""
    if pd.isna(value):
        return ""
    if round(value, 2) == 0:
        return "about the same"
    return f"{abs(value):.0%} {'lower' if value > 0 else 'higher'}"


class ForecastPage(QWidget):
    def __init__(self, session: Session):
        super().__init__()
        self.setObjectName("page")
        self.session = session
        self._worker: _TrainingWorker | None = None
        self._metrics = pd.DataFrame()
        self._predictions = pd.DataFrame()
        self._chosen_model: str | None = None
        self._forward: ForwardForecast | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 18, 22, 16)
        outer.setSpacing(10)
        heading = QHBoxLayout()
        title = QLabel("Forecasts")
        title.setObjectName("pageTitle")
        heading.addWidget(title)
        chip = QLabel("Predicted")
        chip.setObjectName("chipPredicted")
        chip.setToolTip("Output of models trained on the recorded data, shown with their measured error.")
        heading.addWidget(chip)
        heading.addStretch(1)
        outer.addLayout(heading)
        self.intro = QLabel()
        self.intro.setObjectName("pageNote")
        self.intro.setWordWrap(True)
        outer.addWidget(self.intro)

        controls = QHBoxLayout()
        controls.setSpacing(8)
        controls.addWidget(QLabel("Measurement"))
        self.target_box = QComboBox()
        for key, (label, _) in dataset.TARGETS.items():
            self.target_box.addItem(label, key)
        self.target_box.currentIndexChanged.connect(self._show_selection)
        controls.addWidget(self.target_box)
        controls.addWidget(QLabel("Ahead"))
        self.horizon_box = QComboBox()
        for hours in dataset.HORIZONS_HOURS:
            self.horizon_box.addItem(f"{hours} hour{'s' if hours > 1 else ''}", hours)
        self.horizon_box.currentIndexChanged.connect(self._show_selection)
        controls.addWidget(self.horizon_box)
        controls.addStretch(1)
        self.train_button = QPushButton("Train and evaluate")
        self.train_button.clicked.connect(self._train)
        controls.addWidget(self.train_button)
        self.progress = QProgressBar()
        self.progress.setFixedWidth(160)
        self.progress.setVisible(False)
        controls.addWidget(self.progress)
        outer.addLayout(controls)
        self.run_note = QLabel()
        self.run_note.setObjectName("caption")
        self.run_note.setWordWrap(True)
        outer.addWidget(self.run_note)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_forward(), "Next 24 hours")
        self.tabs.addTab(self._build_detail(), "Model test")
        self.summary_table = self._table()
        self.tabs.addTab(self.summary_table, "All results")
        outer.addWidget(self.tabs, 1)
        self.tabs.currentChanged.connect(self._tab_changed)
        self._tab_changed()
        self.reload()

    # ---- construction -------------------------------------------------------

    @staticmethod
    def _table() -> QTableView:
        view = QTableView()
        view.setEditTriggers(QTableView.NoEditTriggers)
        view.setSelectionBehavior(QTableView.SelectRows)
        view.setSelectionMode(QTableView.SingleSelection)
        view.verticalHeader().setVisible(False)
        view.horizontalHeader().setStretchLastSection(True)
        view.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        return view

    @staticmethod
    def _chart() -> pg.PlotWidget:
        plot = pg.PlotWidget(axisItems={"bottom": pg.DateAxisItem(utcOffset=0)})
        plot.setMenuEnabled(False)
        plot.hideButtons()
        plot.setMouseEnabled(x=True, y=False)
        plot.showGrid(x=False, y=True, alpha=0.5)
        item = plot.getPlotItem()
        item.getAxis("left").setWidth(54)
        for name in ("left", "bottom"):
            item.getAxis(name).setPen(pg.mkPen(theme.AXIS))
            item.getAxis(name).setTextPen(pg.mkPen(theme.MUTED))
        item.getViewBox().setAutoVisible(y=True)
        return plot

    def _build_forward(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(8)
        self.forward_sentence = QLabel()
        self.forward_sentence.setWordWrap(True)
        self.forward_sentence.setObjectName("chartTitle")
        layout.addWidget(self.forward_sentence)
        card = QFrame()
        card.setObjectName("card")
        chart_layout = QVBoxLayout(card)
        chart_layout.setContentsMargins(12, 10, 12, 8)
        self.forward_title = QLabel()
        self.forward_title.setObjectName("chartTitle")
        self.forward_title.setTextFormat(Qt.RichText)
        chart_layout.addWidget(self.forward_title)
        self.forward_plot = self._chart()
        chart_layout.addWidget(self.forward_plot, 1)
        self.forward_note = QLabel()
        self.forward_note.setObjectName("caption")
        self.forward_note.setWordWrap(True)
        chart_layout.addWidget(self.forward_note)
        layout.addWidget(card, 1)
        return page

    def _build_detail(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(8)
        self.sentence = QLabel()
        self.sentence.setWordWrap(True)
        self.sentence.setObjectName("chartTitle")
        layout.addWidget(self.sentence)
        self.model_table = self._table()
        self.model_table.setMaximumHeight(250)
        self.model_table.clicked.connect(self._model_clicked)
        layout.addWidget(self.model_table)

        card = QFrame()
        card.setObjectName("card")
        chart_layout = QVBoxLayout(card)
        chart_layout.setContentsMargins(12, 10, 12, 8)
        self.chart_title = QLabel()
        self.chart_title.setObjectName("chartTitle")
        self.chart_title.setTextFormat(Qt.RichText)
        chart_layout.addWidget(self.chart_title)
        self.plot = self._chart()
        chart_layout.addWidget(self.plot, 1)
        self.chart_note = QLabel("Click a model in the table to draw it. Breaks in the lines are "
                                 "times with no recorded value to check against. Drag to move "
                                 "along the test days and scroll to zoom.")
        self.chart_note.setObjectName("caption")
        chart_layout.addWidget(self.chart_note)
        layout.addWidget(card, 1)
        return page

    # ---- loading and showing results --------------------------------------------

    def reload(self) -> None:
        stored = self.session.store.load_forecasts()
        torch_text = ("" if deep_learning_available() else
                      " PyTorch is not installed, so the LSTM and GRU networks are left out.")
        if stored is None:
            self._metrics, self._predictions = pd.DataFrame(), pd.DataFrame()
            self._forward = None
            self.intro.setText("Models learn from the recorded data to forecast sensor values one "
                               "or three hours ahead. Each is scored on later days it never saw.")
            self.run_note.setText("No models have been trained yet. Choose Train and evaluate; it "
                                  "takes about a minute." + torch_text)
        else:
            details, self._metrics, self._predictions = stored
            self._forward = self.session.store.load_forward()
            first = self.session.readings["timestamp"].min()
            start = details["test_start"]
            scored = self._predictions["time"]
            period = (f"{scored.min():%d} to {scored.max():%d %B}" if len(scored)
                      else f"from {start:%d %B}")
            self.intro.setText(
                f"Models learn from the recorded data to forecast sensor values one or three hours "
                f"ahead. They were trained on {first:%d} to {(start - pd.Timedelta(days=1)):%d %B} and "
                f"scored on {period}, days they never saw. Only moments with a recorded value to "
                f"check against are scored.")
            notes = " ".join(details["notes"])
            self.run_note.setText(f"Last trained {details['created']:%d %B %Y at %H:%M}. {notes}"
                                  + torch_text)
        self._fill_summary()
        self._show_selection()

    def _tab_changed(self) -> None:
        """The horizon choice applies to the model test, not to the 24-hour view."""
        self.horizon_box.setEnabled(self.tabs.currentIndex() != 0)

    def _fill_summary(self) -> None:
        rows = []
        if not self._metrics.empty:
            for (target, hours), group in self._metrics.groupby(["target", "horizon_hours"], sort=False):
                best = group.sort_values("mae").iloc[0]
                base = group[group["kind"] == "Baseline"].sort_values("mae").iloc[0]
                unit = dataset.TARGETS[target][1]
                rows.append({
                    "measurement": dataset.TARGETS[target][0], "ahead": f"{hours} h",
                    "best": MODEL_BY_KEY[best["model"]].name, "best_error": f"{best['mae']:.2f} {unit}",
                    "simple": MODEL_BY_KEY[base["model"]].name, "simple_error": f"{base['mae']:.2f} {unit}",
                    "gain": _percent(1 - best["mae"] / base["mae"]) if best["kind"] != "Baseline" else "no gain"})
        frame = pd.DataFrame(rows, columns=["measurement", "ahead", "best", "best_error", "simple",
                                            "simple_error", "gain"])
        self._summary_model = DataFrameModel(frame, {
            "measurement": "Measurement", "ahead": "Ahead", "best": "Lowest error",
            "best_error": "Its average error", "simple": "Best simple forecast",
            "simple_error": "Its average error", "gain": "Difference"})
        self.summary_table.setModel(self._summary_model)
        self.summary_table.resizeColumnsToContents()

    def _selection(self) -> tuple[str, int]:
        return self.target_box.currentData(), self.horizon_box.currentData()

    def _show_selection(self) -> None:
        self._draw_forward()
        target, hours = self._selection()
        rows = (self._metrics[(self._metrics["target"] == target) & (self._metrics["horizon_hours"] == hours)]
                if not self._metrics.empty else pd.DataFrame())
        if rows.empty:
            self.sentence.setText("")
            self.model_table.setModel(DataFrameModel(pd.DataFrame()))
            self.plot.clear()
            self.chart_title.setText("")
            return
        rows = rows.sort_values("mae").reset_index(drop=True)
        unit = dataset.TARGETS[target][1]
        self.sentence.setText(summary_sentence(self._metrics, target, hours))
        table = pd.DataFrame({
            "model": [MODEL_BY_KEY[k].name for k in rows["model"]],
            "kind": rows["kind"],
            "mae": [f"{v:.2f} {unit}" for v in rows["mae"]],
            "rmse": [f"{v:.2f} {unit}" for v in rows["rmse"]],
            "vs_last": [_percent(v) for v in rows["skill_vs_last_value"]],
            "vs_hour": [_percent(v) for v in rows["skill_vs_hour_average"]],
            "n_test": rows["n_test"]})
        self._rows = rows
        self._table_model = _BoldRowModel(table, {
            "model": "Model", "kind": "Type", "mae": "Average error", "rmse": "RMSE",
            "vs_last": "Error vs last value", "vs_hour": "Error vs hour average",
            "n_test": "Test moments"}, 0)
        self.model_table.setModel(self._table_model)
        self.model_table.resizeColumnsToContents()
        if self._chosen_model not in set(rows["model"]):
            self._chosen_model = rows.iloc[0]["model"] if rows.iloc[0]["kind"] != "Baseline" else \
                rows[rows["kind"] != "Baseline"].iloc[0]["model"]
        self._draw()

    def _model_clicked(self, index) -> None:
        self._chosen_model = self._rows.iloc[index.row()]["model"]
        self._draw()

    def _draw(self) -> None:
        target, hours = self._selection()
        chosen = self._chosen_model
        data = self._predictions[(self._predictions["target"] == target)
                                 & (self._predictions["horizon_hours"] == hours)]
        self.plot.clear()
        if data.empty or chosen is None:
            return
        model_rows = data[data["model"] == chosen].sort_values("time")
        reference = data[data["model"] == "hour_average"].sort_values("time")
        label, unit = dataset.TARGETS[target]
        keys = [("Recorded", theme.SERIES[0]), (MODEL_BY_KEY[chosen].name, theme.SERIES[1])]
        if chosen != "hour_average":
            keys.append(("Hour-of-day average", REFERENCE_COLOUR))
        legend = "".join(f'&nbsp;&nbsp;&nbsp;<span style="color:{colour}">&#9644;</span> '
                         f'<span style="font-weight:400">{name}</span>' for name, colour in keys)
        self.chart_title.setText(f"{label}, {hours} h ahead <span style='font-weight:400;color:"
                                 f"{theme.SECONDARY}'>({unit}, test days only)</span>{legend}")
        step = pd.Timedelta(dataset.STEP).total_seconds()

        def line(rows, column, colour, width):
            x, y = with_breaks(to_seconds(rows["time"]), rows[column].to_numpy(dtype="float64"), step)
            self.plot.plot(x, y, pen=pg.mkPen(colour, width=width), connect="finite")

        if chosen != "hour_average":
            line(reference, "predicted", REFERENCE_COLOUR, 1.5)
        line(model_rows, "actual", theme.SERIES[0], 2)
        line(model_rows, "predicted", theme.SERIES[1], 2)
        self.plot.enableAutoRange()

    def _draw_forward(self) -> None:
        target = self.target_box.currentData()
        plot = self.forward_plot
        plot.clear()
        forward = self._forward
        if forward is None or forward.origin is None or forward.values.empty:
            self.forward_title.setText("")
            self.forward_sentence.setText(
                "Choose Train and evaluate. The best model for each measurement is then trained "
                "again on every recorded day and used to forecast past the end of the recording."
                if forward is None else " ".join(forward.notes))
            self.forward_note.setText("")
            return
        label, unit = dataset.TARGETS[target]
        keys = [("Recorded", theme.SERIES[0]), ("Best model, ± its test error", theme.SERIES[1]),
                ("Typical day, ± its test error", REFERENCE_COLOUR)]
        legend = "".join(f'&nbsp;&nbsp;&nbsp;<span style="color:{colour}">&#9644;</span> '
                         f'<span style="font-weight:400">{name}</span>' for name, colour in keys)
        self.forward_title.setText(f"{label} <span style='font-weight:400;color:{theme.SECONDARY}'>"
                                   f"({unit}), 24 h before and after {forward.origin:%d %B %H:%M}"
                                   f"</span>{legend}")
        self.forward_sentence.setText(forward_sentence(forward, target))
        step = pd.Timedelta(dataset.STEP).total_seconds()

        typical = forward.part(target, "typical")
        if len(typical):
            x = to_seconds(typical["time"])
            value = typical["value"].to_numpy(dtype="float64")
            error = typical["error"].to_numpy(dtype="float64")
            upper = pg.PlotDataItem(x, value + error, pen=pg.mkPen(None))
            lower = pg.PlotDataItem(x, value - error, pen=pg.mkPen(None))
            plot.addItem(upper)
            plot.addItem(lower)
            plot.addItem(pg.FillBetweenItem(upper, lower, brush=pg.mkBrush(*TYPICAL_BAND)))
            plot.plot(x, value, pen=pg.mkPen(REFERENCE_COLOUR, width=1.5))

        recorded = pd.concat([forward.part(target, "recent")[["time", "actual"]],
                              typical[["time", "actual"]].dropna()]).sort_values("time")
        if len(recorded):
            x, y = with_breaks(to_seconds(recorded["time"]),
                               recorded["actual"].to_numpy(dtype="float64"), step)
            plot.plot(x, y, pen=pg.mkPen(theme.SERIES[0], width=2), connect="finite")

        points = forward.part(target, "model")
        if len(points):
            x = to_seconds(points["time"])
            y = points["value"].to_numpy(dtype="float64")
            error = points["error"].to_numpy(dtype="float64")
            plot.addItem(pg.ErrorBarItem(x=x, y=y, height=2 * error, beam=step * 1.5,
                                         pen=pg.mkPen(theme.SERIES[1], width=1.5)))
            plot.addItem(pg.ScatterPlotItem(x=x, y=y, size=9, brush=pg.mkBrush(theme.SERIES[1]),
                                            pen=pg.mkPen(theme.SURFACE, width=1)))

        origin = pg.InfiniteLine(pos=to_seconds(pd.Series([forward.origin]))[0], angle=90,
                                 movable=False, pen=pg.mkPen(theme.MUTED, width=1,
                                                             style=Qt.DashLine))
        plot.addItem(origin, ignoreBounds=True)
        plot.enableAutoRange()

        checked = int(typical["actual"].notna().sum()) if len(typical) else 0
        text = (f"The dashed line is {forward.origin:%d %B %H:%M}, the latest moment with six hours "
                f"of unbroken readings before it. Orange points: the model with the lowest error on "
                f"the test days, trained again on every recorded day; the bar is its average test "
                f"error. Grey: the average of all recorded days at each time of day; it does not "
                f"use the latest readings, so its error does not grow with time ahead. ")
        text += (f"{checked} of the next 24 hours' 15-minute steps were recorded and are drawn in "
                 f"blue for comparison; the typical day includes them, so this is not an "
                 f"independent check. " if checked else
                 "Nothing was recorded in the next 24 hours, so this cannot be checked. ")
        text += ("After the recording ends, the Scenarios page uses the typical day's daily "
                 "average as its predicted conditions.")
        notes = " ".join(forward.notes)
        self.forward_note.setText(text + (" " + notes if notes else ""))

    # ---- training -----------------------------------------------------------------

    def _train(self) -> None:
        if self._worker is not None:
            return
        self.train_button.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        self.run_note.setText("Training and testing the models. The rest of the window stays usable.")
        self._worker = _TrainingWorker(self.session)
        self._worker.progressed.connect(self._progressed)
        self._worker.failed.connect(lambda text: self.run_note.setText(f"Training failed: {text}"))
        self._worker.finished.connect(self._trained)
        self._worker.start()

    def _progressed(self, done: int, total: int, label: str) -> None:
        self.progress.setRange(0, total)
        self.progress.setValue(done)
        if done < total:
            self.run_note.setText(f"Training and testing: {label} ({done + 1} of {total}).")

    def _trained(self) -> None:
        failed = self.run_note.text().startswith("Training failed")
        self._worker = None
        self.train_button.setEnabled(True)
        self.progress.setVisible(False)
        if not failed:
            self.reload()

    def wait_for_worker(self) -> None:
        if self._worker is not None:
            self._worker.wait()
