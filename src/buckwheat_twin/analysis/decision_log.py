"""What the grower did about each decision: done, snoozed or not needed.

A decision the grower has acted on is set aside for a while, so the list shows
only what still needs doing:

  Done          until midnight for a "Today" or "Suggested" decision; for two
                hours for an "Act now" decision, because if the greenhouse is
                still too hot after that, the advice should come back
  Snoozed       for 1 hour, 3 hours, or until 07:00 the next morning
  Not needed    for 24 hours

A decision that has been set aside comes back early if it becomes more urgent
than it was when the grower acted on it (for example "Today" turning into
"Act now"). Every action is kept, with its time, so the day's log can be read
back and an action can be undone. Decisions that only report that things are on
track take no action.

Actions are matched to decisions by the decision's key (the rule that made it),
not by its wording, which changes with the numbers.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .decisions import LEVEL_ORDER, Decision

DONE, SNOOZED, DISMISSED = "done", "snoozed", "dismissed"
ACTION_TEXT = {DONE: "Done", SNOOZED: "Snoozed", DISMISSED: "Not needed"}
SNOOZE_CHOICES = (("For 1 hour", 1.0), ("For 3 hours", 3.0), ("Until tomorrow morning", None))
DONE_HOURS_URGENT = 2.0
DISMISS_HOURS = 24.0
MORNING_HOUR = 7


@dataclass(frozen=True)
class Action:
    id: int
    key: str
    title: str
    level: str                  # the decision's urgency when the grower acted
    action: str                 # done, snoozed or dismissed
    at: pd.Timestamp
    until: pd.Timestamp
    undone: bool = False

    @property
    def text(self) -> str:
        return ACTION_TEXT.get(self.action, self.action)


@dataclass
class View:
    """The decisions as the page shows them."""
    open: list[Decision] = field(default_factory=list)        # still to do, and the on-track notes
    set_aside: list[tuple[Decision, Action]] = field(default_factory=list)
    returned: dict[str, Action] = field(default_factory=dict)  # key -> the action it came back from
    log: list[Action] = field(default_factory=list)            # today's actions, newest first

    @property
    def to_do(self) -> list[Decision]:
        return [d for d in self.open if d.level != "good"]


def actionable(decision: Decision) -> bool:
    return decision.level != "good"


def hold_until(action: str, level: str, now: pd.Timestamp, hours: float | None = None) -> pd.Timestamp:
    """When a decision the grower has acted on may show again."""
    now = pd.Timestamp(now)
    if action == DONE:
        if level == "critical":
            return now + pd.Timedelta(hours=DONE_HOURS_URGENT)
        return now.normalize() + pd.Timedelta(days=1)
    if action == SNOOZED:
        if hours is not None:
            return now + pd.Timedelta(hours=hours)
        morning = now.normalize() + pd.Timedelta(hours=MORNING_HOUR)
        return morning if morning > now else morning + pd.Timedelta(days=1)
    if action == DISMISSED:
        return now + pd.Timedelta(hours=DISMISS_HOURS)
    raise ValueError(f"Unknown action: {action}")


def from_rows(rows) -> list[Action]:
    """Actions from the store's rows (id, key, title, level, action, at, until, undone)."""
    return [Action(int(r[0]), r[1], r[2], r[3], r[4], pd.Timestamp(r[5]), pd.Timestamp(r[6]), bool(r[7]))
            for r in rows]


def holding(actions: list[Action], now: pd.Timestamp) -> dict[str, Action]:
    """key -> the latest action that still sets that decision aside."""
    now = pd.Timestamp(now)
    held: dict[str, Action] = {}
    for action in sorted(actions, key=lambda a: (a.at, a.id)):
        if action.undone:
            continue
        if action.until > now:
            held[action.key] = action
        else:
            held.pop(action.key, None)
    return held


def apply(decisions: list[Decision], actions: list[Action], now: pd.Timestamp) -> View:
    """Split the decisions into those still to do and those set aside."""
    now = pd.Timestamp(now)
    held = holding(actions, now)
    view = View()
    for decision in decisions:
        action = held.get(decision.key) if actionable(decision) else None
        if action is None:
            view.open.append(decision)
        elif LEVEL_ORDER.get(decision.level, 9) < LEVEL_ORDER.get(action.level, 9):
            view.open.append(decision)            # more urgent than when it was set aside
            view.returned[decision.key] = action
        else:
            view.set_aside.append((decision, action))
    today = now.normalize()
    view.log = sorted((a for a in actions if not a.undone and a.at >= today),
                      key=lambda a: (a.at, a.id), reverse=True)
    return view


def next_change(actions: list[Action], now: pd.Timestamp) -> pd.Timestamp | None:
    """The next moment a set-aside decision may come back."""
    times = [a.until for a in holding(actions, now).values()]
    return min(times) if times else None
