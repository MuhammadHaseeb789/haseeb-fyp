"""Tests for the AI Decisions buttons: Done, Snooze and Not needed set a decision
aside for a while, keep a log that can be undone, and let a decision come back
early when it becomes more urgent."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
import pytest

from buckwheat_twin.analysis import decision_log, decisions
from buckwheat_twin.analysis.decisions import Decision
from buckwheat_twin.data.store import Store

NOW = pd.Timestamp("2026-12-26 11:00")


def _decision(key: str, level: str = "warning", title: str | None = None) -> Decision:
    return Decision(title or key.replace("_", " ").capitalize(), level, "ok", ["because"], key=key)


def _action(id_, key, action, level="warning", at=NOW, until=None, undone=False):
    until = until if until is not None else decision_log.hold_until(action, level, at)
    return decision_log.Action(id_, key, key, level, action, at, until, undone)


def test_every_decision_gets_a_key_that_ignores_its_numbers():
    assert decisions.decision_key("Run the grow light 8 h longer each evening") == "grow_light"
    assert decisions.decision_key("Run the grow light 3 h longer each evening") == "grow_light"
    assert decisions.decision_key("Plan the harvest for about 07 December") == "harvest"
    assert decisions.decision_key("Something new: check it") == "something_new_check_it"
    days = pd.DataFrame()
    hot = decisions.Situation(now={"air_temp": 35.0, "humidity": 30.0}, when=NOW, live=True, days=days,
                              forecast={"air_temp": [(1, 36.0, 0.8)]})
    found = decisions.decide(hot)
    assert found and all(d.key for d in found) and found[0].key == "cool"


def test_how_long_a_decision_is_set_aside():
    assert decision_log.hold_until("done", "warning", NOW) == pd.Timestamp("2026-12-27 00:00")
    assert decision_log.hold_until("done", "critical", NOW) == NOW + pd.Timedelta(hours=2)
    assert decision_log.hold_until("snoozed", "info", NOW, 1) == NOW + pd.Timedelta(hours=1)
    assert decision_log.hold_until("snoozed", "info", NOW, None) == pd.Timestamp("2026-12-27 07:00")
    early = pd.Timestamp("2026-12-26 05:30")
    assert decision_log.hold_until("snoozed", "info", early, None) == pd.Timestamp("2026-12-26 07:00")
    assert decision_log.hold_until("dismissed", "info", NOW) == NOW + pd.Timedelta(hours=24)


def test_done_sets_a_decision_aside_and_it_comes_back_later():
    water, shade, fine = _decision("water"), _decision("shade"), _decision("growth_ok", "good")
    actions = [_action(1, "water", "done")]
    view = decision_log.apply([water, shade, fine], actions, NOW + pd.Timedelta(hours=1))
    assert [d.key for d in view.open] == ["shade", "growth_ok"]
    assert [d.key for d, _ in view.set_aside] == ["water"]
    assert [a.id for a in view.log] == [1]
    tomorrow = decision_log.apply([water, shade, fine], actions, pd.Timestamp("2026-12-27 08:00"))
    assert [d.key for d in tomorrow.open] == ["water", "shade", "growth_ok"]
    assert tomorrow.log == []                         # the log shows today's actions


def test_a_decision_comes_back_early_when_it_becomes_more_urgent():
    actions = [_action(1, "water", "snoozed", level="warning", until=NOW + pd.Timedelta(hours=3))]
    worse = _decision("water", "critical")
    view = decision_log.apply([worse], actions, NOW + pd.Timedelta(minutes=30))
    assert view.open == [worse] and "water" in view.returned
    milder = _decision("water", "info")
    view = decision_log.apply([milder], actions, NOW + pd.Timedelta(minutes=30))
    assert view.open == [] and len(view.set_aside) == 1


def test_undo_and_on_track_notes_are_never_set_aside():
    actions = [_action(1, "water", "dismissed", undone=True), _action(2, "growth_ok", "done", level="good")]
    view = decision_log.apply([_decision("water"), _decision("growth_ok", "good")], actions, NOW)
    assert [d.key for d in view.open] == ["water", "growth_ok"]
    assert decision_log.next_change(actions, NOW) == pd.Timestamp("2026-12-27 00:00")


def test_actions_are_kept_in_the_database(tmp_path):
    store = Store(tmp_path)
    first = store.save_decision_action("water", "Water the bed today", "warning", "done", NOW,
                                       NOW + pd.Timedelta(hours=13))
    store.save_decision_action("shade", "Shade the roof at midday", "warning", "snoozed",
                               NOW + pd.Timedelta(minutes=5), NOW + pd.Timedelta(hours=1))
    store.undo_decision_action(first)
    actions = decision_log.from_rows(Store(tmp_path).load_decision_actions(NOW.normalize()))
    assert [(a.key, a.action, a.undone) for a in actions] == [("water", "done", True),
                                                             ("shade", "snoozed", False)]
    assert actions[1].until == NOW + pd.Timedelta(hours=1)


def test_the_page_buttons_set_decisions_aside(tmp_path, write_day):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from buckwheat_twin.ui.crop import CropState
    from buckwheat_twin.ui.decisions_page import DecisionCard, DecisionsPage, HandledRow
    from buckwheat_twin.ui.session import load_session
    from conftest import build_photo_dataset

    QApplication.instance() or QApplication([])
    crop = CropState(load_session(build_photo_dataset(tmp_path, write_day)))
    crop.decisions = [_decision("water", "warning", "Water the bed today"),
                      _decision("shade", "info", "Shade the roof at midday"),
                      _decision("growth_ok", "good", "Growth on track")]
    page = DecisionsPage(crop)
    page.refresh(force=True)
    cards = [w for w in page.flow._items if isinstance(w, DecisionCard)]
    assert len(cards) == 3
    assert not hasattr(cards[2], "buttons")                 # on-track notes take no action
    cards[0].buttons["done"].click()
    assert [d.key for d in crop.open_decisions] == ["shade", "growth_ok"]
    rows = [page.handled_rows.itemAt(i).widget() for i in range(page.handled_rows.count())]
    handled = [r for r in rows if isinstance(r, HandledRow)]
    assert len(handled) == 1 and handled[0].action.key == "water"
    assert page.summary.text().startswith("1 action · 1 handled")
    handled[0].undo.emit(handled[0].action.id)
    assert [d.key for d in crop.open_decisions] == ["water", "shade", "growth_ok"]
