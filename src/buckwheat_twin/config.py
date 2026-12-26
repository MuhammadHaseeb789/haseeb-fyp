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
LIVE_URL = "https://greenhouse-pi.tail395a1c.ts.net"   # the greenhouse Raspberry Pi dashboard
LIVE_INTERVAL_SECONDS = 5.0


@dataclass(frozen=True)
class Settings:
    project_root: Path
    sensor_root: Path       # folder holding <year>/<month>/<day>/sensor_data.csv
    image_root: Path        # folder the CSV "image" column is relative to
    plant_library: Path     # exported GLB growth states
    app_data: Path          # database and other files the application creates
    blender: Path | None = None   # blender.exe, only for building exact 3D scenario frames
    rendering: str = "auto"       # how the 3D view is drawn, see viewer/rendering.py
    live_url: str = LIVE_URL      # dashboard that serves live readings at /api/sensors
    live_interval: float = LIVE_INTERVAL_SECONDS   # seconds between live readings
    thresholds: tuple = ()        # (sensor key, low, high) ranges to watch on the live dashboard
    animations: bool | None = None   # None follows Windows' animation setting
    scaling: str = "design"       # "design": drawn 1:1 like the design; "windows": Windows' scale
    side_image_root: Path | None = None   # hand-held side photos: <year>/<month>/<day>/<side>.jpeg
    cloud: tuple = ()             # the [cloud] options of config.toml as (name, value) pairs

    @property
    def side_photos(self) -> Path:
        return self.side_image_root or self.image_root.parent / "side angle images"

    @property
    def cloud_folder(self) -> Path:
        """The application's copy of the Pi's folder from the cloud (data/cloud.py)."""
        return self.app_data / "cloud"


def _number(value) -> float | None:
    """A threshold limit; an empty string or false means no limit on that side."""
    return None if value in ("", None, False) else float(value)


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
    live: dict = {}
    thresholds: tuple = ()
    animations = None
    scaling = "design"
    cloud: tuple = ()
    paths = {
        "sensor_root": "dataset/data",
        "image_root": "dataset/images",
        "side_image_root": "dataset/side angle images",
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
        live = document.get("live", {})
        thresholds = tuple((key, _number(limits[0]), _number(limits[1]))
                           for key, limits in document.get("thresholds", {}).items())
        animations = document.get("ui", {}).get("animations")
        scaling = str(document.get("ui", {}).get("scaling", scaling))
        cloud = tuple(sorted(document.get("cloud", {}).items()))
        unknown = set(configured) - set(paths)
        if unknown:
            raise ValueError(f"Unknown entries in {config_file}: {sorted(unknown)}")
        paths.update(configured)

    def resolve(value: str) -> Path:
        path = Path(value)
        return path if path.is_absolute() else root / path

    return Settings(project_root=root, blender=Path(blender) if blender else None,
                    rendering=rendering, live_url=str(live.get("url", LIVE_URL)),
                    live_interval=float(live.get("interval_seconds", LIVE_INTERVAL_SECONDS)),
                    thresholds=thresholds,
                    animations=None if animations is None else bool(animations),
                    scaling=scaling, cloud=cloud,
                    **{key: resolve(value) for key, value in paths.items()})
