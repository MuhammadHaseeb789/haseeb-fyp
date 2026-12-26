"""Predictive Scenario Analysis: project the crop forward from today under a
modified climate and compare it with the baseline projection.

The plants start from where they are today. The days ahead get the expected
weather (the latest week of readings, live ones included, carried forward),
changed by the sliders: warmer or cooler air, more or less humidity, more or
less light, extra grow-light hours, wetter or drier soil. The growth model
then runs both projections day by day (the baseline and the scenario) and
the page compares plants, climate numbers, harvest date and seed yield.

Every slider goes both ways from today's greenhouse (the middle mark): cooler
or warmer, drier or more humid air, less or more daylight, fewer or more
grow-light hours, wetter or drier soil. The − and + buttons move it one step.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QPushButton, QSlider, QStyle,
                               QStyleOptionSlider, QVBoxLayout, QWidget)

from ..analysis import science, yield_model
from ..ml import growth
from . import charts, theme
from .crop import CropState
from .widgets import FlowGrid, PageHeader, card, card_title, label, page_layout

CONTROLS = (  # key, label, unit, minimum, maximum, step, scale (slider units per value)
    ("temperature", "Air temperature", "°C", -8, 8, 1, 1),
    ("humidity", "Relative humidity", "% RH", -30, 30, 5, 1),
    ("light", "Daylight", "%", -50, 100, 10, 100),
    ("lamp_hours", "Grow light", "h/day", -8, 10, 1, 1),
    ("watering", "Soil moisture", "counts", -300, 300, 25, 1),
    ("days", "Projection horizon", "days", 7, 30, 1, 1),
)
PRESETS = (("Cooler days", {"temperature": -4}), ("Heat wave", {"temperature": 5, "humidity": -15}),
           ("Grow light +6 h", {"lamp_hours": 6}), ("Dry soil", {"watering": 250}),
           ("Shade cloth", {"light": -40, "temperature": -2}))


def weather_stress(w: pd.DataFrame) -> float:
    """How hard the days are on the plants, 0 = easy: midday heat above 32 °C, air
    drier than VPD 1.6 kPa, light below 8 mol/m²/day."""
    if w.empty:
        return 0.0
    heat = 0.03 * float(np.clip(w["t_max"] - 32, 0, None).mean())
    dry = 0.25 * float(np.clip(w["vpd_day"] - 1.6, 0, None).mean())
    dark = 0.04 * float(np.clip(8 - w["dli"], 0, None).mean())
    return heat + dry + dark


class CenterSlider(QSlider):
    """A slider that reads from a middle mark: the fill runs from today's value (0)
    to the handle, to the left for less and to the right for more."""

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        p = theme.current()
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        handle = self.style().subControlRect(QStyle.ComplexControl.CC_Slider, option,
                                             QStyle.SubControl.SC_SliderHandle, self)
        span = self.width() - handle.width()
        def x_of(value: int) -> float:
            return handle.width() / 2 + QStyle.sliderPositionFromValue(self.minimum(), self.maximum(), value, span)
        mid = self.height() / 2
        groove = QRectF(handle.width() / 2, mid - 4, span, 8)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.qcolor(p.line2))
        painter.drawRoundedRect(groove, 4, 4)
        zero = x_of(min(max(0, self.minimum()), self.maximum()))
        here = x_of(self.value())
        painter.setBrush(theme.qcolor(p.accent if self.isEnabled() else p.mu2))
        painter.drawRoundedRect(QRectF(min(zero, here), mid - 4, abs(here - zero), 8), 4, 4)
        if self.minimum() < 0 < self.maximum():
            painter.setBrush(theme.qcolor(p.tx2))
            painter.drawRoundedRect(QRectF(zero - 1, mid - 8, 2, 16), 1, 1)
        painter.setBrush(theme.qcolor("#ffffff" if not theme.is_dark() else "#e8f0f1"))
        painter.setPen(QPen(theme.qcolor(p.accent), 2))
        painter.drawEllipse(QPointF(here, mid), 9, 9)


class WhatIfPage(QWidget):
    show_in_twin = Signal(dict)          # the result, for the 3D greenhouse

    def __init__(self, crop: CropState):
        super().__init__()
        self.setObjectName("page")
        self.crop = crop
        outer = page_layout(self)
        header = PageHeader(
            "Predictive Scenario Analysis",
            "Projects the crop forward from today with the machine-learning growth model under adjusted "
            "climate inputs, and compares the scenario with the baseline projection (no adjustment).")
        self.result: dict | None = None
        outer.addWidget(header)

        body = QHBoxLayout()
        body.setSpacing(16)
        outer.addLayout(body, 1)

        # ---- left: the changes ----
        panel, panel_layout = card((20, 16, 20, 18), 6)
        panel.setFixedWidth(330)
        panel_layout.addLayout(card_title("Scenario inputs", ("flask", "teal")))
        panel_layout.addWidget(label("Adjustments from today. Middle mark: current conditions; left: lower, right: higher.", "faint",
                                     wrap=True))
        self.sliders: dict[str, QSlider] = {}
        self.values: dict[str, object] = {}
        for key, name, unit, low, high, step, _scale in CONTROLS:
            panel_layout.addSpacing(6)
            row = QHBoxLayout()
            row.addWidget(label(name, "strong"))
            row.addStretch(1)
            value = label("", "readoutValue")
            row.addWidget(value)
            panel_layout.addLayout(row)
            slider = CenterSlider(Qt.Orientation.Horizontal)
            slider.setMinimumHeight(26)
            slider.setRange(low, high)
            slider.setSingleStep(step)
            slider.setPageStep(step)
            slider.setValue(14 if key == "days" else 0)
            slider.valueChanged.connect(self._changed)
            line = QHBoxLayout()
            line.setSpacing(8)
            for text, sign in (("−", -1), ("+", 1)):
                button = QPushButton(text)
                button.setObjectName("stepButton")
                button.setFixedSize(28, 28)
                button.setToolTip(("Less" if sign < 0 else "More") + f" {name.lower()}")
                button.setAutoRepeat(True)
                button.clicked.connect(lambda _=False, s_=slider, d=sign * step: s_.setValue(s_.value() + d))
                if sign < 0:
                    line.addWidget(button)
                    line.addWidget(slider, 1)
                else:
                    line.addWidget(button)
            panel_layout.addLayout(line)
            self.sliders[key], self.values[key] = slider, value
        panel_layout.addWidget(label("Soil moisture is in the probes' raw counts: higher is drier. Grow light: "
                                     "hours added to (or taken from) today's routine.", "faint", wrap=True))
        panel_layout.addSpacing(6)
        panel_layout.addWidget(label("PRESET SCENARIOS", "metricLabel"))
        presets = FlowGrid(min_width=130, max_columns=2, spacing=8, allowed=(2,))
        for name, change in PRESETS:
            button = QPushButton(name)
            button.setObjectName("toggleChip")
            button.clicked.connect(lambda _=False, c=change: self.apply_preset(c))
            presets.add(button)
        panel_layout.addWidget(presets)
        panel_layout.addStretch(1)
        buttons = QHBoxLayout()
        reset = QPushButton("Reset")
        reset.clicked.connect(self.reset)
        buttons.addWidget(reset)
        self.to_twin = QPushButton("  Show in the 3D twin")
        self.to_twin.setObjectName("primary")
        self.to_twin.clicked.connect(lambda: self.result and self.show_in_twin.emit(self.result))
        buttons.addWidget(self.to_twin, 1)
        panel_layout.addLayout(buttons)
        body.addWidget(panel)

        # ---- middle: the two futures ----
        middle = QVBoxLayout()
        middle.setSpacing(16)
        chart_card, chart_layout = card((18, 14, 18, 12), 6)
        self.legend = label("", "", rich=True)
        chart_layout.addLayout(card_title("Plant height (in)", ("trend", "teal"), right=[self.legend]))
        self.plot = charts.day_plot(230)
        chart_layout.addWidget(self.plot, 1)
        middle.addWidget(chart_card, 1)
        light_card, light_layout = card((18, 14, 18, 12), 6)
        self.light_legend = label("", "", rich=True)
        light_layout.addLayout(card_title("Daily light (mol/m²)", ("sun", "teal"), right=[self.light_legend]))
        self.light_plot = charts.day_plot(200)
        light_layout.addWidget(self.light_plot, 1)
        middle.addWidget(light_card, 1)
        body.addLayout(middle, 1)

        # ---- right: the result ----
        right_host = QWidget()
        right_host.setFixedWidth(330)
        right = QVBoxLayout(right_host)
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(16)
        result, result_layout = card((20, 16, 20, 18), 10)
        heading = card_title("Projection result", ("sprout", "teal"))
        result_layout.addLayout(heading)
        self.result_heading = heading.title
        pair = QHBoxLayout()
        pair.setSpacing(10)
        self.g_base, self.g_new = self._grams_box("BASELINE", False), self._grams_box("SCENARIO", True)
        pair.addWidget(self.g_base[0], 1)
        pair.addWidget(self.g_new[0], 1)
        result_layout.addLayout(pair)
        table = QGridLayout()
        table.setHorizontalSpacing(10)
        table.setVerticalSpacing(8)
        self.t_height, self.t_leaves, self.t_branches = _Row(table, 0, "Height"), _Row(table, 1, "Leaves"), \
            _Row(table, 2, "Branches")
        self.t_harvest = _Row(table, 3, "Harvest")
        self.t_yield = _Row(table, 4, "Seed yield")
        table.setColumnStretch(0, 1)
        result_layout.addLayout(table)
        right.addWidget(result)
        story, story_layout = card((20, 14, 20, 16), 6)
        story_layout.addLayout(card_title("Scenario impact", ("info", "teal")))
        self.story = label("", "muted", wrap=True, rich=True)
        story_layout.addWidget(self.story)
        story_layout.addStretch(1)
        right.addWidget(story, 1)
        body.addWidget(right_host)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(120)
        self._timer.timeout.connect(self.run)
        crop.updated.connect(self.run)
        theme.notifier().changed.connect(self.run)
        self._changed()

    def _grams_box(self, title: str, accent: bool):
        box = QFrame()
        box.setObjectName("inset")
        column = QVBoxLayout(box)
        column.setContentsMargins(12, 10, 12, 10)
        column.setSpacing(1)
        column.addWidget(label(title, "metricLabel"))
        value = label("–", "bigValue")
        if accent:
            value.setStyleSheet(f"color: {theme.current().accent};")
        column.addWidget(value)
        note = label("", "caption")
        column.addWidget(note)
        return box, value, note

    # ---- controls -----------------------------------------------------------------------

    def reset(self) -> None:
        for key, slider in self.sliders.items():
            slider.setValue(14 if key == "days" else 0)

    def apply_preset(self, change: dict) -> None:
        for key, slider in self.sliders.items():
            if key != "days":
                slider.setValue(int(change.get(key, 0)))

    def _changed(self) -> None:
        for key, name, unit, *_ in CONTROLS:
            v = self.sliders[key].value()
            sign = "+" if v > 0 and key != "days" else ""
            self.values[key].setText(f"{sign}{v} {unit}")
        self._timer.start()

    def title(self, days: int) -> str:
        v = {key: self.sliders[key].value() for key in self.sliders}
        parts = []
        if v["temperature"]:
            parts.append(f"{v['temperature']:+d} °C")
        if v["humidity"]:
            parts.append(f"{v['humidity']:+d} % RH")
        if v["light"]:
            parts.append(f"{v['light']:+d} % daylight")
        if v["lamp_hours"]:
            parts.append(f"{v['lamp_hours']:+d} h grow light")
        if v["watering"]:
            parts.append("drier soil" if v["watering"] > 0 else "wetter soil")
        return f"Projection: {', '.join(parts) or 'no adjustment'} · {days} days"

    def change(self) -> growth.WhatIf:
        v = {key: self.sliders[key].value() for key in self.sliders}
        return growth.WhatIf(temperature=v["temperature"], humidity=v["humidity"], light=v["light"] / 100,
                             lamp_hours=v["lamp_hours"], watering=v["watering"])

    # ---- running ------------------------------------------------------------------------

    def run(self) -> None:
        outlook = self.crop.outlook
        self.plot.clear()
        self.light_plot.clear()
        if outlook is None:
            self.story.setText(self.crop.error or "The growth model is being trained…")
            return
        days = self.sliders["days"].value()
        change = self.change()
        base = outlook.what_if(growth.WhatIf(), days)
        new = outlook.what_if(change, days)
        if base.empty:
            return
        start = outlook.state_on(min(outlook.today, outlook.last_measured))
        p = theme.current()
        first = pd.Series([start["height"]], index=[base.index[0] - pd.Timedelta(days=1)])
        b, n = pd.concat([first, base["height"]]), pd.concat([first, new["height"]])
        low = float(min(b.min(), n.min())) * 0.97
        charts.line(self.plot, n.index, n, "teal", width=2.6, fill=True, fill_level=low)
        charts.line(self.plot, b.index, b, "slate", width=1.8, dashed=True)
        self.plot.setYRange(low, float(max(b.max(), n.max())) * 1.02 + 0.1, padding=0)
        keys = [("Baseline", p.slate), ("Scenario", p.accent)]
        self.legend.setText(theme.legend_html(keys))
        self.light_legend.setText(theme.legend_html(keys))
        self.result_heading.setText(f"Projected after {days} days")
        end_base, end_new = base.iloc[-1], new.iloc[-1]

        def delta(key: str, digits: int = 1) -> str:
            d = end_new[key] - end_base[key]
            return "same" if abs(d) < 10 ** -digits else f"{d:+.{digits}f}"

        self.t_height.set(f"{end_new['height']:.1f} in", delta("height"))
        self.t_leaves.set(f"{end_new['leaves']:.1f}", delta("leaves"))
        self.t_branches.set(f"{end_new['branches']:.1f}", delta("branches"))

        # weather and harvest
        weather_base = outlook.future_weather.head(days)
        weather_new = growth.apply_what_if(weather_base, change)
        light_low = float(min(weather_base["dli"].min(), weather_new["dli"].min())) * 0.9
        charts.line(self.light_plot, weather_new.index, weather_new["dli"], "teal", width=2.6, fill=True,
                    fill_level=light_low)
        charts.line(self.light_plot, weather_base.index, weather_base["dli"], "slate", width=1.8, dashed=True)
        harvest_base = _harvest(outlook, weather_base)
        harvest_new = _harvest(outlook, weather_new)
        if harvest_new is not None:
            shift = (harvest_new - harvest_base).days if harvest_base is not None else 0
            self.t_harvest.set(f"{harvest_new.day} {harvest_new:%b}",
                               "same day" if shift == 0 else f"{abs(shift)} d {'later' if shift > 0 else 'earlier'}")
        else:
            self.t_harvest.set("–")

        estimate = self.crop.estimate
        grams_base = grams_new = None
        if estimate is not None:
            flower_days = self.crop.flower_days
            cond = outlook.conditions
            heat = change.temperature
            b = yield_model.estimate(flower_days, cond, params=self.crop.params)
            n = yield_model.estimate(flower_days, cond, params=self.crop.params, heat=heat)
            light_gain = _light_factor(weather_base, weather_new)
            grams_base, grams_new = b.grams, n.grams * light_gain
            d = grams_new - grams_base
            self.t_yield.set(f"{grams_new:,.0f} g", "same" if abs(d) < 0.5 else f"{d:+.0f} g")
            self.g_base[1].setText(f"{grams_base:,.0f} g")
            self.g_base[2].setText(f"range {b.grams_low:,.0f}–{b.grams_high:,.0f}")
            self.g_new[1].setText(f"{grams_new:,.0f} g")
            self.g_new[2].setText(f"range {n.grams_low * light_gain:,.0f}–{n.grams_high * light_gain:,.0f}")
            self.g_new[1].setStyleSheet(f"color: {p.accent};")
        else:
            self.t_yield.set("–", "after the photos are read")
            for box in (self.g_base, self.g_new):
                box[1].setText("–")
                box[2].setText("after the photos are read")

        story = _story(change, weather_base, weather_new, base, new, grams_base, grams_new,
                       harvest_base, harvest_new, days)
        self.story.setText(story)
        health = float(np.clip(1 - 0.5 * (weather_stress(weather_new) - weather_stress(weather_base)), 0.2, 1.0))
        self.result = {"title": self.title(days), "end": str(new.index[-1].date()),
                       "state": {k: float(end_new[k]) for k in ("height", "leaves", "branches", "cum_gdd")},
                       "grams_base": grams_base, "grams_new": grams_new, "health": health,
                       "harvest": f"{harvest_new:%d %b}" if harvest_new is not None else "–", "story": story}


class _Row:
    """One line of the result table: name, scenario value, and the difference from the baseline."""

    def __init__(self, grid: QGridLayout, row: int, name: str):
        grid.addWidget(label(name, "muted"), row, 0)
        self.value = label("–", "strong")
        self.value.setAlignment(Qt.AlignmentFlag.AlignRight)
        grid.addWidget(self.value, row, 1)
        self.note = label("", "caption")
        self.note.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.note.setMinimumWidth(70)
        grid.addWidget(self.note, row, 2)

    def set(self, value: str, note: str = "") -> None:
        self.value.setText(value)
        self.note.setText(note)


def _harvest(outlook, weather: pd.DataFrame) -> pd.Timestamp | None:
    past = outlook.conditions[outlook.conditions.index <= outlook.last_measured]
    if past.empty:
        return None
    total = float(past["cum_gdd"].iloc[-1])
    if total >= science.GDD_MATURITY:
        return past.index[past["cum_gdd"] >= science.GDD_MATURITY][0]
    day = past.index[-1]
    rates = list(weather["gdd"].astype(float)) or [float(past["gdd"].tail(7).mean())]
    k = 0
    while total < science.GDD_MATURITY and k < 400:
        total += max(rates[min(k, len(rates) - 1)], 0.5)
        day += pd.Timedelta(days=1)
        k += 1
    return day


def _light_factor(base: pd.DataFrame, new: pd.DataFrame) -> float:
    """Seed filling follows light while it is short: the yield scales with the
    square root of the light ratio below 12 mol/m²/day (and no more above it)."""
    b = float(np.clip(base["dli"].mean(), 0.1, None))
    n = float(np.clip(new["dli"].mean(), 0.1, None))
    b_eff, n_eff = min(b, science.DLI_GOOD), min(n, science.DLI_GOOD)
    return float(np.sqrt(n_eff / b_eff))


def _story(change, wb, wn, base, new, gb, gn, hb, hn, days) -> str:
    if change.neutral:
        return ("No adjustment: the scenario equals the baseline projection. Move a slider or choose a preset "
                f"scenario. The baseline expects about {wb['t_mean'].mean():.0f} °C, VPD {wb['vpd_day'].mean():.2f} kPa and "
                f"{wb['dli'].mean():.1f} mol/m²/day of light.")
    parts = []
    parts.append(f"Over the next {days} days the air averages <b>{wn['t_mean'].mean():.1f} °C</b> "
                 f"(baseline {wb['t_mean'].mean():.1f}), VPD <b>{wn['vpd_day'].mean():.2f} kPa</b> "
                 f"({science.vpd_state(wn['vpd_day'].mean())[0].lower()}; baseline {wb['vpd_day'].mean():.2f}) "
                 f"and light <b>{wn['dli'].mean():.1f} mol/m²/day</b> (baseline {wb['dli'].mean():.1f}).")
    parts.append(f"The crop gains <b>{wn['gdd'].sum():,.0f} °C·day</b> of heat, against {wb['gdd'].sum():,.0f} in the baseline.")
    dh = new["height"].iloc[-1] - base["height"].iloc[-1]
    parts.append(f"The projected plants end {abs(dh):.1f} in {'taller' if dh >= 0 else 'shorter'} than the baseline"
                 if abs(dh) >= 0.05 else "Height hardly changes: the plants are near their full size")
    if hb is not None and hn is not None and hb != hn:
        parts[-1] += f"; the seed ripens {abs((hn - hb).days)} days {'later' if hn > hb else 'earlier'}."
    else:
        parts[-1] += "."
    if gb is not None and gn is not None:
        d = gn - gb
        if abs(d) >= 0.5:
            why = []
            if change.temperature > 0 and wn["t_max"].mean() > 30:
                why.append("midday heat above 30 °C lowers seed set")
            if change.temperature < 0:
                why.append("cooler midday air protects pollen")
            if change.light > 0 or change.lamp_hours > 0:
                why.append("more light fills more seed")
            if change.light < 0 or change.lamp_hours < 0:
                why.append("less light fills less seed")
            parts.append(f"Seed yield: <b>{gn:,.0f} g</b> ({d:+.0f} g){': ' + ', '.join(why) if why else ''}.")
    return " ".join(parts)
