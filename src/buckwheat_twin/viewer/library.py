"""Read the exported plant libraries (assets/exported/<scenario>/manifest.json).

A library is one scenario: a soil model plus one GLB file per growth state.
Libraries are written by scripts/export_plant_states.py. Everything in them
is a hypothetical simulation, and the manifest says so.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

MANIFEST_NAME = "manifest.json"
EXPECTED_KIND = "plant_state_library"
CUSTOM_SCENARIO = "CUSTOM"
CUSTOM_PREFIX = "custom_"


@dataclass(frozen=True)
class PlantState:
    index: int
    file: str
    simulated_day: float
    growth_factor: float
    stage: str
    plants: int
    tallest_plant_m: float
    environment: dict[str, float]
    health_mean: float | None = None
    health_state: str | None = None
    dead_plants: int = 0
    dominant_stress: str | None = None


@dataclass(frozen=True)
class PlantLibrary:
    folder: Path
    scenario: str
    stress_onset_day: int | None
    scenario_changes: dict[str, float]
    days_to_maturity: float
    soil_file: str
    note: str
    states: tuple[PlantState, ...]
    custom_title: str = ""
    description: str = ""
    timeline: tuple[dict, ...] = ()     # the events of a custom scenario

    @property
    def key(self) -> str:
        """Folder name, used in the viewer's addresses."""
        return self.folder.name

    @property
    def is_custom(self) -> bool:
        return self.scenario == CUSTOM_SCENARIO

    @property
    def title(self) -> str:
        return self.custom_title or self.scenario.replace("_", " ").capitalize()


class LibraryError(Exception):
    """A plant library folder is incomplete or not in the expected form."""


def load_library(folder: Path) -> PlantLibrary:
    folder = Path(folder)
    manifest_path = folder / MANIFEST_NAME
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise LibraryError(f"Cannot read {manifest_path}: {error}") from error
    if manifest.get("kind") != EXPECTED_KIND:
        raise LibraryError(f"{manifest_path} is not a plant library manifest")

    states = []
    for record in manifest.get("states", []):
        if not (folder / record["file"]).is_file():
            raise LibraryError(f"{folder} is missing {record['file']}")
        states.append(PlantState(
            index=int(record["index"]), file=record["file"],
            simulated_day=float(record["simulated_day"]),
            growth_factor=float(record["growth_factor"]), stage=record["stage"],
            plants=int(record["plants"]), tallest_plant_m=float(record["tallest_plant_m"]),
            environment=dict(record.get("environment", {})),
            health_mean=record.get("health_mean"), health_state=record.get("health_state"),
            dead_plants=int(record.get("dead_plants", 0)),
            dominant_stress=record.get("dominant_stress")))
    if not states:
        raise LibraryError(f"{manifest_path} lists no growth states")
    if not (folder / manifest["soil_file"]).is_file():
        raise LibraryError(f"{folder} is missing {manifest['soil_file']}")

    settings = manifest.get("generator_settings", {})
    return PlantLibrary(
        folder=folder, scenario=manifest["scenario"],
        stress_onset_day=manifest.get("stress_onset_day"),
        scenario_changes=dict(manifest.get("scenario_changes") or {}),
        days_to_maturity=float(settings.get("days_to_maturity", states[-1].simulated_day)),
        soil_file=manifest["soil_file"],
        note=manifest.get("provenance", {}).get("note", ""),
        states=tuple(sorted(states, key=lambda state: state.index)),
        custom_title=manifest.get("title", ""), description=manifest.get("description", ""),
        timeline=tuple(manifest.get("timeline") or ()))


def find_libraries(root: Path) -> tuple[list[PlantLibrary], list[str]]:
    """All usable libraries under root, healthy scenario first, plus any problems."""
    root = Path(root)
    libraries, problems = [], []
    if root.is_dir():
        for folder in sorted(p for p in root.iterdir() if (p / MANIFEST_NAME).is_file()):
            try:
                libraries.append(load_library(folder))
            except LibraryError as error:
                problems.append(str(error))
    libraries.sort(key=lambda library: (library.is_custom, library.scenario != "OPTIMAL",
                                        library.scenario, library.key))
    return libraries, problems
