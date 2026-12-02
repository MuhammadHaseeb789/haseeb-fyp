"""Pick the pre-built 3D state that looks most like a simulated day.

The 3D view can only show growth states that were exported in advance. For
a custom scenario the nearest one is shown, and the difference is reported
so nobody mistakes it for an exact drawing.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..viewer.library import PlantLibrary, PlantState
from .rules import BedDay

GROWTH_WEIGHT = 1.0
HEALTH_WEIGHT = 0.8
STRESS_MISMATCH = 0.15       # cost of showing a different kind of stress


@dataclass(frozen=True)
class Match:
    library: PlantLibrary
    state: PlantState
    growth_difference: float     # shown state minus simulated value
    health_difference: float
    same_stress: bool

    def describe(self) -> str:
        text = (f"Closest pre-built view: {self.library.title}, state {self.state.index + 1}. "
                f"Growth differs by {abs(self.growth_difference):.2f} and health by "
                f"{abs(self.health_difference):.2f} (both on a 0 to 1 scale).")
        if not self.same_stress:
            text += " No pre-built view shows this kind of stress, so the colouring is only indicative."
        return text


def closest_state(day: BedDay, libraries: list[PlantLibrary]) -> Match | None:
    best, best_cost = None, float("inf")
    for library in libraries:
        for state in library.states:
            health = 1.0 if state.health_mean is None else state.health_mean
            stress = state.dominant_stress or "NONE"
            stressed = day.health_mean < 0.9 or day.dominant_stress != "NONE"
            same = (stress == day.dominant_stress) or (not stressed and health >= 0.9)
            cost = (GROWTH_WEIGHT * abs(state.growth_factor - day.growth_factor)
                    + HEALTH_WEIGHT * abs(health - day.health_mean)
                    + (0.0 if same else STRESS_MISMATCH))
            if cost < best_cost:
                best_cost = cost
                best = Match(library, state, state.growth_factor - day.growth_factor,
                             health - day.health_mean, same)
    return best
