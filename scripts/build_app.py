"""Build the Windows application folder: build\\BuckwheatTwin\\BuckwheatTwin.exe

    python scripts\\build_app.py                  # the dataset stays where it is
    python scripts\\build_app.py --copy-dataset   # a folder that can go to another PC

What goes into the folder:
  BuckwheatTwin.exe and _internal\\   the application, Python, Qt and PyTorch (CPU), so
                                      "Train and evaluate" trains every model,
                                      the LSTM and GRU networks included
  assets\\exported\\                   copies of the exported 3D plant libraries
  assets\\buckwheat_generator.py,     only for the optional "Build exact 3D frames",
  scripts\\export_plant_states.py      which needs Blender installed
  app_data\\twin.sqlite3               a copy of the application's database (sowing
                                      date, photo measurements, camera labels, forecasts)
  config.toml                         where the packaged application finds the dataset
  .env                                the greenhouse dashboard sign-in, if the project has
                                      one, so live readings connect by itself (anyone
                                      with the folder can read it)
  dataset\\                            only with --copy-dataset

The original dataset, the .blend model and the project's own database are
only read, never changed. Running the build again replaces the folder.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from buckwheat_twin.config import load_settings  # noqa: E402

APP_NAME = "BuckwheatTwin"
LAUNCHER = PROJECT_ROOT / "packaging" / "buckwheat_twin_app.py"
ICON = PROJECT_ROOT / "src" / "buckwheat_twin" / "ui" / "app_icon.ico"
SHORTCUT_NAME = "Buckwheat Digital Twin"
BUILD_ROOT = PROJECT_ROOT / "build"
EXCLUDED = ["torchvision", "pytest", "_pytest", "tkinter", "matplotlib", "IPython",
            "notebook", "bpy"]


def run_pyinstaller() -> Path:
    try:
        import PyInstaller.__main__
    except ImportError:
        raise SystemExit("PyInstaller is not installed. Run:  "
                         "python -m pip install -r requirements-build.txt")
    arguments = [str(LAUNCHER), "--name", APP_NAME, "--noconfirm", "--clean", "--windowed",
                 "--icon", str(ICON),
                 "--paths", str(PROJECT_ROOT / "src"),
                 "--distpath", str(BUILD_ROOT), "--workpath", str(BUILD_ROOT / "work"),
                 "--specpath", str(BUILD_ROOT / "work"),
                 "--collect-data", "buckwheat_twin"]
    for module in EXCLUDED:
        arguments += ["--exclude-module", module]
    PyInstaller.__main__.run(arguments)
    return BUILD_ROOT / APP_NAME


def toml_path(path: Path) -> str:
    return str(path).replace("\\", "/")


def assemble(folder: Path, copy_dataset: bool) -> list[str]:
    settings = load_settings(PROJECT_ROOT)
    notes = []

    shutil.copytree(settings.plant_library, folder / "assets" / "exported",
                    ignore=shutil.ignore_patterns("*.blend1"))
    (folder / "scripts").mkdir()
    shutil.copy2(PROJECT_ROOT / "assets" / "buckwheat_generator.py", folder / "assets")
    shutil.copy2(PROJECT_ROOT / "scripts" / "export_plant_states.py", folder / "scripts")

    database = settings.app_data / "twin.sqlite3"
    (folder / "app_data").mkdir()
    if database.is_file():
        shutil.copy2(database, folder / "app_data" / database.name)
    else:
        notes.append("No database was found, so the packaged application starts without a "
                     "sowing date or photo measurements.")

    if copy_dataset:
        shutil.copytree(settings.sensor_root, folder / "dataset" / "data" / "data")
        if settings.image_root.is_dir():
            shutil.copytree(settings.image_root, folder / "dataset" / "images")
        sensor_root, image_root = "dataset/data/data", "dataset/images"
    else:
        sensor_root, image_root = toml_path(settings.sensor_root), toml_path(settings.image_root)
        notes.append(f"The dataset is read from {settings.sensor_root.parent.parent}. Build with "
                     "--copy-dataset for a folder that works on another computer.")

    credentials = PROJECT_ROOT / ".env"
    if credentials.is_file():
        shutil.copy2(credentials, folder / ".env")
        notes.append("The greenhouse dashboard sign-in (.env) was copied so the packaged "
                     "application connects by itself. Anyone with the folder can read it.")

    lines = ["# Written by scripts/build_app.py. Relative paths are taken from this folder.",
             "[paths]", f'sensor_root = "{sensor_root}"', f'image_root = "{image_root}"',
             'plant_library = "assets/exported"', 'app_data = "app_data"']
    if settings.blender:
        lines += ["", "[tools]", f'blender = "{toml_path(settings.blender)}"']
    lines += ["", "[live]", f'url = "{settings.live_url}"',
              f"interval_seconds = {settings.live_interval:g}"]
    (folder / "config.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return notes


def make_shortcuts(executable: Path) -> list[Path]:
    """Desktop and Start Menu shortcuts to the application, with its icon, so it
    opens like any installed program. Running the build again replaces them."""
    if sys.platform != "win32":
        return []
    import os
    import subprocess

    places = [Path(os.environ["USERPROFILE"]) / "Desktop",
              Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs"]
    made = []
    for folder in places:
        if not folder.is_dir():
            continue
        link = folder / f"{SHORTCUT_NAME}.lnk"
        script = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:LINK); "
                  "$s.TargetPath = $env:TARGET; $s.WorkingDirectory = $env:FOLDER; "
                  "$s.IconLocation = $env:TARGET + ',0'; "
                  "$s.Description = 'Buckwheat greenhouse digital twin'; $s.Save()")
        environment = {**os.environ, "LINK": str(link), "TARGET": str(executable),
                       "FOLDER": str(executable.parent)}
        result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                                env=environment, capture_output=True, text=True)
        if result.returncode == 0 and link.is_file():
            made.append(link)
    return made


def folder_size(folder: Path) -> float:
    return sum(p.stat().st_size for p in folder.rglob("*") if p.is_file()) / 1024 ** 3


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--copy-dataset", action="store_true",
                        help="copy the dataset into the folder so it works on another computer")
    parser.add_argument("--no-shortcuts", action="store_true",
                        help="do not create Desktop and Start Menu shortcuts")
    arguments = parser.parse_args()
    started = time.time()
    folder = run_pyinstaller()
    notes = assemble(folder, arguments.copy_dataset)
    executable = folder / (APP_NAME + (".exe" if sys.platform == "win32" else ""))
    shortcuts = [] if arguments.no_shortcuts or not executable.is_file() else make_shortcuts(executable)
    print()
    print("=== BUILD FINISHED ===")
    print(f"application : {executable}")
    print(f"folder size : {folder_size(folder):.2f} GB")
    print(f"time        : {time.time() - started:.0f} s")
    for link in shortcuts:
        print(f"shortcut    : {link}")
    for note in notes:
        print(f"note        : {note}")
    return 0 if executable.is_file() else 1


if __name__ == "__main__":
    raise SystemExit(main())
