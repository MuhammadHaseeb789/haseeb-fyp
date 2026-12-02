"""Plant Science: VPD, DLI and growing degree days.

Three cards, one per number: what it is now, what it means for buckwheat, and
the same number day by day with its target band (7 days, 30 days or the whole
season). Underneath, "What the numbers mean for the crop today" turns the three
into plain advice: water, light and the days left to ripeness.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ..analysis import science
from . import charts, theme
from .charts import fmt
from .crop import CropState
from .widgets import (FlowGrid, PageHeader, Segmented, card, card_title, label, page_layout, set_status,
                      status_chip)

RANGES = (("7", "7 d", 7), ("30", "30 d", 30), ("all", "Season", None))
TEXT = {
    "vpd": "How strongly the air pulls water from the leaves. 0.4–1.2 kPa keeps the plants transpiring "
           "without stress; lower is damp air and disease risk, higher closes the leaves' pores.",
    "dli": f"All the photosynthetic light the bed received in a day. Buckwheat fills its seeds best above "
           f"{science.DLI_GOOD:.0f} mol/m²/day; short winter days bring it down.",
    "gdd": f"Warmth summed above {science.T_BASE:.0f} °C (counted up to {science.T_UPPER:.0f} °C) since "
           f"sowing. Flowering starts near {science.GDD_FLOWERING:,.0f} and the seed is ripe at about "
           f"{science.GDD_MATURITY:,.0f} °C·day.",
}


class ScienceCard(QWidget):
    """One number: kicker, name, status, big value, what it means, and its chart."""

    def __init__(self, key: str, kicker: str, name: str, unit: str, band: tuple[float, float],
                 band_text: str):
        super().__init__()
        self.key, self.band = key, band
        frame, layout = card((20, 18, 20, 14), 8)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(frame)
        top = QHBoxLayout()
        names = QVBoxLayout()
        names.setSpacing(2)
        names.addWidget(label(kicker, "metricLabel"))
        names.addWidget(label(name, "sectionTitle"))
        top.addLayout(names, 1)
        self.state = status_chip("", "neutral")
        top.addWidget(self.state, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(top)
        value_row = QHBoxLayout()
        value_row.setSpacing(8)
        self.value = label("–", "heroValue")
        value_row.addWidget(self.value, 0, Qt.AlignmentFlag.AlignBaseline)
        value_row.addWidget(label(unit, "metricUnit"), 0, Qt.AlignmentFlag.AlignBaseline)
        value_row.addStretch(1)
        layout.addLayout(value_row)
        self.note = label("", "caption", wrap=True)
        layout.addWidget(self.note)
        text = label(TEXT[key], "muted", wrap=True)
        text.setMinimumHeight(60)
        layout.addWidget(text)
        self.plot = charts.day_plot(230)
        layout.addWidget(self.plot, 1)
        legend = QHBoxLayout()
        p = theme.current()
        self.legend = label("", "", rich=True)
        legend.addWidget(self.legend)
        legend.addStretch(1)
        layout.addLayout(legend)
        self.band_text = band_text

    def set(self, value: str, state: str, level: str, note: str = "") -> None:
        self.value.setText(value)
        set_status(self.state, state, level)
        self.note.setText(note)
        self.note.setVisible(bool(note))
        p = theme.current()
        self.legend.setText(theme.legend_html([("Daily value", p.accent), (self.band_text, p.mu2)]))


class SciencePage(QWidget):
    def __init__(self, crop: CropState):
        super().__init__()
        self.setObjectName("page")
        self.crop = crop
        outer = page_layout(self)
        header = PageHeader(
            "Plant Science",
            "Vapour pressure deficit, daily light integral and growing degree days: how the greenhouse "
            "climate feels to the crop.")
        self.range = Segmented([(key, text, None) for key, text, _ in RANGES], "30")
        self.range.chosen.connect(lambda _: self.refresh())
        header.actions.addWidget(self.range)
        outer.addWidget(header)

        self.cards = FlowGrid(min_width=320, max_columns=3, allowed=(3, 1))
        self.vpd = ScienceCard("vpd", "VPD", "Vapour pressure deficit", "kPa",
                               (science.VPD_LOW, science.VPD_HIGH),
                               f"Target band {science.VPD_LOW:g}–{science.VPD_HIGH:g}")
        self.dli = ScienceCard("dli", "DLI", "Daily light integral", "mol/m²/day", (science.DLI_GOOD, 20.0),
                               f"Target band {science.DLI_GOOD:.0f}–20")
        self.gdd = ScienceCard("gdd", "GDD", "Growing degree days", "°C·day",
                               (science.GDD_RIPENING, science.GDD_MATURITY),
                               f"Ripening {science.GDD_RIPENING:,.0f}–{science.GDD_MATURITY:,.0f}")
        for item in (self.vpd, self.dli, self.gdd):
            self.cards.add(item)
        outer.addWidget(self.cards, 1)

        explain, explain_layout = card((20, 16, 20, 18), 12)
        explain_layout.addLayout(card_title("What the numbers mean for the crop today", ("info", "teal")))
        row = QHBoxLayout()
        row.setSpacing(24)
        self.meaning = {}
        for key in ("water", "light", "ripe"):
            text = label("", "muted", wrap=True, rich=True)
            text.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            row.addWidget(text, 1)
            self.meaning[key] = text
        explain_layout.addLayout(row)
        self.source = label("", "faint")
        explain_layout.addWidget(self.source)
        outer.addWidget(explain)
        self.stage = self.gdd            # kept under its old name

        crop.updated.connect(self.refresh)
        crop.decisions_changed.connect(self._now)
        theme.notifier().changed.connect(self.refresh)
        self.refresh()

    def _now(self) -> None:
        values, when, live = self.crop.latest_values()
        t, rh = values.get("air_temp"), values.get("humidity")
        v = float(science.vpd(t, rh)) if t is not None and rh is not None else None
        word, level = science.vpd_state(v)
        self.vpd.set(fmt(v, 2), word.capitalize() if word else "–", level, f"{fmt(t)} °C and {fmt(rh, 0)} % RH now")
        ink = theme.current().tx
        if v is None:
            water = "No air temperature and humidity reading yet."
        elif level == "good":
            water = (f"<b style='color:{ink}'>Water is fine.</b> With VPD at {v:.2f} kPa the leaves lose water "
                     f"at a steady rate; no extra watering is needed for the air.")
        elif v < science.VPD_LOW:
            water = (f"<b style='color:{ink}'>The air is damp.</b> VPD {v:.2f} kPa: ventilate to dry the leaves "
                     f"and lower the risk of mould.")
        else:
            water = (f"<b style='color:{ink}'>The air is dry.</b> VPD {v:.2f} kPa: the leaves close their pores; "
                     f"water the bed and shade at midday.")
        self.meaning["water"].setText(water)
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
        word, level = science.dli_state(dli_week)
        self.dli.set(fmt(dli_week), word.capitalize() if word else "–", level,
                     f"7-day average · last day recorded ({last.index[-1]:%d %b}) {fmt(dli_today)}")
        cum = float(past["cum_gdd"].iloc[-1])
        rate = float(past["gdd"].tail(7).mean())
        stage = science.crop_stage(cum)
        self.gdd.set(fmt(cum, 0), stage, "good", f"+{rate:.1f} °C·day per day over the last week")
        to_ripe = max(0.0, science.GDD_MATURITY - cum)
        days_left = int(np.ceil(to_ripe / max(rate, 1))) if to_ripe > 0 else 0
        ink = theme.current().tx
        add = max(0.0, science.DLI_GOOD - dli_week) if np.isfinite(dli_week) else 0.0
        self.meaning["light"].setText(
            f"<b style='color:{ink}'>Light is the limit.</b> At {dli_week:.1f} mol/m²/day the plants make less "
            f"sugar than seed filling needs; about {add:.1f} mol/m²/day more (the grow light in the evening) "
            f"would reach {science.DLI_GOOD:.0f}." if add > 0.5 else
            f"<b style='color:{ink}'>Light is enough.</b> {dli_week:.1f} mol/m²/day over the last week is at or "
            f"above the {science.DLI_GOOD:.0f} buckwheat needs to fill its seeds.")
        ripe_day = today + pd.Timedelta(days=days_left)
        self.meaning["ripe"].setText(
            f"<b style='color:{ink}'>About {days_left} days to ripeness.</b> The bed gains about {rate:.0f} "
            f"°C·day per day now, so it reaches {science.GDD_MATURITY:,.0f} °C·day around "
            f"{ripe_day.day} {ripe_day:%B}." if days_left else
            f"<b style='color:{ink}'>The seed is ripe.</b> The bed has passed {science.GDD_MATURITY:,.0f} "
            f"°C·day: harvest when about three quarters of the seeds have turned brown.")

        key = self.range.current() or "30"
        span = next(n for k, _, n in RANGES if k == key)
        shown = past if span is None else past[past.index > today - pd.Timedelta(days=span)]
        if shown.empty:
            shown = past
        for item, column in ((self.vpd, "vpd_day"), (self.dli, "dli"), (self.gdd, "cum_gdd")):
            plot = item.plot
            plot.clear()
            values = shown[column].to_numpy(dtype="float64")
            finite = values[np.isfinite(values)]
            low_band, high_band = item.band
            if finite.size:
                low = min(float(finite.min()), low_band) * 0.92
                high = max(float(finite.max()), high_band) * 1.06
            else:
                low, high = low_band * 0.9, high_band * 1.1
            low = max(0.0, low) if column != "cum_gdd" else max(0.0, min(float(finite.min()) if finite.size
                                                                           else low_band, low_band) * 0.9)
            charts.band(plot, low_band, high_band)
            charts.line(plot, shown.index, values, "teal", fill=True, fill_level=low)
            plot.setYRange(low, high, padding=0)
            charts.today_marker(plot, shown.index[-1], "")
