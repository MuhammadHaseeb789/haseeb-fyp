"""Crop Timeline: the season from sowing to harvest — past, now and the days ahead.

One time line runs from sowing to a month past today. Up to today it shows
the bed as it was (the measured plants and the recorded climate); today is
marked; after today the growth model carries the plants on through the
expected weather. The band at the top shows the crop's stages (from its thermal
age); move the slider, or click a chart, to read any day: its plants, flowers,
climate and the camera photo of that day.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pyqtgraph as pg
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QPushButton, QSlider, QVBoxLayout, QWidget

from ..analysis import science
from ..ml import growth
from . import charts, theme
from .crop import CropState
from .photo_view import PhotoView
from .session import Session
from .widgets import FlowGrid, PageHeader, Segmented, card, card_title, label, page_layout

AHEAD_DAYS = 30
STAGE_TEXT = {
    "Emergence": "The seedlings are up; the first true leaves are opening.",
    "Vegetative": "The plants are building leaves and stem; growth follows warmth.",
    "Branching": "Side branches form and the first flower buds appear.",
    "Flowering": "Flower clusters open day after day; pollination decides how many set seed.",
    "Seed filling": "The plants are close to full height. Flowering has passed its peak and seeds are "
                    "filling; growth now depends on light more than warmth.",
    "Ripening": "The seeds are turning brown; harvest when about three quarters are ripe.",
}
SERIES = (("height", "Plant height", "in", "teal"), ("leaves", "Leaves per plant", "", "blue"),
          ("branches", "Branches per plant", "", "violet"))


class StageBand(QWidget):
    """The crop's stages from sowing to the end of the time line as rounded blocks:
    stages already passed in a light accent tint, today's stage in the accent, the
    stages ahead in a quiet grey."""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(34)
        self.blocks: list[tuple[str, float, float]] = []      # name, start share, end share
        self.today = 0.0
        theme.notifier().changed.connect(self.update)

    def set_blocks(self, blocks, today: float) -> None:
        self.blocks, self.today = blocks, today
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        p = theme.current()
        font = QFont(theme.FONT_FAMILY)
        font.setPixelSize(13)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        width = self.width()
        for name, start, end in self.blocks:
            box = QRectF(start * width + 2, 1, max(0.0, (end - start) * width - 4), self.height() - 2)
            if box.width() < 2:
                continue
            current = start <= self.today < end
            if current:
                fill, ink = theme.qcolor(p.accent), theme.qcolor(p.on_accent)
            elif end <= self.today:
                fill = theme.qcolor(p.accent)
                fill.setAlphaF(0.22)
                ink = theme.qcolor(p.tx2)
            else:
                fill, ink = theme.qcolor(p.neutral), theme.qcolor(p.tx2)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(box, 10, 10)
            painter.setPen(ink)
            if painter.fontMetrics().horizontalAdvance(name) < box.width() - 8:
                painter.drawText(box, Qt.AlignmentFlag.AlignCenter, name)


class TimelinePage(QWidget):
    show_day_in_3d = Signal(object)

    def __init__(self, session: Session, crop: CropState):
        super().__init__()
        self.setObjectName("page")
        self.session, self.crop = session, crop
        self._day: pd.Timestamp | None = None
        self._markers = []
        self.facts: dict[str, object] = {}

        outer = page_layout(self)
        header = PageHeader("Crop Timeline",
                            "The whole season on one line: the bed as it was, as it is today, and as "
                            "the growth model expects it in the days ahead.")
        self.phase = Segmented([("past", "Past", None), ("now", "Now", None), ("future", "Future", None)], "now")
        self.phase.chosen.connect(self._phase)
        header.actions.addWidget(self.phase)
        self.open_3d = QPushButton("  See this day in 3D")
        self.open_3d.setObjectName("primary")
        self.open_3d.clicked.connect(lambda: self._day is not None and self.show_day_in_3d.emit(self._day))
        header.actions.addWidget(self.open_3d)
        outer.addWidget(header)

        # ---- the stages and the slider ----
        strip, strip_layout = card((22, 18, 22, 14), 10)
        self.stages = StageBand()
        strip_layout.addWidget(self.stages)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.valueChanged.connect(self._slid)
        strip_layout.addWidget(self.slider)
        ends = QHBoxLayout()
        self.start_text, self.end_text = label("", "muted"), label("", "muted")
        self.day_label = label("", "strong")
        self.day_kind = label("", "muted")
        self.span_label = label("", "faint")
        ends.addWidget(self.start_text)
        ends.addStretch(1)
        ends.addWidget(self.day_label)
        ends.addStretch(1)
        ends.addWidget(self.end_text)
        strip_layout.addLayout(ends)
        self.today_text = self.day_kind          # kept under its old name
        outer.addWidget(strip)

        body = QHBoxLayout()
        body.setSpacing(16)
        outer.addLayout(body, 1)

        growth_card, growth_layout = card((18, 14, 18, 16), 8)
        self.legend = label("", "", rich=True)
        growth_layout.addLayout(card_title("Plant height (in)", ("sprout", "green"), right=[self.legend]))
        self.growth_plot = charts.day_plot(260)
        growth_layout.addWidget(self.growth_plot, 1)
        growth_layout.addLayout(self._insets("plants", (("height", "Height"), ("leaves", "Leaves"),
                                                         ("branches", "Branches"))))
        body.addWidget(growth_card, 1)

        climate_card, climate_layout = card((18, 14, 18, 16), 8)
        self.climate_legend = label("", "", rich=True)
        climate_layout.addLayout(card_title("Flower clusters", ("sprout", "teal"), right=[self.climate_legend]))
        self.climate_plot = charts.day_plot(260)
        climate_layout.addWidget(self.climate_plot, 1)
        climate_layout.addLayout(self._insets("flowers", (("flowers", "Clusters"), ("gdd", "Thermal age"),
                                                           ("temp", "Air temp"))))
        body.addWidget(climate_card, 1)

        day_card, day_layout = card((18, 14, 18, 16), 10)
        day_card.setFixedWidth(320)
        day_layout.addLayout(card_title("The day", ("cal", "teal")))
        self.photo = PhotoView()
        self.photo.setMinimumHeight(220)
        day_layout.addWidget(self.photo, 1)
        self.photo_caption = label("", "caption")
        day_layout.addWidget(self.photo_caption)
        self.day_title = label("", "kpiValue", wrap=True)
        day_layout.addWidget(self.day_title)
        self.day_text = label("", "muted", wrap=True)
        day_layout.addWidget(self.day_text)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(5)
        for row, (key, name) in enumerate((("stage", "Stage"), ("vpd", "VPD (daytime)"), ("dli", "Light (DLI)"))):
            grid.addWidget(label(name, "caption"), row, 0)
            value = label("–", "readoutValue")
            value.setAlignment(Qt.AlignmentFlag.AlignRight)
            grid.addWidget(value, row, 1)
            self.facts[key] = value
        day_layout.addLayout(grid)
        body.addWidget(day_card)

        for plot in (self.growth_plot, self.climate_plot):
            plot.scene().sigMouseClicked.connect(lambda event, p=plot: self._clicked(p, event))
        crop.updated.connect(self.refresh)
        theme.notifier().changed.connect(self.refresh)
        self.refresh()

    def _insets(self, name: str, items) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(10)
        for key, title in items:
            tile = QFrame()
            tile.setObjectName("inset")
            column = QVBoxLayout(tile)
            column.setContentsMargins(12, 9, 12, 9)
            column.setSpacing(1)
            column.addWidget(label(title.upper(), "metricLabel"))
            value = label("–", "kpiValue")
            column.addWidget(value)
            row.addWidget(tile, 1)
            self.facts[key] = value
        return row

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
        self.start_text.setText(f"Sown {sown.day} {sown:%b}")
        harvest = self.crop.estimate.harvest_day if self.crop.estimate is not None else None
        self.end_text.setText(f"Harvest about {harvest.day} {harvest:%b}" if harvest is not None
                              else f"{end.day} {end:%b}")
        self.span_label.setText(f"{(today - sown).days} days since sowing")
        self._stages(sown, today, end)
        self._draw()
        self._show_day()

    def _stages(self, sown, today, end) -> None:
        outlook = self.crop.outlook
        days = outlook.conditions if outlook is not None else self.crop.conditions
        total = max((end - sown).days, 1)
        blocks = []
        if days is not None and not days.empty:
            days = days[(days.index >= sown) & (days.index <= end)]
            names = [science.crop_stage(float(v)) for v in days["cum_gdd"]]
            start_index = 0
            for i in range(1, len(names) + 1):
                if i == len(names) or names[i] != names[start_index]:
                    first = (days.index[start_index] - sown).days / total
                    last = ((days.index[i - 1] - sown).days + 1) / total
                    blocks.append((names[start_index], first, min(last, 1.0)))
                    start_index = i
        self.stages.set_blocks(blocks, (today - sown).days / total)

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
        height = outlook.series("height")
        past = height[height.index <= today]
        ahead = height[height.index >= past.index.max()] if len(past) else height
        charts.line(self.growth_plot, past.index, past, "teal", fill=True)
        if len(ahead):
            import pyqtgraph as pg
            low = charts.line(self.growth_plot, ahead.index, ahead * 0.95, "teal", width=0)
            high = charts.line(self.growth_plot, ahead.index, ahead * 1.05, "teal", width=0)
            shade = theme.qcolor(p.accent)
            shade.setAlphaF(0.12)
            self.growth_plot.addItem(pg.FillBetweenItem(low, high, brush=shade))
            charts.line(self.growth_plot, ahead.index, ahead, "teal", dashed=True)
        self.growth_plot.setYRange(0, max(float(height.max()) * 1.12, 1), padding=0)
        self.legend.setText(theme.legend_html([("Recorded", p.accent), ("Expected", p.accent2)]))
        estimate = self.crop.estimate
        if estimate is not None:
            clusters = estimate.daily["clusters"]
            measured = clusters[~estimate.daily["ahead"]]
            charts.line(self.climate_plot, measured.index, measured, "teal", fill=True)
            ahead = clusters[estimate.daily["ahead"]]
            if len(ahead):
                joined = pd.concat([measured.tail(1), ahead]) if len(measured) else ahead
                charts.line(self.climate_plot, joined.index, joined, "teal", dashed=True)
            top = float(np.nanmax(clusters.to_numpy(dtype="float64"))) if clusters.notna().any() else 10
            self.climate_plot.setYRange(0, max(top * 1.15, 5), padding=0)
        self.climate_legend.setText(theme.legend_html([("Recorded", p.accent), ("Expected", p.accent2)]))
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
        kind = "Today" if day == today else ("Past" if day < today else "Ahead")
        self.day_label.setText(f"{kind} · Day {(day - sown).days} · {day.day} {day:%b}")
        self.day_kind.setText(f"{kind} · day {(day - sown).days} after sowing")
        self.phase.set_current("now" if day == today else ("past" if day < today else "future"))
        outlook = self.crop.outlook
        state = outlook.state_on(day) if outlook is not None else None
        if state is not None:
            self.facts["height"].setText(f"{state['height']:.1f} in")
            self.facts["height"].setToolTip(f"{state['height'] * growth.CM_PER_INCH:.0f} cm")
            self.facts["leaves"].setText(f"{state['leaves']:.1f}")
            self.facts["branches"].setText(f"{state['branches']:.1f}")
        else:
            for key in ("height", "leaves", "branches"):
                self.facts[key].setText("–")
        days = outlook.conditions if outlook is not None else self.crop.conditions
        if days is not None and not days.empty and day in days.index:
            row = days.loc[day]
            self.facts["stage"].setText(science.crop_stage(float(row["cum_gdd"])))
            self.facts["gdd"].setText(f"{row['cum_gdd']:,.0f}")
            self.facts["gdd"].setToolTip("°C·day since sowing")
            self.facts["temp"].setText(f"{row['t_mean']:.1f} °C")
            self.facts["temp"].setToolTip(f"Daily mean; {row['t_min']:.0f}–{row['t_max']:.0f} °C")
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
        stage = self.facts["stage"].text()
        self.day_title.setText(f"Day {(day - sown).days} · {stage}" if stage not in ("", "–")
                               else f"Day {(day - sown).days}")
        self.day_text.setText(STAGE_TEXT.get(stage, ""))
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

