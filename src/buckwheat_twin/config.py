"""Where the application finds its data.

The defaults match the project folder layout. To point the application at
another dataset (for example the new collection run), copy
config.example.toml to config.toml in the project root and edit the paths.
Nothing in the dataset folders is ever written to.
"""

from __future__ import annotations

import os
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT_VARIABLE = "BUCKWHEAT_TWIN_ROOT"
CONFIG_FILE_NAME = "config.toml"


@dataclass(frozen=True)
class Settings:
    project_root: Path
    sensor_root: Path       # folder holding <year>/<month>/<day>/sensor_data.csv
    image_root: Path        # folder the CSV "image" column is relative to
    plant_library: Path     # exported GLB growth states
    app_data: Path          # database and other files the application creates
    blender: Path | None = None   # blender.exe, only for building exact 3D scenario frames
    rendering: str = "auto"       # how the 3D view is drawn, see viewer/rendering.py


def find_project_root() -> Path:
    """The project folder: an override variable; in the packaged application,
    the folder holding BuckwheatTwin.exe; otherwise two levels above src."""
    override = os.environ.get(ROOT_VARIABLE)
    if override:
        return Path(override).resolve()
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def load_settings(project_root: Path | None = None) -> Settings:
    root = (project_root or find_project_root()).resolve()
    blender = None
    rendering = "auto"
    paths = {
        "sensor_root": "dataset/data/data",
        "image_root": "dataset/images",
        "plant_library": "assets/exported",
        "app_data": "app_data",
    }
    config_file = root / CONFIG_FILE_NAME
    if config_file.is_file():
        with config_file.open("rb") as handle:
            document = tomllib.load(handle)
        configured = document.get("paths", {})
        blender = document.get("tools", {}).get("blender")
        rendering = str(document.get("viewer", {}).get("rendering", rendering))
        unknown = set(configured) - set(paths)
        if unknown:
            raise ValueError(f"Unknown entries in {config_file}: {sorted(unknown)}")
        paths.update(configured)

    def resolve(value: str) -> Path:
        path = Path(value)
        return path if path.is_absolute() else root / path

    return Settings(project_root=root, blender=Path(blender) if blender else None,
                    rendering=rendering,
                    **{key: resolve(value) for key, value in paths.items()})
