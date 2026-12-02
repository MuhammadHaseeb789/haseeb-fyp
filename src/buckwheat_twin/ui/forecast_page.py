"""Climate Outlook: forecasts of the greenhouse climate from models trained on
the recorded data.

The Outlook tab shows one card per forecast measurement: the newest reading,
the last day recorded and the day ahead (the typical day with its usual error),
the model forecasts 1 and 3 hours ahead with their usual error on test days the
models never saw, and whether they beat a simple guess (repeating the last
value, or the average for that time of day). Beside them, the accuracy of the
best model per measurement. The other tabs show how every model did.

Nothing here changes the models: the page shows what evaluate.py and
forward.py stored. The forecasts start from the end of the recorded data,
not from today, and the page says so.
"""

from __future__ import annotations

import pandas as pd
import pyqtgraph as pg
from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QBoxLayout, QComboBox, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
                               QProgressBar, QPushButton, QTableView, QTabWidget, QVBoxLayout,
                               QWidget)

from ..ml import dataset
from ..ml.evaluate import evaluate, summary_sentence
from ..ml.forward import ForwardForecast, forward_forecast
from ..ml.models import MODEL_BY_KEY, deep_learning_available
from . import charts
from . import icons, theme
from .history_page import area_brush
from .session import Session, to_seconds, with_breaks
from .table_model import DataFrameModel
from .widgets import (Card, FlowGrid, PageHeader, Spinner, card, card_title, clear_layout, label,
                      page_layout, set_status, status_chip)

CLEAR_GAIN = 0.05          # a model must be this much better than a simple guess to count
TARGET_BADGES = {"air_temp": ("thermo", "teal"), "humidity": ("drop", "blue"),
                 "soil_temp_1": ("thermo", "emerald"), "co2": ("cloud", "cyan")}
WIDE = 1500


class _TrainingWorker(QThread):
    progressed = Signal(int, int, str)
    failed = Signal(str)

    def __init__(self, session: Session, forward_only: bool = False):
        super().__init__()
        self._session = session
        self._forward_only = forward_only

    def run(self) -> None:
        try:
            from .crop import combined_readings
            readings = combined_readings(self._session)      # recorded + every live reading stored
            jobs = len(dataset.TARGETS) * len(dataset.HORIZONS_HOURS)

            def progress(done: int, total: int, text: str) -> None:
                self.progressed.emit(done, total + 1, text)

            if self._forward_only:
                stored = self._session.store.load_forecasts()
                if stored is None:
                    return
                metrics, deep = stored[1], bool(stored[0].get("deep_learning", True))
            else:
                result = evaluate(self._session.clean, progress=progress)
                self._session.store.save_forecasts(result)
                metrics, deep = result.metrics, result.deep_learning
            self.progressed.emit(jobs, jobs + 1, "forecasting from the latest readings")
            forward = forward_forecast(readings, metrics, include_deep=deep)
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


def trust(metrics: pd.DataFrame, target: str, hours: int) -> tuple[str, str, str]:
    """(short verdict, status level, explanation) for one forecast, from the test days."""
    rows = metrics[(metrics["target"] == target) & (metrics["horizon_hours"] == hours)] \
        if not metrics.empty else metrics
    if rows.empty:
        return "Not tested", "neutral", "No test result exists for this forecast."
    best = rows.sort_values("mae").iloc[0]
    baseline = rows[rows["kind"] == "Baseline"].sort_values("mae").iloc[0]
    if best["kind"] == "Baseline" or best["mae"] >= baseline["mae"] * (1 - CLEAR_GAIN):
        return ("No better than simple guess", "neutral",
                f"On the test days no model beat {MODEL_BY_KEY[baseline['model']].phrase} by "
                f"{CLEAR_GAIN:.0%} or more.")
    gain = 1 - best["mae"] / baseline["mae"]
    return ("Beats simple guess", "good",
            f"{MODEL_BY_KEY[best['model']].name} was {gain:.0%} more accurate than "
            f"{MODEL_BY_KEY[baseline['model']].phrase} on the test days.")


