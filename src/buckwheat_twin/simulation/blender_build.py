"""Build exact 3D frames for a custom scenario by running Blender in the background.

This is optional. Charts and the closest pre-built views never need
Blender. When Blender is installed, the application can ask it to generate
the bed for the exact conditions and days chosen, which is what makes a
true animation of a custom scenario possible. Blender's window is never
opened, and the original .blend model is not touched.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import time
from pathlib import Path

from ..config import Settings
from ..viewer.library import CUSTOM_PREFIX, MANIFEST_NAME

MAX_FRAMES = 26
RECORDED_FOLDER = "recorded_greenhouse"     # kept: the bed following the recording, no what-if
EXPORT_SCRIPT = Path("scripts") / "export_plant_states.py"
JOB_FOLDER = "jobs"


def find_blender(settings: Settings) -> Path | None:
    """The configured Blender, else one on PATH, else the newest standard installation."""
    candidates: list[Path] = []
    if settings.blender:
        candidates.append(Path(settings.blender))
    on_path = shutil.which("blender")
    if on_path:
        candidates.append(Path(on_path))
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramW6432")):
        if base:
            foundation = Path(base) / "Blender Foundation"
            if foundation.is_dir():
                candidates.extend(sorted(foundation.glob("Blender */blender.exe"), reverse=True))
    return next((path for path in candidates if path.is_file()), None)


def animation_days(first: int, last: int, limit: int = MAX_FRAMES) -> list[int]:
    """Whole days from first to last, thinned evenly if there are too many."""
    first, last = sorted((int(first), int(last)))
    step = max(1, math.ceil((last - first) / max(limit - 1, 1)))
    days = list(range(first, last + 1, step))
    if days[-1] != last:
        days.append(last)
    return days


def remove_old_custom_libraries(library_root: Path) -> None:
    """Delete earlier custom builds. Only folders this module created are touched."""
    library_root = Path(library_root)
    if not library_root.is_dir():
        return
    for folder in library_root.glob(f"{CUSTOM_PREFIX}*"):
        if folder.is_dir() and ((folder / MANIFEST_NAME).is_file() or not any(folder.iterdir())):
            shutil.rmtree(folder, ignore_errors=True)


def remove_recorded_library(library_root: Path) -> None:
    """Delete the previous build of the recorded greenhouse before a new one."""
    folder = Path(library_root) / RECORDED_FOLDER
    if folder.is_dir() and (folder / MANIFEST_NAME).is_file():
        shutil.rmtree(folder, ignore_errors=True)


def prepare_job(settings: Settings, events: list[dict], days: list[int],
                description: str, title: str = "Custom scenario",
                folder: str | None = None) -> tuple[Path, str]:
    """Write the job file Blender will read. Returns (job file, output folder name).
    Custom builds get a new dated folder; `folder` names a fixed one instead."""
    folder = folder or f"{CUSTOM_PREFIX}{time.strftime('%Y%m%d_%H%M%S')}"
    job_dir = Path(settings.app_data) / JOB_FOLDER
    job_dir.mkdir(parents=True, exist_ok=True)
    job_file = job_dir / "custom_scenario.json"
    job_file.write_text(json.dumps({
        "events": events, "days": days, "folder": folder,
        "title": title, "description": description}, indent=2), encoding="utf-8")
    return job_file, folder


def blender_arguments(settings: Settings, job_file: Path) -> list[str]:
    return ["--background", "--factory-startup", "--python",
            str(Path(settings.project_root) / EXPORT_SCRIPT), "--",
            "--job", str(job_file), "--out", str(settings.plant_library)]
