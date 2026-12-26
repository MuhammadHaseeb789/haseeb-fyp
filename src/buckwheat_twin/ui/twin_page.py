"""3D Digital Twin: the whole greenhouse, walk-in, filling the page.

The view is the web_twin3d greenhouse (polycarbonate house, door, the two
exhaust fans, the grow light, every sensor at its place and the plant bed in
the round basin), served by viewer/greenhouse_server.py. Fans, grow light and
sensor cards follow the live readings.

The bed shows one of three things, chosen at the bottom:

  the crop        any day from sowing to a month ahead: the measured plants up
                  to today, the growth model after; flowers as counted in the
                  photos; the seed-yield estimate for that day
  a projection    the end of a Predictive analysis run (Scenario Lab): the plants, flowers
                  and yield with the change, against no change
  a scenario      a day of the rule-based scenario simulation (Scenario Lab):
                  plant height and health as simulated, the yield that follows

Inside the 3D view a Plant growth panel, a Yield prediction panel (the
prediction, its range against the comparison, and why) and a seed jar filled to
the predicted yield show the result. "Full screen" hides the rest of the
window (Esc to leave).

Mouse: drag to look around. Keys (click the view first): W A S D walk,
E door, V value cards, B sensor board, H all keys.
"""

from __future__ import annotations

import json
import re
from collections import deque
from collections.abc import Callable
from datetime import datetime

import numpy as np
import pandas as pd
from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtWidgets import QPushButton, QSlider, QVBoxLayout, QWidget

from ..analysis import science
from ..data.schema import SENSORS
from ..viewer.greenhouse_server import GreenhouseServer, find_web_twin
from . import theme
from .crop import CropState
from .live_feed import CONNECTING, LIVE, OFF, REJECTED
from .session import Session
from .widgets import Segmented, card, label

AHEAD_DAYS = 30
TODAY, WHATIF, SCENARIO = "crop", "whatif", "scenario"


def plain(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text or "").replace("&nbsp;", " ").strip()


