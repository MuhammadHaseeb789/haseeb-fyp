"""The crop as the whole application sees it, computed once and shared by the pages.

  daily        plant-science numbers per day (VPD, DLI, GDD...) from the recorded
               readings and every live reading stored in the database
  outlook      the growth model (ml/growth.py) trained on the measured plants,
               with the plants' path through the days ahead
  flower_days  flowers counted in the camera and side photos, per day
  estimate     the seed yield estimate from the flowers
  decisions    what to do now, with reasons

Training and photo reading run on background threads; pages listen to
`updated` and redraw. Photos already measured are kept in the database, so
only new photos are read on later starts.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from PySide6.QtCore import QObject, QThread, QTimer, Signal

from ..analysis import decision_log, decisions, science, yield_model
from ..ml import growth
from .session import Session

LIVE_REFRESH_MS = 60_000


class _Worker(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, job):
        super().__init__()
        self._job = job

    def run(self) -> None:
        try:
            self.done.emit(self._job())
        except Exception as error:          # reported on the pages, never fatal
            self.failed.emit(f"{type(error).__name__}: {error}")


class _PhotoWorker(QThread):
    progressed = Signal(int, int)

    def __init__(self, jobs: list, store):
        super().__init__()
        self._jobs, self._store, self._stop = jobs, store, False

    def stop(self) -> None:
        self._stop = True

    def run(self) -> None:
        batch = []
        for number, job in enumerate(self._jobs, start=1):
            if self._stop:
                break
            batch.append(yield_model.measure_job(job))
            if len(batch) >= 20 or number == len(self._jobs):
                self._store.save_flowers(batch)
                batch = []
                self.progressed.emit(number, len(self._jobs))
        if batch:
            self._store.save_flowers(batch)


def combined_readings(session: Session) -> pd.DataFrame:
    """The recorded readings followed by the stored live readings."""
    live = session.store.load_live()
    if live.empty:
        return session.clean
    last = session.clean["timestamp"].max() if not session.clean.empty else None
    if last is not None:
        live = live[live["timestamp"] > last]
    if live.empty:
        return session.clean
    return pd.concat([session.clean, live], ignore_index=True, sort=False)


class CropState(QObject):
    updated = Signal()
    flowers_progress = Signal(int, int)     # photos read, photos to read
    decisions_changed = Signal()

    def __init__(self, session: Session, feed=None):
        super().__init__()
        self.session, self.feed = session, feed
        self.params = yield_model.DEFAULT
        self.daily = pd.DataFrame()
        self.conditions = pd.DataFrame()
        self.outlook: growth.GrowthOutlook | None = None
        self.flower_days = pd.DataFrame()
        self.estimate: yield_model.YieldEstimate | None = None
        self.decisions: list[decisions.Decision] = []
        self.actions: list[decision_log.Action] = []     # what the grower did about them
        self._held: frozenset = frozenset()
        self._hold_timer = QTimer(self)                  # set-aside decisions coming back
        self._hold_timer.setInterval(30_000)
        self._hold_timer.timeout.connect(self._check_holds)
        self._load_actions()
        self.error = ""
        self.ready = False
        self.photos_total = self.photos_done = 0
        self._worker: _Worker | None = None
        self._photos: _PhotoWorker | None = None
        self._live_count = -1
        self._timer = QTimer(self)
        self._timer.setInterval(LIVE_REFRESH_MS)
        self._timer.timeout.connect(self._live_tick)
        if feed is not None:
            feed.changed.connect(self._feed_changed)

    # ---- computing ------------------------------------------------------------------

    def ensure_sowing(self) -> None:
        if self.session.sowing_date is None:          # the growth sheet starts on the sowing day
            path = growth.find_sheet(self.session.settings)
            if path is not None:
                try:
                    self.session.set_sowing_date(growth.load_sheet(path).index.min())
                except (OSError, ValueError):
                    pass

    def start(self) -> None:
        self.ensure_sowing()
        self.refresh()
        self.read_photos()
        self._timer.start()
        self._hold_timer.start()

    def refresh(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        session = self.session
        sheet_path = growth.find_sheet(session.settings)

        def job():
            readings = combined_readings(session)
            daily = science.daily_table(readings)
            result = {"daily": daily, "outlook": None, "error": ""}
            sowing = session.sowing_date
            if sheet_path is not None:
                sheet = growth.load_sheet(sheet_path)
                result["outlook"] = growth.build_outlook(sheet, daily, sowing)
            conditions = result["outlook"].conditions if result["outlook"] is not None else \
                science.with_totals(daily, sowing)
            result["conditions"] = conditions
            flower_days = yield_model.daily_flowers(session.store.load_flowers(), self.params)
            result["flower_days"] = flower_days
            result["estimate"] = yield_model.estimate(flower_days, conditions, params=self.params)
            return result

        self._worker = _Worker(job)
        self._worker.done.connect(self._computed)
        self._worker.failed.connect(self._failed)
        self._worker.start()

    def _computed(self, result: dict) -> None:
        self.daily, self.outlook = result["daily"], result["outlook"]
        self.conditions = result["conditions"]
        self.flower_days, self.estimate = result["flower_days"], result["estimate"]
        self.error, self.ready = "", True
        self.update_decisions()
        self.updated.emit()

    def _failed(self, message: str) -> None:
        self.error = message
        self.updated.emit()

    def read_photos(self) -> None:
        """Count flowers in photos not yet measured (camera and side photos)."""
        if self._photos is not None and self._photos.isRunning():
            return
        settings = self.session.settings
        jobs = yield_model.photo_jobs(self.session.photos, settings.side_photos,
                                      self.session.store.flower_paths(), self.params)
        self.photos_total, self.photos_done = len(jobs), 0
        if not jobs:
            return
        self._photos = _PhotoWorker(jobs, self.session.store)
        self._photos.progressed.connect(self._photo_progress)
        self._photos.finished.connect(self._photos_finished)
        self._photos.start()

    def _photo_progress(self, done: int, total: int) -> None:
        self.photos_done = done
        self.flowers_progress.emit(done, total)

    def _photos_finished(self) -> None:
        self.photos_total = 0
        self.refresh_yield()

    def refresh_yield(self, params: yield_model.YieldParameters | None = None) -> None:
        if params is not None:
            self.params = params
        self.flower_days = yield_model.daily_flowers(self.session.store.load_flowers(), self.params)
        self.estimate = yield_model.estimate(self.flower_days, self.conditions if not self.conditions.empty
                                             else None, params=self.params)
        self.update_decisions()
        self.updated.emit()

    @property
    def reading_photos(self) -> bool:
        return self._photos is not None and self._photos.isRunning()

    # ---- live --------------------------------------------------------------------

    def _feed_changed(self) -> None:
        self.update_decisions()

    def _live_tick(self) -> None:
        count = self.session.store.count_live()[0]
        if count != self._live_count and self._live_count >= 0:
            self.refresh()            # new live readings: recompute today's numbers
        self._live_count = count

    def latest_values(self) -> tuple[dict, pd.Timestamp | None, bool]:
        """(sensor name -> value, when, live?) — live values when the feed has a
        current reading, otherwise the last recorded reading."""
        from ..data.schema import SENSORS
        feed = self.feed
        if feed is not None and feed.last_snapshot is not None and not feed.stale:
            snap = feed.last_snapshot
            values = {}
            for sensor in SENSORS:
                try:
                    item = snap.by_source(sensor.source)
                except KeyError:
                    continue
                if isinstance(item.value, (int, float)) and not isinstance(item.value, bool) \
                        and item.value == item.value:
                    values[sensor.name] = float(item.value)
            return values, pd.Timestamp(snap.received), True
        clean = self.session.clean
        if clean.empty:
            return {}, None, False
        row = clean.iloc[-1]
        values = {k: float(row[k]) for k in clean.columns
                  if k not in ("timestamp", "image", "status") and pd.notna(row[k])}
        return values, pd.Timestamp(row["timestamp"]), False

    def update_decisions(self) -> None:
        values, when, live = self.latest_values()
        days = self.conditions if not self.conditions.empty else science.with_totals(self.daily, None) \
            if not self.daily.empty else pd.DataFrame()
        clean = self.session.clean
        moisture = clean[["soil_moisture_1", "soil_moisture_2"]].mean(axis=1).dropna() \
            if not clean.empty else pd.Series(dtype=float)
        today = pd.Timestamp.now().normalize()
        recorded_days = days[days.index <= today] if not days.empty else days
        stage = science.crop_stage(float(recorded_days["cum_gdd"].iloc[-1])) \
            if not recorded_days.empty else ""
        rate = None
        if self.outlook is not None and not self.outlook.future.empty:
            ahead = self.outlook.future["height"]
            if len(ahead) >= 2:
                rate = float((ahead.iloc[min(6, len(ahead) - 1)] - ahead.iloc[0]) / max(1, min(6, len(ahead) - 1)))
        est = self.estimate
        situation = decisions.Situation(
            now=values, when=when, live=live, days=recorded_days,
            forecast=self.forecast_points(),
            moisture_range=(float(moisture.quantile(0.1)), float(moisture.quantile(0.9)))
            if len(moisture) else (np.nan, np.nan),
            stage=stage, growth_rate=rate,
            flowers_recent=float(self.flower_days["clusters"].dropna().tail(3).mean())
            if not self.flower_days.empty and self.flower_days["clusters"].notna().any() else None,
            yield_g=est.grams if est else None, harvest_day=est.harvest_day if est else None)
        self.decisions = decisions.decide(situation)
        self.decisions_changed.emit()

    # ---- what the grower did about the decisions ------------------------------------

    def _load_actions(self) -> None:
        since = pd.Timestamp.now().normalize() - pd.Timedelta(days=2)
        try:
            self.actions = decision_log.from_rows(self.session.store.load_decision_actions(since))
        except Exception:                     # an older database without the table
            self.actions = []
        self._held = frozenset(decision_log.holding(self.actions, pd.Timestamp.now()))

    def view(self, now: pd.Timestamp | None = None) -> decision_log.View:
        """The decisions split into those still to do and those set aside."""
        return decision_log.apply(self.decisions, self.actions, now or pd.Timestamp.now())

    @property
    def open_decisions(self) -> list:
        return self.view().open

    def act(self, decision, action: str, hours: float | None = None) -> None:
        """Record that the grower did, snoozed or set aside a decision."""
        now = pd.Timestamp.now().floor("s")
        until = decision_log.hold_until(action, decision.level, now, hours)
        self.session.store.save_decision_action(decision.key, decision.title, decision.level,
                                                action, now, until)
        self._load_actions()
        self.decisions_changed.emit()

    def undo(self, action_id: int) -> None:
        self.session.store.undo_decision_action(action_id)
        self._load_actions()
        self.decisions_changed.emit()

    def _check_holds(self) -> None:
        """Bring decisions back when their time is up (checked every 30 s)."""
        held = frozenset(decision_log.holding(self.actions, pd.Timestamp.now()))
        if held != self._held:
            self._held = held
            self.decisions_changed.emit()

    def forecast_points(self) -> dict:
        """sensor -> [(hours ahead, value, error)] from the latest stored forecast."""
        try:
            forward = self.session.store.load_forward()
        except Exception:
            return {}
        if forward is None or forward.origin is None or forward.values.empty:
            return {}
        out = {}
        for target in forward.values["target"].unique():
            points = forward.part(target, "model")
            out[target] = [(int(r.horizon_hours), float(r.value), float(r.error)) for r in points.itertuples()]
        return out

    # ---- helpers for pages ---------------------------------------------------------

    def today_summary(self) -> dict:
        """Today's crop in a few numbers for the overview cards: day after sowing,
        stage, plant size, thermal age, light, VPD and the expected harvest."""
        today = pd.Timestamp.now().normalize()
        out = {"today": today, "sown": self.session.sowing_date, "day": None, "stage": "",
               "height": None, "leaves": None, "branches": None, "gdd": None, "gdd_rate": None,
               "dli": None, "dli_week": None, "harvest": None, "grams": None, "low": None, "high": None}
        sown = self.session.sowing_date
        if sown is not None:
            out["day"] = (today - sown).days
        outlook = self.outlook
        if outlook is not None:
            state = outlook.state_on(today)
            if state is not None:
                out.update(height=float(state["height"]), leaves=float(state["leaves"]),
                           branches=float(state["branches"]))
        days = self.conditions
        if days is not None and not days.empty:
            past = days[days.index <= today]
            if not past.empty:
                out["gdd"] = float(past["cum_gdd"].iloc[-1])
                out["gdd_rate"] = float(past["gdd"].tail(7).mean())
                out["stage"] = science.crop_stage(out["gdd"])
                recorded = past[past["readings"] > 0] if "readings" in past else past
                last = recorded if not recorded.empty else past
                out["dli"] = float(last["dli"].iloc[-1])
                out["dli_week"] = float(last["dli"].tail(7).mean())
        est = self.estimate
        if est is not None:
            out.update(harvest=est.harvest_day, grams=est.grams, low=est.grams_low, high=est.grams_high)
        return out

    def stage_on(self, day: pd.Timestamp) -> str:
        if self.conditions.empty or day not in self.conditions.index:
            return ""
        return science.crop_stage(float(self.conditions.at[day, "cum_gdd"]))

    def shut_down(self) -> None:
        if self._photos is not None:
            self._photos.stop()
            self._photos.wait(3000)
        if self._worker is not None:
            self._worker.wait(10000)
