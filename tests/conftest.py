"""Shared test helpers.

Everything written here is SYNTHETIC TEST DATA made up for the tests. It is
never used by the application and never mixed with the greenhouse dataset.
"""

from __future__ import annotations

from pathlib import Path

import pytest

HEADER = ("timestamp,soilTemp1,soilTemp2,airTemperature,humidity,"
          "ambientTemperature,objectTemperature,soilMoisture1,soilMoisture2,"
          "co2,nitrogen,phosphorus,potassium,par,image,status")


def synthetic_row(timestamp: str, **changes: str) -> str:
    """One CSV line of made-up readings; keyword arguments replace a field."""
    stamp = timestamp.replace("-", "").replace(":", "").replace(" ", "_")
    fields = {
        "timestamp": timestamp, "soilTemp1": "30.5", "soilTemp2": "30.25",
        "airTemperature": "28.1", "humidity": "80.0", "ambientTemperature": "",
        "objectTemperature": "", "soilMoisture1": "300", "soilMoisture2": "320",
        "co2": "700", "nitrogen": "15", "phosphorus": "21", "potassium": "42",
        "par": "400", "image": f"images/{timestamp[:4]}/{timestamp[5:7]}/"
                               f"{timestamp[8:10]}/img_{stamp}.jpg",
        "status": "OK",
    }
    fields.update(changes)
    return ",".join(fields[name] for name in HEADER.split(","))


@pytest.fixture
def write_day(tmp_path: Path):
    """Returns a function that writes a synthetic sensor_data.csv for a day."""
    def write(day: str, lines: list[str], header: str = HEADER,
              tail: bytes = b"") -> Path:
        year, month, date = day.split("-")
        folder = tmp_path / "data" / year / month / date
        folder.mkdir(parents=True)
        path = folder / "sensor_data.csv"
        path.write_bytes(("\r\n".join([header, *lines]) + "\r\n").encode() + tail)
        return path
    write.root = tmp_path / "data"
    return write


def synthetic_view(seed: int, shade: float = 1.0, noise_seed: int = 0):
    """A made-up 160x90 photo. The same seed gives the same 'camera view';
    shade changes its brightness and noise_seed adds small frame-to-frame noise."""
    import numpy as np
    from PIL import Image

    blocks = np.random.default_rng(seed).integers(40, 220, (9, 16, 3)).astype("float32")
    pixels = np.kron(blocks, np.ones((10, 10, 1), dtype="float32")) * shade
    pixels += np.random.default_rng(1000 + noise_seed).normal(0, 3, pixels.shape)
    return Image.fromarray(pixels.clip(0, 255).astype("uint8"))


def build_photo_dataset(tmp_path, write_day):
    """A synthetic day: six daylight frames from one view, two night frames,
    six daylight frames from another view. Returns the Settings for it."""
    from PIL import Image

    from buckwheat_twin.config import Settings

    lines, images = [], tmp_path / "pictures"
    for index in range(14):
        hour, minute = divmod(index * 5, 60)
        stamp = f"2030-01-01 {10 + hour:02d}:{minute:02d}:00"
        night = index in (6, 7)
        line = synthetic_row(stamp, par="0" if night else "500")
        lines.append(line)
        path = images / line.split(",")[-2]
        path.parent.mkdir(parents=True, exist_ok=True)
        if night:
            Image.new("RGB", (160, 90), (1, 1, 1)).save(path)
        else:
            synthetic_view(1 if index < 6 else 2, noise_seed=index).save(path)
    write_day("2030-01-01", lines)
    return Settings(project_root=tmp_path, sensor_root=write_day.root, image_root=images,
                    plant_library=tmp_path / "library", app_data=tmp_path / "app_data")


def write_plant_library(root, scenario="OPTIMAL", states=3, changes=None):
    """A made-up plant library folder: a manifest plus placeholder model files."""
    import json

    folder = root / scenario.lower()
    folder.mkdir(parents=True)
    (folder / "soil.glb").write_bytes(b"placeholder")
    records = []
    for index in range(states):
        name = f"state_{index:02d}.glb"
        (folder / name).write_bytes(b"placeholder")
        records.append({
            "index": index, "file": name, "simulated_day": index * 10.0,
            "growth_factor": index / max(states - 1, 1), "stage": f"Stage {index}",
            "plants": 30, "tallest_plant_m": 0.05 * (index + 1),
            "environment": {"AIR_TEMPERATURE": 25.0, "SOIL_MOISTURE": 70.0, "SOIL_PH": 6.5},
            "health_mean": 1.0 - 0.3 * index if changes else 1.0,
            "health_state": "HEALTHY", "dead_plants": 0,
            "dominant_stress": "DROUGHT" if changes and index else "NONE"})
    manifest = {"kind": "plant_state_library", "scenario": scenario,
                "stress_onset_day": 19 if changes else None, "scenario_changes": changes or {},
                "provenance": {"note": "synthetic test library"},
                "generator_settings": {"days_to_maturity": 50}, "soil_file": "soil.glb",
                "states": records}
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return folder


def _stand_in_bridge_class():
    from PySide6.QtCore import QObject, Signal
    from PySide6.QtWidgets import QWidget

    class StandInBridge(QObject):
        """Replaces the embedded browser in tests: records what it is asked to draw."""
        message = Signal(dict)

        def __init__(self, library_root, parent=None):
            super().__init__(parent)
            self.widget = QWidget()
            self.shown, self.resets = [], 0
            self.views, self.themes, self.rotating = [], [], False

        def show_state(self, *arguments):
            self.shown.append(arguments)

        def reset_view(self):
            self.resets += 1

        def set_view(self, name):
            self.views.append(name)

        def set_auto_rotate(self, on):
            self.rotating = on

        def set_theme(self, *arguments):
            self.themes.append(arguments)

    return StandInBridge


try:
    StandInBridge = _stand_in_bridge_class()
except ImportError:                 # PySide6 not installed: interface tests are skipped
    StandInBridge = None


# ---- ending the test run ------------------------------------------------------
# The desktop application closes cleanly. The test run, however, leaves dozens
# of half-used windows behind, and on Linux PySide's own clean-up at interpreter
# exit can then crash AFTER every result has been reported. There, once pytest
# has printed its summary, the process ends directly with pytest's own exit
# status. Windows does not need this (ending the process directly there makes Qt
# print thread warnings instead), so it exits normally.

_exit_status: int | None = None


def pytest_sessionfinish(session, exitstatus):
    global _exit_status
    _exit_status = int(exitstatus)


@pytest.hookimpl(trylast=True)
def pytest_unconfigure(config):
    import os
    import sys

    if (_exit_status is not None and sys.platform.startswith("linux")
            and "PySide6.QtWidgets" in sys.modules):
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(_exit_status)