class TwinPage(QWidget):
    immersive = Signal(bool)            # full screen on / off

    def __init__(self, session: Session, bridge_factory: Callable | None = None, live_feed=None,
                 crop: CropState | None = None):
        super().__init__()
        self.setObjectName("page")
        self.session, self.live_feed, self.crop = session, live_feed, crop
        self.server: GreenhouseServer | None = None
        self.view = None
        self._history: deque = deque()
        self._day: pd.Timestamp | None = None
        self._follow = True                        # keep the bed on today's date as the clock moves
        self._result: dict | None = None          # a what-if or scenario result on the bed
        self._full = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 14)
        outer.setSpacing(12)

        # the 3D view fills the page; no shadow effect on its card (a graphics
        # effect makes Qt redraw the browser through an off-screen copy: flicker)
        frame, layout = card((0, 0, 0, 0), shadow=False)
        self.view_layout = layout
        outer.addWidget(frame, 1)

        strip, row = card((12, 8, 12, 8), 10, horizontal=True, shadow=False)
        strip.setObjectName("twinStrip")             # a floating glass capsule under the 3D view
        self.source = label("The crop", "cardTitle")
        row.addWidget(self.source)
        self.back = QPushButton("Back to the crop")
        self.back.clicked.connect(self.show_crop)
        self.back.setVisible(False)
        row.addWidget(self.back)
        self.when = Segmented([("past", "Sowing", None), ("today", "Today", None), ("ahead", "+14 days", None)],
                              "today")
        self.when.chosen.connect(self._jump)
        row.addWidget(self.when)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setMinimumWidth(220)
        self.slider.valueChanged.connect(self._slider_moved)
        row.addWidget(self.slider, 1)
        self.day_title = label("", "readoutValue")
        self.day_title.setMinimumWidth(190)
        row.addWidget(self.day_title)
        for text, where in (("At the bed", "bed"), ("Inside", "inside"), ("At the door", "outside")):
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, w=where: self._run(f"window.twinView && window.twinView('{w}')"))
            row.addWidget(button)
        self.full = QPushButton("Full screen")
        self.full.setObjectName("primary")
        self.full.setCheckable(True)
        self.full.toggled.connect(self.set_full)
        row.addWidget(self.full)
        outer.addWidget(strip)
        self.strip = strip

        self._build_view(bridge_factory)
        if crop is not None:
            crop.updated.connect(self._crop_updated)
        if live_feed is not None:
            live_feed.changed.connect(self._live_changed)
        self._clock = QTimer(self)
        self._clock.setInterval(5000)
        self._clock.timeout.connect(self._tick)
        self._clock.start()
        self._push_config()
        self._crop_updated()

    # ---- the web view ----------------------------------------------------------------

    def _build_view(self, bridge_factory) -> None:
        folder = find_web_twin(self.session.settings.project_root)
        if folder is None:
            self.view_layout.addWidget(label(
                "The 3D greenhouse files (web_twin3d) are not in the project folder.", "emptyState", wrap=True))
            return
        try:
            self.server = GreenhouseServer(folder)
        except OSError as error:
            self.view_layout.addWidget(label(f"The 3D greenhouse could not start: {error}", "emptyState",
                                             wrap=True))
            return
        if bridge_factory is not None:             # tests: no browser
            return
        from PySide6.QtWebEngineWidgets import QWebEngineView

        self.view = QWebEngineView()
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.view.page().setBackgroundColor(theme.qcolor(theme.current().scene_edge))
        self.view.loadFinished.connect(lambda ok: self._send())
        self.view_layout.addWidget(self.view, 1)
        self.view.load(QUrl(f"{self.server.url}&theme={theme.current().name}"))
        theme.notifier().changed.connect(self._theme_changed)

    def _theme_changed(self, name: str) -> None:
        """The 3D view's glass panels follow the application's Light | Dark theme."""
        if self.view is not None:
            self.view.page().setBackgroundColor(theme.qcolor(theme.current().scene_edge))
            self._run(f"window.twinTheme && window.twinTheme('{name}')")

    def _run(self, script: str) -> None:
        if self.view is not None:
            self.view.page().runJavaScript(script)

    def set_full(self, on: bool) -> None:
        self._full = on
        self.full.blockSignals(True)
        self.full.setChecked(on)
        self.full.blockSignals(False)
        self.full.setText("Exit full screen" if on else "Full screen")
        self.layout().setContentsMargins(*((0, 0, 0, 0) if on else (16, 16, 16, 14)))
        self.immersive.emit(on)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape and self._full:
            self.set_full(False)
            return
        super().keyPressEvent(event)

    # ---- the crop, day by day -----------------------------------------------------------

    def _range(self) -> tuple[pd.Timestamp, pd.Timestamp, pd.Timestamp]:
        today = pd.Timestamp.now().normalize()
        outlook = self.crop.outlook if self.crop is not None else None
        sown = outlook.sowing if outlook is not None else (self.session.sowing_date or today - pd.Timedelta(days=60))
        readings = self.session.readings
        last = readings["timestamp"].max().normalize() if len(readings) else today
        return sown, today, max(today, last) + pd.Timedelta(days=AHEAD_DAYS)

    def _tick(self) -> None:
        """Every few seconds: send the live readings and move the bed on at midnight."""
        self._keep_today()
        self._push_live()

    def _keep_today(self) -> None:
        if not self._follow or self._result is not None:
            return
        today = pd.Timestamp.now().normalize()
        if self._day != today:
            self._crop_updated()

    def follow_today(self) -> None:
        """Go back to the live crop: today's date, and stay on it as days pass."""
        self._follow = True
        self._result = None
        self._crop_updated()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._keep_today()

    def _crop_updated(self) -> None:
        sown, today, end = self._range()
        self.slider.blockSignals(True)
        self.slider.setRange(0, (end - sown).days)
        if self._day is None or self._follow:
            self._day = today
        self.slider.setValue((self._day - sown).days)
        self.slider.blockSignals(False)
        if self._result is None:
            self._show_day()

    def show_day(self, day: pd.Timestamp) -> None:
        """Show the crop on a given day (from the other pages)."""
        self._result = None
        sown, today, end = self._range()
        self._day = min(max(pd.Timestamp(day).normalize(), sown), end)
        self._follow = self._day == today
        self.slider.blockSignals(True)
        self.slider.setValue((self._day - sown).days)
        self.slider.blockSignals(False)
        self._show_day()

    def show_crop(self) -> None:
        """Back to the crop as it is now."""
        self.follow_today()

    def _jump(self, key: str) -> None:
        sown, today, _ = self._range()
        self.show_day({"past": sown, "today": today, "ahead": today + pd.Timedelta(days=14)}[key])

    def _slider_moved(self, value: int) -> None:
        sown, today, _ = self._range()
        self._result = None
        self._day = sown + pd.Timedelta(days=value)
        self._follow = self._day == today
        self._show_day()

    def _mode(self, kind: str, title: str) -> None:
        self.source.setText(title)
        self.back.setVisible(kind != TODAY)

    def growth_payload(self, day: pd.Timestamp) -> dict:
        crop = self.crop
        sown, today, _ = self._range()
        das = (day - sown).days
        when = "TODAY" if day == today else ("PAST" if day < today else "AHEAD")
        payload = {"das": das, "date_text": f"{day:%d %b %Y}", "when": when, "stage": "–",
                   "height": 0.0, "leaves": 0.0, "branches": 0.0, "form": 0.0, "fraction": 0.0,
                   "health": 1.0, "flowers": 0, "note": "", "season_days": 0}
        outlook = crop.outlook if crop is not None else None
        if outlook is None:
            return payload
        state = outlook.state_on(day)
        if state is None:
            return payload
        conditions = outlook.conditions
        gdd = float(conditions.at[day, "cum_gdd"]) if day in conditions.index else state.get("cum_gdd", np.nan)
        estimate = crop.estimate
        harvest = estimate.harvest_day if estimate is not None and estimate.harvest_day is not None else None
        form = float(np.clip(gdd / science.GDD_MATURITY, 0, 1)) if np.isfinite(gdd) else 0.0
        flowers = self._flowers_on(day)
        payload.update(height=state["height"], leaves=state["leaves"], branches=state["branches"],
                       form=form, fraction=form, gdd=gdd,
                       stage=science.crop_stage(gdd) if np.isfinite(gdd) else "–",
                       season_days=(harvest - sown).days if harvest is not None else 0,
                       flowers=int(round(flowers or 0)))
        parts = [f"Thermal age {gdd:,.0f} °C·day"] if np.isfinite(gdd) else []
        if flowers:
            parts.append(f"{flowers:,.0f} flower clusters")
        payload["note"] = "  ·  ".join(parts)
        payload["yield"] = self._crop_yield(day)
        return payload

    def _flowers_on(self, day: pd.Timestamp) -> float | None:
        estimate = self.crop.estimate if self.crop is not None else None
        if estimate is None or day not in estimate.daily.index:
            return None
        value = float(estimate.daily.at[day, "clusters"])
        return value if np.isfinite(value) else None

    def _crop_yield(self, day: pd.Timestamp) -> dict | None:
        estimate = self.crop.estimate if self.crop is not None else None
        if estimate is None:
            return None
        p = estimate.params
        table = estimate.daily
        upto = table[table.index <= day]
        so_far, flowers = float(upto["grams"].sum()), float(upto["opening"].sum())
        harvest = f"{estimate.harvest_day:%d %b}" if estimate.harvest_day is not None else "harvest"
        start = estimate.flowering_start
        if start is None or day < start:
            why = (f"No flowers yet on this day. Flowering starts near {science.GDD_FLOWERING:,.0f} °C·day"
                   + (f" (about {start:%d %b})" if start is not None else "") +
                   f"; by harvest ({harvest}) the flowers counted in the photos promise about "
                   f"{estimate.grams:,.0f} g of seed.")
        else:
            why = (f"About {flowers:,.0f} flowers have opened by {day:%d %b}: the camera's cluster count ÷ "
                   f"{p.top_visibility:.0%} seen from above × {p.flowers_per_cluster_day:g} flowers a day. "
                   f"With {p.seed_set:.0%} seed set (lower on days above 30 °C) and {p.tkw_g:g} g per 1000 seeds "
                   f"that is {so_far:,.0f} g so far; flowering then fades until harvest about {harvest} "
                   f"({science.GDD_MATURITY:,.0f} °C·day).")
        return {"title": "Seed from the flowers counted in the photos",
                "grams": estimate.grams, "low": estimate.grams_low, "high": estimate.grams_high,
                "sub": f"range {estimate.grams_low:,.0f}–{estimate.grams_high:,.0f} g · "
                       f"{estimate.per_plant_g:.2f} g per plant · harvest ~{harvest}",
                "jar": f"by harvest, {harvest}",
                "bars": [{"label": f"Set by {day:%d %b}", "value": so_far},
                         {"label": "By harvest", "value": estimate.grams, "low": estimate.grams_low,
                          "high": estimate.grams_high, "highlight": True}],
                "explain": why}

    def _show_day(self) -> None:
        if self._day is None:
            return
        day = self._day
        payload = self.growth_payload(day)
        _, today, _ = self._range()
        self._mode(TODAY, "The crop")
        kind = "today" if day == today else ("as it was" if day < today else "as the growth model expects")
        self.day_title.setText(f"Day {payload['das']} · {day:%d %b %Y} · {kind}")
        self.when.set_current("today" if day == today else ("past" if day < today else "ahead"))
        self._send(payload)

    # ---- results from Scenario Lab ----------------------------------------------------

    def show_result(self, kind: str, result: dict) -> None:
        """Put a what-if or scenario result on the bed."""
        payload = self.whatif_payload(result) if kind == WHATIF else self.scenario_payload(result)
        if payload is None:
            return
        self._result = payload
        self._mode(kind, result.get("title", "Result"))
        self.day_title.setText(f"Day {payload['das']} · {payload['date_text']}")
        self._send(payload)

    def whatif_payload(self, r: dict) -> dict | None:
        outlook = self.crop.outlook if self.crop is not None else None
        if outlook is None:
            return None
        end = pd.Timestamp(r["end"])
        sown = outlook.sowing
        state = r["state"]
        gdd = float(state["cum_gdd"])
        base_g, new_g = r.get("grams_base"), r.get("grams_new")
        est = self.crop.estimate
        clusters = 0.0
        if est is not None:
            recent = est.daily.loc[~est.daily["ahead"], "clusters"].tail(3).mean()
            fade = est.params.fade_per_day ** max(0, (end - est.daily.index[~est.daily["ahead"]].max()).days)
            clusters = float(recent * fade * ((new_g / base_g) if base_g else 1.0))
        bars, why = [], plain(r.get("story", ""))
        y = None
        if base_g is not None and new_g is not None:
            low = est.params.seed_set_low / est.params.seed_set * 0.85 if est else 0.5
            high = est.params.seed_set_high / est.params.seed_set * 1.15 if est else 1.5
            bars = [{"label": "Unchanged", "value": base_g, "low": base_g * low, "high": base_g * high},
                    {"label": "With the change", "value": new_g, "low": new_g * low, "high": new_g * high,
                     "highlight": True}]
            d = new_g - base_g
            y = {"title": r.get("title", "Projection"), "grams": new_g, "low": new_g * low, "high": new_g * high,
                 "sub": f"{d:+.0f} g against no change · harvest ~{r.get('harvest', '–')}",
                 "jar": "with the change", "bars": bars, "explain": why}
        return {"das": (end - sown).days, "date_text": f"{end:%d %b %Y}", "when": "PROJECTION",
                "stage": science.crop_stage(gdd), "height": state["height"], "leaves": state["leaves"],
                "branches": state["branches"], "form": float(np.clip(gdd / science.GDD_MATURITY, 0, 1)),
                "fraction": float(np.clip(gdd / science.GDD_MATURITY, 0, 1)), "gdd": gdd,
                "health": float(r.get("health", 1.0)), "flowers": int(round(max(clusters, 0))),
                "note": f"Thermal age {gdd:,.0f} °C·day  ·  plant health {r.get('health', 1.0):.0%}",
                "season_days": 0, "yield": y}

    def scenario_payload(self, r: dict) -> dict | None:
        outlook = self.crop.outlook if self.crop is not None else None
        sown = outlook.sowing if outlook is not None else (self.session.sowing_date or pd.Timestamp.now().normalize())
        ref_end = max(float(r.get("ref_growth_end", 0.88)), 0.05)
        if outlook is not None:
            full = {name: float(outlook.sheet[name].max()) / ref_end for name in ("height", "leaves", "branches")}
        else:
            full = {"height": 36.0, "leaves": 8.5, "branches": 9.5}
        g = float(r["growth"])
        health_ratio = float(r.get("health_flowering", 1)) / max(float(r.get("ref_health_flowering", 1)), 0.05)
        growth_ratio = float(r.get("growth_end", ref_end)) / ref_end
        ratio = float(np.clip(health_ratio * growth_ratio, 0, 2))
        est = self.crop.estimate if self.crop is not None else None
        y = None
        flowers = 0
        if est is not None:
            base, grams = est.grams, est.grams * ratio
            low = est.params.seed_set_low / est.params.seed_set * 0.85
            high = est.params.seed_set_high / est.params.seed_set * 1.15
            y = {"title": r.get("title", "Scenario"), "grams": grams, "low": grams * low, "high": grams * high,
                 "sub": f"{grams - base:+.0f} g against the crop as it is",
                 "jar": "in this scenario",
                 "bars": [{"label": "Crop as it is", "value": base, "low": base * low, "high": base * high},
                          {"label": "This scenario", "value": grams, "low": grams * low, "high": grams * high,
                           "highlight": True}],
                 "explain": (f"The scenario simulation ends with growth {r.get('growth_end', 0):.2f} against "
                             f"{ref_end:.2f} with no change, and the bed's health while flowering is "
                             f"{r.get('health_flowering', 0):.2f} against {r.get('ref_health_flowering', 0):.2f}. "
                             f"Seed yield follows both: {base:,.0f} g × {health_ratio:.2f} × {growth_ratio:.2f} = "
                             f"{grams:,.0f} g. Main stress: {r.get('stress', 'none')}.")}
            if r.get("day", 0) >= 25:
                flowers = int(round(float(est.daily["clusters"].max()) * ratio * min(1.0, (r["day"] - 20) / 15)))
        day = sown + pd.Timedelta(days=int(r["day"]))
        return {"das": int(r["day"]), "date_text": f"simulated day {int(r['day'])}", "when": "SCENARIO",
                "stage": r.get("stage", "–"), "height": g * full["height"], "leaves": g * full["leaves"],
                "branches": g * full["branches"], "form": float(np.clip(r["day"] / 50, 0, 1)),
                "fraction": float(np.clip(r["day"] / 50, 0, 1)), "health": float(np.clip(r.get("health", 1), 0, 1)),
                "flowers": flowers, "season_days": 50,
                "note": f"Bed health {r.get('health', 1):.2f}  ·  {r.get('stress', '')}"
                        + (f"  ·  {r['dead']} plants dead" if r.get("dead") else ""),
                "yield": y, "day_date": f"{day:%d %b %Y}"}

    # ---- sending to the 3D page ----------------------------------------------------------

    def _send(self, payload: dict | None = None) -> None:
        if payload is None:
            payload = self._result if self._result is not None else (
                self.growth_payload(self._day) if self._day is not None else None)
            if payload is None:
                return
        payload = _safe(payload)
        if self.server is not None:
            self.server.data.set(growth=payload)
        self._run(f"window.twinSetGrowth && window.twinSetGrowth({json.dumps(payload)})")

    # ---- live readings for the 3D page -------------------------------------------------

    def _push_config(self) -> None:
        if self.server is None:
            return
        sown = self.session.sowing_date
        sensors = [dict(key=s.source, label=s.label, unit=s.unit, device=s.device, min=s.minimum,
                        max=s.maximum, note=s.note) for s in SENSORS]
        thresholds = {key: [low, high] for key, low, high in self.session.settings.thresholds}
        self.server.data.set(config=dict(sowing_date=None if sown is None else f"{sown:%Y-%m-%d}",
                                         sensors=sensors, thresholds=thresholds,
                                         interval=self.session.settings.live_interval, history_minutes=60))

    def _live_changed(self) -> None:
        feed = self.live_feed
        snap = feed.last_snapshot
        if snap is not None:
            payload = {item.source: item.value for item in snap.fields if item.present}
            payload.update(snap.extra)
            if snap.available is not None:
                payload["available"] = snap.available
            stamp = snap.received.timestamp()
            if not self._history or self._history[-1]["t"] != stamp:
                self._history.append({"t": stamp, "data": payload})
            while self._history and self._history[0]["t"] < datetime.now().timestamp() - 3600:
                self._history.popleft()
        self._push_live()

    def _push_live(self) -> None:
        if self.server is None or self.live_feed is None:
            return
        feed = self.live_feed
        state = {LIVE: "live", CONNECTING: "connecting", REJECTED: "rejected", OFF: "no_credentials"}.get(
            feed.state, "offline")
        snap = feed.last_snapshot
        data = self._history[-1]["data"] if self._history else None
        host = feed.url.split("//")[-1].split("/")[0] if feed.url else ""
        received = None if snap is None else snap.received
        if data is None:                       # no live answer yet: the newest recorded reading
            clean = self.session.clean
            if not clean.empty:
                row = clean.iloc[-1]
                data = {s.source: (None if pd.isna(row.get(s.name)) else float(row.get(s.name)))
                        for s in SENSORS if s.name in clean.columns}
                received = pd.Timestamp(row["timestamp"]).to_pydatetime()
                state = "recorded"
        self.server.data.set(
            live=dict(state=state, message=feed.message or "", host=host, interval=feed.interval,
                      received=None if received is None else received.isoformat(timespec="seconds"),
                      received_at=None if received is None else received.timestamp(),
                      data=data, can_sign_in=False, sign_in_source="the application"),
            history=list(self._history))

    # ---- older interface kept for the main window -------------------------------------

    def reload_libraries(self) -> None:
        pass

    def shut_down(self) -> None:
        self._clock.stop()
        if self.server is not None:
            self.server.close()
            self.server = None


def _safe(value):
    if isinstance(value, dict):
        return {k: _safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_safe(v) for v in value]
    if isinstance(value, (float, np.floating)):
        return None if not np.isfinite(value) else float(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.isoformat()
    return value
