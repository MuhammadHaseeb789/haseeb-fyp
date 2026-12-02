"""What-if Lab: change the greenhouse from today and see what the crop does.

The plants start from where they are today. The days ahead get the expected
weather (the latest week of readings, live ones included, carried forward),
changed by the sliders: warmer or cooler air, more or less humidity, more or
less light, extra grow-light hours, wetter or drier soil. The growth model
then runs both futures day by day — unchanged and changed — and the page
compares plants, climate numbers, harvest date and seed yield.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QPushButton, QSlider, QVBoxLayout, QWidget

from ..analysis import science, yield_model
from ..ml import growth
from . import charts, theme
from .charts import Tile
from .crop import CropState
from .widgets import PageHeader, card, card_title, label, page_layout

CONTROLS = (  # key, label, unit, minimum, maximum, step, scale (slider units per value)
    ("temperature", "Air temperature", "°C", -8, 8, 1, 1),
    ("humidity", "Relative humidity", "% RH", -30, 30, 5, 1),
    ("light", "Daylight", "%", -50, 100, 10, 100),
    ("lamp_hours", "Extra grow-light", "h/day", 0, 10, 1, 1),
    ("watering", "Soil moisture", "counts", -300, 300, 25, 1),
    ("days", "Look ahead", "days", 7, 30, 1, 1),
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


class WhatIfPage(QWidget):
    show_in_twin = Signal(dict)          # the result, for the 3D greenhouse

    def __init__(self, crop: CropState):
        super().__init__()
        self.setObjectName("page")
        self.crop = crop
        outer = page_layout(self)
        header = PageHeader(
            "What-if from today",
            "Change the greenhouse from today and compare: the plants start where they are now and the "
            "growth model runs the days ahead with and without the change.")
        reset = QPushButton("Reset")
        reset.clicked.connect(self.reset)
        header.actions.addWidget(reset)
        self.to_twin = QPushButton("  Show in the 3D twin")
        self.to_twin.setObjectName("primary")
        self.to_twin.clicked.connect(lambda: self.result and self.show_in_twin.emit(self.result))
        header.actions.addWidget(self.to_twin)
        self.result: dict | None = None
        outer.addWidget(header)

        body = QHBoxLayout()
        body.setSpacing(16)
        outer.addLayout(body, 1)

        controls_host = QWidget()
        controls_host.setFixedWidth(360)
        controls = QVBoxLayout(controls_host)
        controls.setContentsMargins(0, 0, 0, 0)
        controls.setSpacing(16)
        panel, panel_layout = card((20, 16, 20, 16), 10)
        panel_layout.addLayout(card_title("From today on", ("flask", "violet")))
        self.sliders: dict[str, QSlider] = {}
        self.values: dict[str, object] = {}
        for key, name, unit, low, high, step, _scale in CONTROLS:
            row = QHBoxLayout()
            row.addWidget(label(name, "metricLabel"))
            row.addStretch(1)
            value = label("", "readoutValue")
            row.addWidget(value)
            panel_layout.addLayout(row)
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(low, high)
            slider.setSingleStep(step)
            slider.setPageStep(step)
            slider.setValue(14 if key == "days" else 0)
            slider.valueChanged.connect(self._changed)
            panel_layout.addWidget(slider)
            self.sliders[key], self.values[key] = slider, value
        panel_layout.addWidget(label("Soil moisture is in the probes' raw counts: higher is drier.", "faint",
                                     wrap=True))
        controls.addWidget(panel)
        presets, presets_layout = card((20, 14, 20, 14), 8)
        presets_layout.addLayout(card_title("Try", ("play", "teal")))
        grid = QGridLayout()
        grid.setSpacing(8)
        for number, (name, change) in enumerate(PRESETS):
            button = QPushButton(name)
            button.clicked.connect(lambda _=False, c=change: self.apply_preset(c))
            grid.addWidget(button, number // 2, number % 2)
        presets_layout.addLayout(grid)
        controls.addWidget(presets)
        controls.addStretch(1)
        body.addWidget(controls_host)

        right = QVBoxLayout()
        right.setSpacing(16)
        tiles = QHBoxLayout()
        tiles.setSpacing(14)
        self.t_height = Tile("Plant height", "in", "sprout", "teal")
        self.t_leaves = Tile("Leaves per plant", "", "leaf", "green")
        self.t_branches = Tile("Branches per plant", "", "activity", "violet")
        self.t_yield = Tile("Seed yield (bed)", "g", "sun", "amber")
        self.t_harvest = Tile("Harvest", "", "cal", "blue")
        for tile in (self.t_height, self.t_leaves, self.t_branches, self.t_yield, self.t_harvest):
            tiles.addWidget(tile, 1)
        tiles_card, tiles_layout = card((14, 14, 14, 14), 8)
        tiles_layout.addLayout(tiles)
        right.addWidget(tiles_card)
        chart_card, chart_layout = card((18, 14, 18, 12), 6)
        chart_layout.addLayout(card_title("Plants: unchanged vs. with the change", ("trend", "teal")))
        self.legend = label("", "", rich=True)
        chart_layout.addWidget(self.legend)
        self.plot = charts.day_plot(220)
        chart_layout.addWidget(self.plot, 1)
        right.addWidget(chart_card, 3)
        story, story_layout = card((20, 14, 20, 14), 6)
        story_layout.addLayout(card_title("What the change does", ("info", "blue")))
        self.story = label("", "muted", wrap=True, rich=True)
        story_layout.addWidget(self.story)
        right.addWidget(story, 1)
        body.addLayout(right, 1)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(120)
        self._timer.timeout.connect(self.run)
        crop.updated.connect(self.run)
        theme.notifier().changed.connect(self.run)
        self._changed()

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
            sign = "+" if v > 0 and key not in ("days", "lamp_hours") else ""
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
            parts.append(f"+{v['lamp_hours']} h grow light")
        if v["watering"]:
            parts.append("drier soil" if v["watering"] > 0 else "wetter soil")
        return f"What-if: {', '.join(parts) or 'no change'} · {days} days"

    def change(self) -> growth.WhatIf:
        v = {key: self.sliders[key].value() for key in self.sliders}
        return growth.WhatIf(temperature=v["temperature"], humidity=v["humidity"], light=v["light"] / 100,
                             lamp_hours=v["lamp_hours"], watering=v["watering"])

    # ---- running ------------------------------------------------------------------------

    def run(self) -> None:
        outlook = self.crop.outlook
        self.plot.clear()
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
        keys = []
        for key, colour, scale in (("height", "teal", 1.0), ("leaves", "green", 3.0), ("branches", "violet", 3.0)):
            first = pd.Series([start[key]], index=[base.index[0] - pd.Timedelta(days=1)])
            charts.line(self.plot, pd.concat([first, base[key]]).index, pd.concat([first, base[key]]) * scale,
                        colour, width=1.6, dashed=True)
            charts.line(self.plot, pd.concat([first, new[key]]).index, pd.concat([first, new[key]]) * scale,
                        colour, width=2.6)
            keys.append(({"height": "Height (in)", "leaves": "Leaves ×3", "branches": "Branches ×3"}[key],
                         theme.colour(colour)))
        self.legend.setText(theme.legend_html(keys) + "&nbsp;&nbsp;&nbsp;"
                            + theme.quiet("solid: with the change · dashed: unchanged"))
        end_base, end_new = base.iloc[-1], new.iloc[-1]

        def delta(key: str, digits: int = 1) -> str:
            d = end_new[key] - end_base[key]
            return "same as unchanged" if abs(d) < 10 ** -digits else f"{d:+.{digits}f} vs. unchanged"

        self.t_height.set(f"{end_new['height']:.1f}", delta("height"))
        self.t_leaves.set(f"{end_new['leaves']:.1f}", delta("leaves"))
        self.t_branches.set(f"{end_new['branches']:.1f}", delta("branches"))

        # weather and harvest
        weather_base = outlook.future_weather.head(days)
        weather_new = growth.apply_what_if(weather_base, change)
        harvest_base = _harvest(outlook, weather_base)
        harvest_new = _harvest(outlook, weather_new)
        if harvest_new is not None:
            shift = (harvest_new - harvest_base).days if harvest_base is not None else 0
            self.t_harvest.set(f"{harvest_new:%d %b}",
                               "same day" if shift == 0 else f"{abs(shift)} days {'later' if shift > 0 else 'earlier'}")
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
            self.t_yield.set(f"{grams_new:,.0f}", "same as unchanged" if abs(d) < 0.5 else f"{d:+.0f} g vs. unchanged")
        else:
            self.t_yield.set("–", "after the photos are read")

        story = _story(change, weather_base, weather_new, base, new, grams_base, grams_new,
                       harvest_base, harvest_new, days)
        self.story.setText(story)
        health = float(np.clip(1 - 0.5 * (weather_stress(weather_new) - weather_stress(weather_base)), 0.2, 1.0))
        self.result = {"title": self.title(days), "end": str(new.index[-1].date()),
                       "state": {k: float(end_new[k]) for k in ("height", "leaves", "branches", "cum_gdd")},
                       "grams_base": grams_base, "grams_new": grams_new, "health": health,
                       "harvest": f"{harvest_new:%d %b}" if harvest_new is not None else "–", "story": story}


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
        return ("No change: both lines are the same. Move a slider or press one of the examples. The days "
                f"ahead expect about {wb['t_mean'].mean():.0f} °C, VPD {wb['vpd_day'].mean():.2f} kPa and "
                f"{wb['dli'].mean():.1f} mol/m²/day of light.")
    parts = []
    parts.append(f"Over the next {days} days the air averages <b>{wn['t_mean'].mean():.1f} °C</b> "
                 f"(unchanged {wb['t_mean'].mean():.1f}), VPD <b>{wn['vpd_day'].mean():.2f} kPa</b> "
                 f"({science.vpd_state(wn['vpd_day'].mean())[0].lower()}; unchanged {wb['vpd_day'].mean():.2f}) "
                 f"and light <b>{wn['dli'].mean():.1f} mol/m²/day</b> (unchanged {wb['dli'].mean():.1f}).")
    parts.append(f"The crop gains <b>{wn['gdd'].sum():,.0f} °C·day</b> of heat instead of {wb['gdd'].sum():,.0f}.")
    dh = new["height"].iloc[-1] - base["height"].iloc[-1]
    parts.append(f"The growth model ends {abs(dh):.1f} in {'taller' if dh >= 0 else 'shorter'}"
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
            if change.light < 0:
                why.append("less light fills less seed")
            parts.append(f"Seed yield: <b>{gn:,.0f} g</b> ({d:+.0f} g){': ' + ', '.join(why) if why else ''}.")
    return " ".join(parts)
