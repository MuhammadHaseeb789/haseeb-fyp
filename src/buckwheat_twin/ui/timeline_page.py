"""Crop Timeline: the season from sowing to harvest — past, now and the days ahead.

One time line runs from sowing to a month past today. Up to today it shows
the bed as it was (the measured plants and the recorded climate); today is
marked; after today the growth model carries the plants on through the
expected weather. Move the slider, or click a chart, to read any day: its
plants, climate, flowers and the camera photo of that day.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pyqtgraph as pg
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QPushButton, QSlider, QVBoxLayout, QWidget

from ..analysis import science
from ..ml import growth
from . import charts, theme
from .crop import CropState
from .photo_view import PhotoView
from .session import Session
from .widgets import PageHeader, Segmented, card, card_title, label, page_layout

AHEAD_DAYS = 30
SERIES = (("height", "Plant height", "in", "teal"), ("leaves", "Leaves per plant", "", "green"),
          ("branches", "Branches per plant", "", "violet"))


class TimelinePage(QWidget):
    show_day_in_3d = Signal(object)

    def __init__(self, session: Session, crop: CropState):
        super().__init__()
        self.setObjectName("page")
        self.session, self.crop = session, crop
        self._day: pd.Timestamp | None = None
        self._markers = []

        outer = page_layout(self)
        header = PageHeader("Crop Timeline",
                            "The whole season on one line: the bed as it was, as it is today, and as "
                            "the growth model expects it in the days ahead.")
        self.open_3d = QPushButton("  See this day in 3D")
        self.open_3d.setObjectName("primary")
        self.open_3d.clicked.connect(lambda: self._day is not None and self.show_day_in_3d.emit(self._day))
        header.actions.addWidget(self.open_3d)
        outer.addWidget(header)

        # ---- the slider ----
        strip, strip_layout = card((20, 14, 20, 14), 8)
        top = QHBoxLayout()
        self.phase = Segmented([("past", "Past", None), ("now", "Now", None), ("future", "Future", None)], "now")
        self.phase.chosen.connect(self._phase)
        top.addWidget(self.phase)
        top.addSpacing(16)
        self.day_label = label("", "bigValue")
        top.addWidget(self.day_label)
        self.day_kind = label("", "muted")
        top.addWidget(self.day_kind, 0, Qt.AlignmentFlag.AlignBottom)
        top.addStretch(1)
        self.span_label = label("", "faint")
        top.addWidget(self.span_label)
        strip_layout.addLayout(top)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.valueChanged.connect(self._slid)
        strip_layout.addWidget(self.slider)
        ends = QHBoxLayout()
        self.start_text, self.today_text, self.end_text = label("", "caption"), label("", "caption"), label("", "caption")
        ends.addWidget(self.start_text)
        ends.addStretch(1)
        ends.addWidget(self.today_text)
        ends.addStretch(1)
        ends.addWidget(self.end_text)
        strip_layout.addLayout(ends)
        outer.addWidget(strip)

        body = QHBoxLayout()
        body.setSpacing(16)
        outer.addLayout(body, 1)

        charts_col = QVBoxLayout()
        charts_col.setSpacing(16)
        growth_card, growth_layout = card((18, 14, 18, 12), 6)
        growth_layout.addLayout(card_title("Plants", ("sprout", "green"),
                                           note="height (in), leaves and branches per plant"))
        self.legend = label("", "", rich=True)
        growth_layout.addWidget(self.legend)
        self.growth_plot = charts.day_plot(200)
        growth_layout.addWidget(self.growth_plot, 1)
        charts_col.addWidget(growth_card, 3)
        climate_card, climate_layout = card((18, 14, 18, 12), 6)
        climate_layout.addLayout(card_title("Climate and flowers", ("thermo", "teal"),
                                            note="daily mean temperature, light and flower clusters"))
        self.climate_legend = label("", "", rich=True)
        climate_layout.addWidget(self.climate_legend)
        self.climate_plot = charts.day_plot(160)
        climate_layout.addWidget(self.climate_plot, 1)
        charts_col.addWidget(climate_card, 2)
        body.addLayout(charts_col, 1)

        side = QVBoxLayout()
        side.setSpacing(16)
        side_host = QWidget()
        side_host.setFixedWidth(390)
        side_host.setLayout(side)
        side.setContentsMargins(0, 0, 0, 0)
        day_card, day_layout = card((18, 14, 18, 14), 8)
        day_layout.addLayout(card_title("The day", ("cal", "teal")))
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(7)
        self.facts = {}
        names = (("stage", "Stage"), ("height", "Plant height"), ("leaves", "Leaves per plant"),
                 ("branches", "Branches per plant"), ("gdd", "Thermal age"), ("temp", "Air temperature"),
                 ("vpd", "VPD (daytime)"), ("dli", "Light (DLI)"), ("flowers", "Flower clusters"))
        for row, (key, name) in enumerate(names):
            grid.addWidget(label(name, "caption"), row, 0)
            value = label("–", "readoutValue")
            value.setAlignment(Qt.AlignmentFlag.AlignRight)
            grid.addWidget(value, row, 1)
            self.facts[key] = value
        day_layout.addLayout(grid)
        side.addWidget(day_card)
        photo_card, photo_layout = card((10, 10, 10, 10), 6)
        self.photo = PhotoView()
        self.photo.setMinimumHeight(200)
        photo_layout.addWidget(self.photo, 1)
        self.photo_caption = label("", "caption")
        photo_layout.addWidget(self.photo_caption)
        side.addWidget(photo_card, 1)
        body.addWidget(side_host)

        for plot in (self.growth_plot, self.climate_plot):
            plot.scene().sigMouseClicked.connect(lambda event, p=plot: self._clicked(p, event))
        crop.updated.connect(self.refresh)
        theme.notifier().changed.connect(self.refresh)
        self.refresh()

    # ---- the range ----------------------------------------------------------------------

    def _span(self):
        outlook = self.crop.outlook
        today = pd.Timestamp.now().normalize()
        sown = outlook.sowing if outlook is not None else (self.session.sowing_date or today - pd.Timedelta(days=60))
        return sown, today, today + pd.Timedelta(days=AHEAD_DAYS)

    def refresh(self) -> None:
        sown, today, end = self._span()
        self.slider.blockSignals(True)
        self.slider.setRange(0, (end - sown).days)
        if self._day is None:
            self._day = today
        self.slider.setValue((self._day - sown).days)
        self.slider.blockSignals(False)
        self.start_text.setText(f"Sown {sown:%d %b}")
        self.today_text.setText(f"Today {today:%d %b}")
        self.end_text.setText(f"{end:%d %b}")
        self.span_label.setText(f"{(today - sown).days} days since sowing")
        self._draw()
        self._show_day()

    def _draw(self) -> None:
        outlook = self.crop.outlook
        sown, today, end = self._span()
        p = theme.current()
        self.growth_plot.clear()
        self.climate_plot.clear()
        self._markers = []
        if outlook is None:
            return
        charts.ahead_region(self.growth_plot, today, end)
        charts.ahead_region(self.climate_plot, today, end)
        keys = []
        for key, name, _, colour in SERIES:
            values = outlook.series(key)
            scale = 1.0 if key == "height" else 3.0
            past = values[values.index <= today]
            ahead = values[values.index >= past.index.max()] if len(past) else values
            charts.line(self.growth_plot, past.index, past * scale, colour, fill=key == "height")
            charts.line(self.growth_plot, ahead.index, ahead * scale, colour, dashed=True)
            keys.append((name + ("" if key == "height" else " ×3"), theme.colour(colour)))
        self.legend.setText(theme.legend_html(keys) + "&nbsp;&nbsp;&nbsp;" + theme.quiet("dashed: the days ahead"))
        days = outlook.conditions
        days = days[days.index <= end]
        charts.line(self.climate_plot, days.index, days["t_mean"], "orange")
        charts.bars(self.climate_plot, days.index, days["dli"] * 2, "amber", alpha=0.35)
        estimate = self.crop.estimate
        flower_key = []
        if estimate is not None:
            clusters = estimate.daily["clusters"]
            measured = clusters[~estimate.daily["ahead"]]
            charts.line(self.climate_plot, measured.index, measured / 4, "violet", symbol="o", width=1.6)
            ahead = clusters[estimate.daily["ahead"]]
            if len(ahead):
                charts.line(self.climate_plot, ahead.index, ahead / 4, "violet", dashed=True, width=1.6)
            flower_key = [("Flower clusters ÷4", theme.colour("violet"))]
        self.climate_legend.setText(theme.legend_html([("Air °C", p.orange), ("DLI ×2", p.amber)] + flower_key))
        for plot in (self.growth_plot, self.climate_plot):
            charts.today_marker(plot, today)
            cursor = pg.InfiniteLine(pos=0, angle=90, movable=False,
                                     pen=pg.mkPen(theme.qcolor(p.tx2), width=1.2))
            plot.addItem(cursor)
            self._markers.append(cursor)
            plot.setXRange(float(charts.seconds([sown])[0]), float(charts.seconds([end])[0]), padding=0.01)

    # ---- choosing a day ---------------------------------------------------------------

    def _phase(self, key: str) -> None:
        sown, today, _ = self._span()
        self.set_day({"past": sown + (today - sown) / 2, "now": today,
                      "future": today + pd.Timedelta(days=14)}[key].normalize())

    def _slid(self, value: int) -> None:
        sown, _, _ = self._span()
        self._day = sown + pd.Timedelta(days=value)
        self._show_day()

    def _clicked(self, plot, event) -> None:
        point = plot.getPlotItem().vb.mapSceneToView(event.scenePos())
        day = (pd.Timestamp("1970-01-01") + pd.Timedelta(seconds=float(point.x()))).normalize()
        self.set_day(day)

    def set_day(self, day: pd.Timestamp) -> None:
        sown, _, end = self._span()
        day = min(max(pd.Timestamp(day).normalize(), sown), end)
        self.slider.setValue((day - sown).days)

    def _show_day(self) -> None:
        day = self._day
        if day is None:
            return
        sown, today, _ = self._span()
        for marker in self._markers:
            marker.setPos(float(charts.seconds([day + pd.Timedelta(hours=12)])[0]))
        self.day_label.setText(f"{day:%a %d %b %Y}")
        kind = "Today" if day == today else ("Past" if day < today else "Future")
        self.day_kind.setText(f"{kind} · day {(day - sown).days} after sowing")
        self.phase.set_current("now" if day == today else ("past" if day < today else "future"))
        outlook = self.crop.outlook
        state = outlook.state_on(day) if outlook is not None else None
        if state is not None:
            self.facts["height"].setText(f"{state['height']:.1f} in  ({state['height'] * growth.CM_PER_INCH:.0f} cm)")
            self.facts["leaves"].setText(f"{state['leaves']:.1f}")
            self.facts["branches"].setText(f"{state['branches']:.1f}")
        else:
            for key in ("height", "leaves", "branches"):
                self.facts[key].setText("–")
        days = outlook.conditions if outlook is not None else self.crop.conditions
        if days is not None and not days.empty and day in days.index:
            row = days.loc[day]
            self.facts["stage"].setText(science.crop_stage(float(row["cum_gdd"])))
            self.facts["gdd"].setText(f"{row['cum_gdd']:,.0f} °C·day")
            self.facts["temp"].setText(f"{row['t_mean']:.1f} °C  ({row['t_min']:.0f}–{row['t_max']:.0f})")
            self.facts["vpd"].setText(f"{row['vpd_day']:.2f} kPa · {science.vpd_state(row['vpd_day'])[0]}")
            self.facts["dli"].setText(f"{row['dli']:.1f} mol/m²/day")
        else:
            for key in ("stage", "gdd", "temp", "vpd", "dli"):
                self.facts[key].setText("–")
        estimate = self.crop.estimate
        if estimate is not None and day in estimate.daily.index and np.isfinite(estimate.daily.at[day, "clusters"]):
            self.facts["flowers"].setText(f"{estimate.daily.at[day, 'clusters']:,.0f}")
        else:
            self.facts["flowers"].setText("–")
        self._show_photo(day)

    def _show_photo(self, day: pd.Timestamp) -> None:
        photos = self.session.photos
        if photos is None or photos.empty:
            self.photo.show_message("")
            return
        ok = photos[photos["photo_status"] == "OK"]
        if ok.empty:
            self.photo.show_message("")
            return
        target = min(day, pd.Timestamp.now().normalize()) + pd.Timedelta(hours=12)
        hours = ok["timestamp"].dt.hour
        daylight = ok[(hours >= 9) & (hours < 16)]
        pool = daylight if not daylight.empty else ok
        if day > pd.Timestamp.now().normalize():
            pool = pool[pool["timestamp"] <= target]
            if pool.empty:
                pool = ok
        nearest = pool.loc[(pool["timestamp"] - target).abs().idxmin()]
        self.photo.show_photo(nearest["path"])
        self.photo_caption.setText(f"Camera · {nearest['timestamp']:%d %b %H:%M}")

