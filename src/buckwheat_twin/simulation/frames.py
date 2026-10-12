"""Turn a simulated scenario and a range of days into frames for the 3D view."""

from __future__ import annotations

from dataclasses import dataclass

from ..viewer.library import PlantLibrary
from .matching import closest_state
from .rules import DEFAULT_PARAMETERS, BedDay
from .scenario import Scenario


@dataclass(frozen=True)
class Frame:
    day: int
    library_key: str
    state_index: int
    exact: bool
    note: str


def library_events(library: PlantLibrary) -> list[dict] | None:
    """The dated conditions a library was built for, in Scenario.events() form."""
    if library.timeline:
        return [{key: (int(value) if key == "day" else round(float(value), 4))
                 for key, value in event.items()} for event in library.timeline]
    scenario = Scenario(onset_day=library.stress_onset_day or 0)
    if set(library.scenario_changes) - set(DEFAULT_PARAMETERS.baseline):
        return None
    scenario.changed.update(library.scenario_changes)
    return scenario.events()


def exact_library(scenario: Scenario, libraries: list[PlantLibrary]) -> PlantLibrary | None:
    """A library generated for exactly these conditions, newest custom build first."""
    wanted = scenario.events()
    matches = [library for library in libraries if library_events(library) == wanted]
    matches.sort(key=lambda library: (not library.is_custom, library.key), reverse=False)
    custom = sorted((m for m in matches if m.is_custom), key=lambda m: m.key, reverse=True)
    return (custom or matches or [None])[0]


def frames_for_days(scenario: Scenario, bed: list[BedDay], first: int, last: int,
                    libraries: list[PlantLibrary]) -> list[Frame]:
    """Frames for an animation from day `first` to day `last`.

    Exact frames are used when a library built for these conditions covers
    days in the range. Otherwise each day shows the closest pre-built view."""
    first, last = sorted((int(first), int(last)))
    last = min(last, len(bed) - 1)
    exact = exact_library(scenario, libraries)
    if exact is not None:
        frames = []
        for state in exact.states:
            day = int(round(state.simulated_day))
            if first <= day <= last and (not frames or frames[-1].day != day):
                frames.append(Frame(day, exact.key, state.index, True,
                                    f"Simulated day {day}: {bed[day].stage}, bed health "
                                    f"{bed[day].health_mean:.2f}. This view was generated for "
                                    f"exactly these conditions."))
        if frames:
            return frames
    frames = []
    for day in range(first, last + 1):
        match = closest_state(bed[day], libraries)
        if match is None:
            break
        if frames and (frames[-1].library_key, frames[-1].state_index) == (
                match.library.key, match.state.index):
            continue
        frames.append(Frame(day, match.library.key, match.state.index, False,
                            f"Simulated day {day}. " + match.describe()))
    return frames


NEAREST_BUILT_DAY = 1      # an exact build made every other day still serves the day between


def frame_for_day(scenario: Scenario, bed: list[BedDay], day: int,
                  libraries: list[PlantLibrary]) -> Frame | None:
    """The 3D view for one simulated day: a state generated for exactly these
    conditions on that day or the next to it, else the closest pre-built view."""
    day = max(0, min(int(day), len(bed) - 1))
    exact = exact_library(scenario, libraries)
    if exact is not None and exact.states:
        state = min(exact.states, key=lambda s: abs(s.simulated_day - day))
        built = int(round(state.simulated_day))
        if abs(built - day) <= NEAREST_BUILT_DAY:
            when = "that day" if built == day else f"day {built}, the nearest day built"
            return Frame(built, exact.key, state.index, True,
                         f"Simulated day {day}. This view was generated for exactly these "
                         f"conditions on {when}.")
    frames = frames_for_days(scenario, bed, day, day, libraries)
    return frames[0] if frames else None
