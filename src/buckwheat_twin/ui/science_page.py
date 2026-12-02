"""Plant Science: VPD, DLI and growing degree days.

Top: the numbers now (VPD from the newest air temperature and humidity, light
received today and yesterday, the crop's thermal age since sowing and its
stage). Below: the same numbers day by day for the whole season, with the
comfort bands, and what each one means for buckwheat.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QWidget

from ..analysis import science
from . import charts, theme
from .charts import Tile, fmt
from .crop import CropState
from .widgets import PageHeader, card, card_title, label, page_layout, set_status, status_chip


class SciencePage(QWidget):
    def __init__(self, crop: CropState):
        super().__init__()
        self.setObjectName("page")
        self.crop = crop
        outer = page_layout(self)
        outer.addWidget(PageHeader(
            "Plant Science",
            "Vapour pressure deficit, daily light integral and growing degree days: how the greenhouse "
            "climate feels to the crop."))

        tiles = QHBoxLayout()
        tiles.setSpacing(16)
        self.vpd = Tile("Vapour pressure deficit (VPD)", "kPa", "drop", "blue", big=True)
        self.dli = Tile("Daily light integral (DLI)", "mol/m²/day", "sun", "amber", big=True)
        self.gdd = Tile("Thermal age (GDD since sowing)", "°C·day", "thermo", "teal", big=True)
        self.stage = Tile("Crop stage", "", "sprout", "green", big=True)
        for tile in (self.vpd, self.dli, self.gdd, self.stage):
            tiles.addWidget(tile, 1)
        holder, holder_layout = card((16, 16, 16, 16), 10)
        holder_layout.addLayout(tiles)
        self.vpd_state = status_chip("", "neutral")
        self.dli_state = status_chip("", "neutral")
        state_row = QHBoxLayout()
        state_row.addWidget(label("Right now:", "muted"))
        state_row.addWidget(self.vpd_state)
        state_row.addWidget(self.dli_state)
        state_row.addStretch(1)
        self.source = label("", "faint")
        state_row.addWidget(self.source)
        holder_layout.addLayout(state_row)
        outer.addWidget(holder)

        grid = QGridLayout()
        grid.setSpacing(16)
        self.vpd_plot = self._chart(grid, 0, 0, "VPD by day", ("drop", "blue"),
                                    "Daytime average. Band: comfortable 0.4–1.2 kPa.")
        self.dli_plot = self._chart(grid, 0, 1, "Light by day (DLI)", ("sun", "amber"),
                                    f"Bars: light received each day. Line: {science.DLI_GOOD:.0f} mol/m²/day.")
        self.gdd_plot = self._chart(grid, 1, 0, "Thermal age since sowing", ("thermo", "teal"),
                                    f"Degree-days above {science.T_BASE:.0f} °C, summed from sowing.")
        explain, explain_layout = card((20, 16, 20, 16), 8)
        explain_layout.addLayout(card_title("What the numbers mean", ("info", "violet")))
        for title, text in (
                ("VPD", "How strongly the air pulls water from the leaves: SVP × (1 − RH/100), with "
                        "SVP = 0.6108·e^(17.27T/(T+237.3)) kPa. Low: damp air, disease risk. High: "
                        "leaves close their pores and growth slows."),
                ("DLI", "All the photosynthetic light of one day: mean PAR × 86 400 s / 1 000 000. "
                        "Buckwheat fills its seeds best above about 12 mol/m²/day."),
                ("GDD", f"Heat above buckwheat's base temperature ({science.T_BASE:.0f} °C, counted up "
                        f"to {science.T_UPPER:.0f} °C), summed from sowing. Flowering starts near "
                        f"{science.GDD_FLOWERING:,.0f} °C·day and seed is ripe near "
                        f"{science.GDD_MATURITY:,.0f} °C·day.")):
            explain_layout.addWidget(label(f"<b>{title}</b> &nbsp; {text}", "muted", wrap=True, rich=True))
        explain_layout.addStretch(1)
        grid.addWidget(explain, 1, 1)
        outer.addLayout(grid, 1)

        crop.updated.connect(self.refresh)
        crop.decisions_changed.connect(self._now)
        theme.notifier().changed.connect(self.refresh)
        self.refresh()

    def _chart(self, grid, row, column, title, badge, note):
        frame, layout = card((18, 14, 18, 12), 6)
        layout.addLayout(card_title(title, badge))
        layout.addWidget(label(note, "caption", wrap=True))
        plot = charts.day_plot(170)
        layout.addWidget(plot, 1)
        grid.addWidget(frame, row, column)
        return plot

    def _now(self) -> None:
        values, when, live = self.crop.latest_values()
        t, rh = values.get("air_temp"), values.get("humidity")
        v = float(science.vpd(t, rh)) if t is not None and rh is not None else None
        self.vpd.set(fmt(v, 2), f"{fmt(t)} °C and {fmt(rh, 0)} % RH")
        word, level = science.vpd_state(v)
        set_status(self.vpd_state, f"VPD: {word}", level)
        self.source.setText((f"Live reading, {when:%d %b %H:%M}" if live else
                             f"Latest recorded reading, {when:%d %b %H:%M}") if when is not None else "")

    def refresh(self) -> None:
        self._now()
        days = self.crop.conditions
        today = pd.Timestamp.now().normalize()
        if days.empty:
            return
        past = days[days.index <= today]
        recorded = past[past["readings"] > 0] if "readings" in past else past
        last = recorded if not recorded.empty else past
        dli_today = float(last["dli"].iloc[-1]) if not last.empty else np.nan
        dli_week = float(last["dli"].tail(7).mean()) if not last.empty else np.nan
        self.dli.set(fmt(dli_today), f"Last day recorded ({last.index[-1]:%d %b}); 7-day average "
                                     f"{fmt(dli_week)}")
        word, level = science.dli_state(dli_week)
        set_status(self.dli_state, f"Light: {word}", level)
        cum = float(past["cum_gdd"].iloc[-1])
        rate = float(past["gdd"].tail(7).mean())
        self.gdd.set(fmt(cum, 0), f"+{rate:.1f} °C·day per day over the last week")
        stage = science.crop_stage(cum)
        to_ripe = max(0.0, science.GDD_MATURITY - cum)
        days_left = int(np.ceil(to_ripe / max(rate, 1))) if to_ripe > 0 else 0
        self.stage.set(stage, f"Day {(today - days.index[0]).days} after sowing · seed ripe in about "
                              f"{days_left} days" if days_left else "Seed ripe: ready to harvest")

        p = theme.current()
        for plot in (self.vpd_plot, self.dli_plot, self.gdd_plot):
            plot.clear()
        band = pg.LinearRegionItem(values=(science.VPD_LOW, science.VPD_HIGH), orientation="horizontal",
                                   movable=False, brush=theme.qcolor(theme.tint(p.green, .10)),
                                   pen=pg.mkPen(None))
        self.vpd_plot.addItem(band)
        charts.line(self.vpd_plot, past.index, past["vpd_day"], "blue", symbol="o")
        charts.bars(self.dli_plot, past.index, past["dli"], "amber")
        self.dli_plot.setYRange(0, max(science.DLI_GOOD * 1.1, float(past["dli"].max()) * 1.1))
        self.dli_plot.addItem(pg.InfiniteLine(pos=science.DLI_GOOD, angle=0, movable=False,
                                              pen=pg.mkPen(theme.qcolor(p.mu2), width=1, style=Qt.PenStyle.DashLine)))
        charts.line(self.gdd_plot, past.index, past["cum_gdd"], "teal", fill=True)
        for level_value, name in ((science.GDD_FLOWERING, "Flowering"), (science.GDD_MATURITY, "Seed ripe")):
            self.gdd_plot.addItem(pg.InfiniteLine(
                pos=level_value, angle=0, movable=False, label=name,
                labelOpts={"position": 0.06, "color": theme.qcolor(p.mu), "fill": None},
                pen=pg.mkPen(theme.qcolor(p.mu2), width=1, style=Qt.PenStyle.DashLine)))
        for plot in (self.vpd_plot, self.dli_plot, self.gdd_plot):
            charts.today_marker(plot, past.index[-1], "")