def value_text(value: float, unit: str) -> str:
    decimals = 0 if unit == "ppm" else 1
    return f"{value:,.{decimals}f}"


def _alpha(colour: str, alpha: float) -> QColor:
    result = theme.qcolor(colour)
    result.setAlphaF(alpha)
    return result


class OutlookCard(Card):
    """One measurement: the newest value, the next hours, and a chart of the last day
    recorded and the day ahead. Click to open its model results."""
    chosen = Signal(str)

    def __init__(self, target: str):
        super().__init__()
        self.target = target
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumWidth(360)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 12)
        layout.setSpacing(6)
        self.verdict = status_chip("", "neutral")
        name, unit = dataset.TARGETS[target]
        layout.addLayout(card_title(name, TARGET_BADGES[target], right=[self.verdict]))
        value_row = QHBoxLayout()
        value_row.setSpacing(6)
        self.value = label("–", "bigValue")
        value_row.addWidget(self.value, 0, Qt.AlignmentFlag.AlignBaseline)
        self.unit = label(f"{unit} now", "metricUnit")
        value_row.addWidget(self.unit, 0, Qt.AlignmentFlag.AlignBaseline)
        value_row.addStretch(1)
        self.ahead = label("", "muted", rich=True)
        value_row.addWidget(self.ahead, 0, Qt.AlignmentFlag.AlignBaseline)
        layout.addLayout(value_row)
        self.plot = charts.Plot(axisItems={"bottom": pg.DateAxisItem(utcOffset=0)})
        self.plot.setMinimumHeight(200)
        self.plot.setMouseEnabled(x=False, y=False)
        self.plot.showGrid(x=False, y=True)
        theme.style_plot(self.plot)
        layout.addWidget(self.plot, 1)
        self.legend = label("", "", rich=True)
        layout.addWidget(self.legend)
        self.plot.scene().sigMouseClicked.connect(lambda event: self.chosen.emit(self.target))

    def set_rows(self, rows: list[dict]) -> None:
        """The model forecasts as one short line: 'In 1 h 23.5 · In 3 h 24.1'."""
        p = theme.current()
        self.rows_data = rows
        self.ahead.setText(" &nbsp;·&nbsp; ".join(
            f"{row['ahead']} <b style='color:{p.tx}'>{row['value']}</b>" for row in rows))
        self.ahead.setToolTip("\n".join(f"{row['ahead']} ({row['time']}): {row['value']} {row['unit']} "
                                         f"{row['error']} · {row['model']} · {row['verdict']}" for row in rows))

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.chosen.emit(self.target)
        super().mouseReleaseEvent(event)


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

        outer = page_layout(self)
        header = PageHeader(
            "Forecasts",
            "Forecasts of the greenhouse climate: models trained on the recorded data forecast from the "
            "newest readings, live ones included, as they arrive.")
        self.run_note = label("", "faint")
        header.actions.addWidget(self.run_note)
        self.spinner = Spinner()
        header.actions.addWidget(self.spinner)
        self.progress = QProgressBar()
        self.progress.setFixedWidth(120)
        self.progress.setVisible(False)
        header.actions.addWidget(self.progress)
        self.train_button = QPushButton("  Train and evaluate")
        self.train_button.setObjectName("primary")
        self.train_button.setToolTip("Trains every model on the earlier recorded days, tests it on "
                                     "the later days, and forecasts past the end of the recording. "
                                     "About a minute; the window stays usable.")
        self.train_button.clicked.connect(self._train)
        header.actions.addWidget(self.train_button)
        outer.addWidget(header)

        self.banner = QFrame()
        self.banner.setObjectName("banner")
        row = QHBoxLayout(self.banner)
        row.setContentsMargins(16, 12, 16, 12)
        row.setSpacing(14)
        self.banner_icon = label()
        self.banner_icon.setFixedSize(36, 36)
        self.banner_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.banner_icon)
        self.intro = label("", "", wrap=True, rich=True)
        row.addWidget(self.intro, 1)
        outer.addWidget(self.banner)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_forward(), "Outlook")
        self.tabs.addTab(self._build_detail(), "How accurate are the models")
        self.summary_table = self._table()
        self.tabs.addTab(self._build_summary(), "All results")
        outer.addWidget(self.tabs, 1)
        self.tabs.currentChanged.connect(self._tab_changed)
        self._tab_changed()
        theme.notifier().changed.connect(self._theme_changed)
        self._paint_icons()
        self.reload()

    # ---- construction -------------------------------------------------------

    @staticmethod
    def _table() -> QTableView:
        view = QTableView()
        view.setEditTriggers(QTableView.NoEditTriggers)
        view.setSelectionBehavior(QTableView.SelectRows)
        view.setSelectionMode(QTableView.SingleSelection)
        view.setShowGrid(False)
        view.verticalHeader().setVisible(False)
        view.verticalHeader().setDefaultSectionSize(36)
        view.horizontalHeader().setStretchLastSection(True)
        view.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        view.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        return view

    @staticmethod
    def _chart() -> pg.PlotWidget:
        plot = charts.Plot(axisItems={"bottom": pg.DateAxisItem(utcOffset=0)})
        plot.setMouseEnabled(x=True, y=False)
        plot.showGrid(x=False, y=True)
        theme.style_plot(plot)
        plot.getPlotItem().getViewBox().setAutoVisible(y=True)
        return plot

    def _build_forward(self) -> QWidget:
        page = QWidget()
        body = QHBoxLayout(page)
        body.setContentsMargins(0, 16, 0, 0)
        body.setSpacing(18)
        self.cards_grid = FlowGrid(min_width=360, max_columns=2, allowed=(2, 1))
        self.outlook_cards: dict[str, OutlookCard] = {}
        for target in dataset.TARGETS:
            outlook = OutlookCard(target)
            outlook.chosen.connect(self._choose_target)
            self.cards_grid.add(outlook)
            self.outlook_cards[target] = outlook
        body.addWidget(self.cards_grid, 1)
        # the measurement shown on the "How accurate" tab (chosen by clicking a card)
        self.target_box = QComboBox(page)
        self.target_box.setVisible(False)
        for key, (name, _) in dataset.TARGETS.items():
            self.target_box.addItem(name, key)
        self.target_box.currentIndexChanged.connect(self._show_selection)

        frame, side = card((20, 16, 20, 18), 10)
        self.accuracy_period = label("", "cardTitleNote", wrap=True)
        side.addLayout(card_title("Model accuracy", ("gauge", "teal")))
        side.addWidget(self.accuracy_period)
        self.accuracy_grid = QGridLayout()
        self.accuracy_grid.setHorizontalSpacing(0)
        self.accuracy_grid.setVerticalSpacing(0)
        side.addLayout(self.accuracy_grid)
        side.addWidget(label("\"Error\" is the typical gap between the forecast and the reading on test "
                             "days the models never saw.", "muted", wrap=True))
        self.three_hour = QFrame()
        self.three_hour.setObjectName("bannerWarning")
        note_row = QHBoxLayout(self.three_hour)
        note_row.setContentsMargins(14, 12, 14, 12)
        note_row.setSpacing(12)
        self.three_hour_icon = label()
        self.three_hour_icon.setFixedSize(30, 30)
        self.three_hour_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        note_row.addWidget(self.three_hour_icon, 0, Qt.AlignmentFlag.AlignTop)
        self.three_hour_text = label("", "", wrap=True, rich=True)
        note_row.addWidget(self.three_hour_text, 1)
        side.addWidget(self.three_hour)
        for title, attribute in (("MODEL", "model_note"), ("LAST UPDATE", "update_note")):
            box = QFrame()
            box.setObjectName("inset")
            column = QVBoxLayout(box)
            column.setContentsMargins(14, 10, 14, 10)
            column.setSpacing(3)
            column.addWidget(label(title, "metricLabel"))
            text = label("", "muted", wrap=True)
            column.addWidget(text)
            setattr(self, attribute, text)
            side.addWidget(box)
        side.addStretch(1)
        self.side_holder = frame
        frame.setFixedWidth(360)
        body.addWidget(frame)
        return page

    def _build_detail(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 16, 0, 0)
        layout.setSpacing(12)
        controls = QHBoxLayout()
        controls.setSpacing(10)
        controls.addWidget(label("Measurement", "muted"))
        self.detail_target_box = QComboBox()
        self.detail_target_box.setMinimumWidth(190)
        for key, (name, _) in dataset.TARGETS.items():
            self.detail_target_box.addItem(name, key)
        self.detail_target_box.currentIndexChanged.connect(
            lambda i: self.target_box.setCurrentIndex(i))
        self.target_box.currentIndexChanged.connect(
            lambda i: self.detail_target_box.setCurrentIndex(i))
        controls.addWidget(self.detail_target_box)
        controls.addWidget(label("Ahead", "muted"))
        self.horizon_box = QComboBox()
        for hours in dataset.HORIZONS_HOURS:
            self.horizon_box.addItem(f"{hours} hour{'s' if hours > 1 else ''}", hours)
        self.horizon_box.currentIndexChanged.connect(self._show_selection)
        controls.addWidget(self.horizon_box)
        controls.addStretch(1)
        layout.addLayout(controls)
        frame, box = card((18, 16, 18, 12), 8, shadow=False)
        self.sentence = label("", "cardTitle", wrap=True)
        box.addWidget(self.sentence)
        self.model_table = self._table()
        self.model_table.setMinimumHeight(180)
        self.model_table.clicked.connect(self._model_clicked)
        box.addWidget(self.model_table)
        layout.addWidget(frame)

        frame, chart_layout = card((18, 16, 18, 12), 6, shadow=False)
        self.chart_title = label("", "cardTitle", rich=True)
        chart_layout.addWidget(self.chart_title)
        self.plot = self._chart()
        self.plot.setMinimumHeight(160)
        chart_layout.addWidget(self.plot, 1)
        layout.addWidget(frame, 1)
        return page

    def _build_summary(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 16, 0, 0)
        frame, box = card((18, 16, 18, 12), 8, shadow=False)
        self.summary_table.setMinimumHeight(200)
        box.addWidget(self.summary_table)
        layout.addWidget(frame, 1)
        return page

    def _paint_icons(self) -> None:
        p = theme.current()
        self.train_button.setIcon(icons.icon("cpu", p.on_accent, size=16))
        self.banner_icon.setStyleSheet(f"background: {theme.tint(p.accent, .18)}; border-radius: 10px;")
        self.banner_icon.setPixmap(icons.pixmap("info", p.accent, 19))
        self.three_hour_icon.setStyleSheet(f"background: {theme.tint(p.amber, .18)}; border-radius: 9px;")
        self.three_hour_icon.setPixmap(icons.pixmap("alert", p.amber, 16))

    # ---- loading and showing results --------------------------------------------

    def reload(self) -> None:
        stored = self.session.store.load_forecasts()
        torch_text = ("" if deep_learning_available() else
                      "PyTorch is not installed, so the LSTM and GRU networks are left out.")
        p = theme.current()
        if stored is None:
            self._metrics, self._predictions = pd.DataFrame(), pd.DataFrame()
            self._forward = None
            self.intro.setText("No models have been trained yet. Choose Train and evaluate: the "
                               "models learn from the earlier recorded days, are tested on the "
                               "later ones, and then forecast past the end of the recording. It "
                               "takes about a minute.")
            self.run_note.setText("")
            self.run_note.setToolTip(torch_text)
            self.accuracy_period.setText("")
        else:
            details, self._metrics, self._predictions = stored
            self._forward = self.session.store.load_forward()
            first = self.session.readings["timestamp"].min()
            start = details["test_start"]
            scored = self._predictions["time"]
            period = (f"{scored.min().day}–{scored.max().day} {scored.max():%B}" if len(scored)
                      else f"from {start:%d %B}")
            trained = f"{first.day}–{(start - pd.Timedelta(days=1)).day} {start:%B}"
            origin = self._forward.origin if self._forward is not None else None
            live_count, _, live_last = self.session.store.count_live()
            from_live = origin is not None and live_last is not None and \
                origin >= pd.Timestamp(live_last) - pd.Timedelta(hours=1)
            when = ((f"Forecasting from the live readings of "
                     f"<b style='color:{p.tx}'>{origin.day} {origin:%B %Y at %H:%M}</b>. " if from_live else
                     f"Forecasting from the newest readings, "
                     f"<b style='color:{p.tx}'>{origin.day} {origin:%B %Y at %H:%M}</b>; the forecast moves "
                     f"to the live readings once three hours of them are stored "
                     f"({live_count:,} stored so far). ") if origin is not None else "")
            self.intro.setText(f"<span style='color:{p.tx2}'>{when}Models were trained on "
                               f"{trained} and tested on {period}, days they never saw.</span>")
            created = details["created"]
            self.run_note.setText(f"Last trained {created.day} {created:%b %Y, %H:%M}")
            notes = " ".join(details["notes"])
            self.run_note.setToolTip(" ".join(part for part in (notes, torch_text) if part))
            self.accuracy_period.setText(f"test days {period}")
        self._fill_summary()
        self._fill_accuracy()
        self._show_selection()

    def _tab_changed(self) -> None:
        """The forecast distance applies to the model test, not to the outlook."""
        self.horizon_box.setEnabled(self.tabs.currentIndex() != 0)

    def _choose_target(self, target: str) -> None:
        self.target_box.setCurrentIndex(self.target_box.findData(target))
        self.tabs.setCurrentIndex(1)                 # its model results

    def _fill_summary(self) -> None:
        rows = []
        if not self._metrics.empty:
            for (target, hours), group in self._metrics.groupby(["target", "horizon_hours"], sort=False):
                best = group.sort_values("mae").iloc[0]
                base = group[group["kind"] == "Baseline"].sort_values("mae").iloc[0]
                unit = dataset.TARGETS[target][1]
                rows.append({
                    "measurement": dataset.TARGETS[target][0], "ahead": f"{hours} h",
                    "best": MODEL_BY_KEY[best["model"]].name, "best_error": f"±{best['mae']:.2f} {unit}",
                    "simple": MODEL_BY_KEY[base["model"]].name, "simple_error": f"±{base['mae']:.2f} {unit}",
                    "gain": _percent(1 - best["mae"] / base["mae"]) if best["kind"] != "Baseline" else "no gain",
                    "verdict": trust(self._metrics, target, hours)[0]})
        frame = pd.DataFrame(rows, columns=["measurement", "ahead", "best", "best_error", "simple",
                                            "simple_error", "gain", "verdict"])
        self._summary_model = DataFrameModel(frame, {
            "measurement": "Measurement", "ahead": "Ahead", "best": "Most accurate model",
            "best_error": "Its average error", "simple": "Best simple guess",
            "simple_error": "Its average error", "gain": "Error difference", "verdict": "Verdict"})
        self.summary_table.setModel(self._summary_model)
        self.summary_table.resizeColumnsToContents()

    def _fill_accuracy(self) -> None:
        """Model accuracy: the most accurate model per measurement and its test error at 1 and 3 h."""
        rows, tips = [], []
        metrics = self._metrics
        for target, (name, unit) in dataset.TARGETS.items():
            cells = {"measurement": name, "model": "–"}
            for hours in dataset.HORIZONS_HOURS:
                part = metrics[(metrics["target"] == target) & (metrics["horizon_hours"] == hours)] \
                    if not metrics.empty else metrics
                if part.empty:
                    cells[f"e{hours}"] = "–"
                    continue
                best = part.sort_values("mae").iloc[0]
                short = "%" if unit == "% RH" else unit
                cells[f"e{hours}"] = (f"±{best['mae']:.1f} ppm" if unit == "ppm"
                                      else f"±{best['mae']:.2f} {short}")
                if hours == dataset.HORIZONS_HOURS[0]:
                    cells["model"] = MODEL_BY_KEY[best["model"]].name
                else:
                    tips.append(f"{name}, {hours} h: {MODEL_BY_KEY[best['model']].name}")
            rows.append(cells)
        self.accuracy = pd.DataFrame(rows, columns=["measurement", "model", "e1", "e3"])
        clear_layout(self.accuracy_grid)
        p = theme.current()
        line = f"border-bottom: 1px solid {theme.qss(p.line)};"
        headers = ("Measurement", "1 h error", "3 h error")
        for column, text in enumerate(headers):
            cell = label(text.upper(), "metricLabel")
            cell.setStyleSheet(f"padding: 8px 4px; {line}")
            if column >= 1:
                cell.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.accuracy_grid.addWidget(cell, 0, column)
        for number, row in enumerate(self.accuracy.itertuples(), start=1):
            last = number == len(self.accuracy)
            for column, text in enumerate((row.measurement, row.e1, row.e3)):
                cell = label(text, "strong" if column == 0 else "")
                cell.setStyleSheet(f"padding: 9px 4px; font-size: 13px; {'' if last else line}")
                if column >= 1:
                    cell.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if column == 0:
                    cell.setToolTip(f"Best model at 1 h: {row.model}")
                self.accuracy_grid.addWidget(cell, number, column)
        models = sorted({r.model for r in self.accuracy.itertuples() if r.model != "–"})
        self.model_note.setText(("Best models on the test days: " + ", ".join(models) + ". Trained on the "
                                 "recorded readings and retrained with every new run.") if models else
                                "Not trained yet.")
        self.accuracy_grid.setColumnStretch(0, 1)
        tooltip = "Most accurate model at 3 h:\n" + "\n".join(tips) if tips else ""
        for index in range(self.accuracy_grid.count()):
            widget = self.accuracy_grid.itemAt(index).widget()
            if not widget.toolTip():
                widget.setToolTip(tooltip)
        verdicts = [trust(metrics, target, dataset.HORIZONS_HOURS[-1])[1]
                    for target in dataset.TARGETS] if not metrics.empty else []
        weak = bool(verdicts) and all(level != "good" for level in verdicts)
        self.three_hour.setVisible(weak)
        if weak:
            p = theme.current()
            self.three_hour_text.setText(
                f"<span style='color:{p.tx2}; font-size:13px'><b>{dataset.HORIZONS_HOURS[-1]}-hour "
                f"forecasts</b> are no better than a simple guess (the last value or the "
                f"hour-of-day average) for every measurement. Treat them as a typical-day guide.</span>")

    def _selection(self) -> tuple[str, int]:
        return self.target_box.currentData(), self.horizon_box.currentData()

    def _show_selection(self) -> None:
        self._fill_cards()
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
            "mae": [f"±{v:.2f} {unit}" for v in rows["mae"]],
            "rmse": [f"{v:.2f} {unit}" for v in rows["rmse"]],
            "vs_last": [_percent(v) for v in rows["skill_vs_last_value"]],
            "vs_hour": [_percent(v) for v in rows["skill_vs_hour_average"]],
            "n_test": rows["n_test"]})
        self._rows = rows
        self._table_model = _BoldRowModel(table, {
            "model": "Model", "kind": "Type", "mae": "Average error",
            "rmse": "Error, large misses weighted more (RMSE)",
            "vs_last": "Compared with the last value", "vs_hour": "Compared with the hour average",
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
        p = theme.current()
        model_rows = data[data["model"] == chosen].sort_values("time")
        reference = data[data["model"] == "hour_average"].sort_values("time")
        name, unit = dataset.TARGETS[target]
        keys = [("Recorded", p.blue), (MODEL_BY_KEY[chosen].name, p.orange)]
        if chosen != "hour_average":
            keys.append(("Hour-of-day average", p.slate))
        self.chart_title.setText(f"{name}, {hours} h ahead {theme.quiet(f'{unit} · test days only')}"
                                 f"{theme.legend_html(keys)}")
        step = pd.Timedelta(dataset.STEP).total_seconds()

        def line(rows, column, colour, width, dashed=False):
            x, y = with_breaks(to_seconds(rows["time"]), rows[column].to_numpy(dtype="float64"), step)
            style = Qt.PenStyle.DashLine if dashed else Qt.PenStyle.SolidLine
            self.plot.plot(x, y, pen=pg.mkPen(theme.qcolor(colour), width=width, style=style),
                           connect="finite")

        if chosen != "hour_average":
            line(reference, "predicted", p.slate, 1.5, dashed=True)
        line(model_rows, "actual", p.blue, 2)
        line(model_rows, "predicted", p.orange, 2)
        self.plot.enableAutoRange()

    # ---- the outlook ---------------------------------------------------------------

    def _fill_cards(self) -> None:
        forward = self._forward
        origin = forward.origin if forward is not None else None
        self.update_note.setText(f"Forecasting from {origin.day} {origin:%b %Y, %H:%M}" if origin is not None
                                 else "No forecast yet")
        for target, outlook in self.outlook_cards.items():
            unit = dataset.TARGETS[target][1]
            points = (forward.part(target, "model") if forward is not None and origin
                      is not None else pd.DataFrame())
            recent = forward.part(target, "recent") if forward is not None else pd.DataFrame()
            outlook.value.setText(value_text(float(recent["actual"].iloc[-1]), unit) if len(recent) else "–")
            if points.empty:
                outlook.set_rows([])
                set_status(outlook.verdict, "Not trained" if forward is None else "Not enough data",
                           "neutral")
                continue
            rows, levels = [], []
            for point in points.itertuples():
                verdict, level, why = trust(self._metrics, target, point.horizon_hours)
                levels.append(level)
                rows.append({"ahead": f"In {point.horizon_hours} h", "time": f"{point.time:%H:%M}",
                             "value": value_text(point.value, unit), "unit": unit,
                             "error": f"±{point.error:.2f}", "model": MODEL_BY_KEY[point.model].name,
                             "verdict": verdict, "level": level, "why": why})
            outlook.set_rows(rows)
            if all(level == "good" for level in levels):
                set_status(outlook.verdict, "Beats simple guess", "good")
            elif all(level != "good" for level in levels):
                set_status(outlook.verdict, "Typical-day guide", "neutral")
            else:
                set_status(outlook.verdict, "1 h beats simple guess", "good")

    def _draw_forward(self) -> None:
        forward = self._forward
        p = theme.current()
        step = pd.Timedelta(dataset.STEP).total_seconds()
        for target, outlook in self.outlook_cards.items():
            plot = outlook.plot
            plot.clear()
            outlook.legend.setText(theme.legend_html([("Recorded", p.accent), ("Model forecast", p.accent2),
                                                      ("Typical day ± usual error", p.slate)]))
            if forward is None or forward.origin is None or forward.values.empty:
                continue
            name, unit = dataset.TARGETS[target]
            origin = to_seconds(pd.Series([forward.origin]))[0]
            typical = forward.part(target, "typical")
            lows = []
            if len(typical):
                x = to_seconds(typical["time"])
                value = typical["value"].to_numpy(dtype="float64")
                error = typical["error"].to_numpy(dtype="float64")
                upper = pg.PlotDataItem(x, value + error, pen=pg.mkPen(None))
                lower = pg.PlotDataItem(x, value - error, pen=pg.mkPen(None))
                plot.addItem(upper)
                plot.addItem(lower)
                plot.addItem(pg.FillBetweenItem(upper, lower, brush=pg.mkBrush(_alpha(p.slate, 0.16))))
                plot.plot(x, value, pen=pg.mkPen(theme.qcolor(p.slate), width=1.6, style=Qt.DashLine))
                lows.append(float((value - error).min()))
            recorded = pd.concat([forward.part(target, "recent")[["time", "actual"]],
                                  typical[["time", "actual"]].dropna()]).sort_values("time")
            if len(recorded):
                x, y = with_breaks(to_seconds(recorded["time"]),
                                   recorded["actual"].to_numpy(dtype="float64"), step)
                finite = y[y == y]
                if len(finite):
                    lows.append(float(finite.min()))
                floor = min(lows) if lows else 0.0
                plot.plot(x, y, pen=pg.mkPen(theme.qcolor(p.accent), width=2.2), connect="finite",
                          fillLevel=floor, fillBrush=area_brush(p.accent))
            points = forward.part(target, "model")
            if len(points):
                x = to_seconds(points["time"])
                y = points["value"].to_numpy(dtype="float64")
                error = points["error"].to_numpy(dtype="float64")
                plot.addItem(pg.ErrorBarItem(x=x, y=y, height=2 * error, beam=step * 1.5,
                                             pen=pg.mkPen(theme.qcolor(p.accent2), width=2)))
                tips = [f"{t.day} {t:%b %H:%M} · in {h} h\n{value_text(v, unit)} {unit} ±{e:.2f}\n"
                        f"{MODEL_BY_KEY[m].name}"
                        for t, h, v, e, m in zip(points["time"], points["horizon_hours"], y, error,
                                                 points["model"])]
                plot.addItem(pg.ScatterPlotItem(x=x, y=y, size=11, brush=pg.mkBrush(theme.qcolor(p.accent2)),
                                                pen=pg.mkPen(theme.qcolor(p.card), width=2), hoverable=True,
                                                data=tips, tip=lambda x, y, data: data))
            charts.today_marker(plot, forward.origin, "now")
            plot.enableAutoRange()

    def _theme_changed(self) -> None:
        self._paint_icons()
        self.reload()

    # ---- training -----------------------------------------------------------------

    def start_live_updates(self) -> None:
        """Forecast again from the newest live readings every few minutes."""
        from PySide6.QtCore import QTimer
        self._live_timer = QTimer(self)
        self._live_timer.setInterval(5 * 60 * 1000)
        self._live_timer.timeout.connect(self._live_forecast)
        self._live_timer.start()
        self._live_seen = self.session.store.count_live()[0]

    def _live_forecast(self) -> None:
        count = self.session.store.count_live()[0]
        if count == self._live_seen or self._worker is not None or self._metrics.empty:
            return
        self._live_seen = count
        self._worker = _TrainingWorker(self.session, forward_only=True)
        self._worker.finished.connect(self._trained)
        self._worker.start()

    def _train(self) -> None:
        if self._worker is not None:
            return
        self.train_button.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        self.spinner.start()
        self.run_note.setText("Training and testing the models…")
        self._worker = _TrainingWorker(self.session)
        self._worker.progressed.connect(self._progressed)
        self._worker.failed.connect(lambda text: self.run_note.setText(f"Training failed: {text}"))
        self._worker.finished.connect(self._trained)
        self._worker.start()

    def _progressed(self, done: int, total: int, text: str) -> None:
        self.progress.setRange(0, total)
        self.progress.setValue(done)
        if done < total:
            self.run_note.setText(f"Training: {text} ({done + 1} of {total})")

    def _trained(self) -> None:
        failed = self.run_note.text().startswith("Training failed")
        self._worker = None
        self.train_button.setEnabled(True)
        self.progress.setVisible(False)
        self.spinner.stop()
        if not failed:
            self.reload()

    def wait_for_worker(self) -> None:
        if self._worker is not None:
            self._worker.wait()
