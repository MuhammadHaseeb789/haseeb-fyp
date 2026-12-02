"""Find a way of drawing the 3D view that works on this computer.

    python -m buckwheat_twin check3d            try the rendering modes, report
    python -m buckwheat_twin check3d --apply    ... and save the first one that works
    BuckwheatTwin.exe --check-3d [--apply]      the same in the packaged folder
                                                (the report goes to app_data/app.log)

Each mode is tried in a separate process, because the browser's drawing
settings can only be chosen once per process. A small window opens for a few
seconds per mode. Nothing but config.toml is written, and only with --apply.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from . import rendering

CHILD_FLAG = "--child"
RESULT_PREFIX = "CHECK3D "
WAIT_MS = 30000
ORDER = ["auto", "warp", "software"] if sys.platform == "win32" else ["auto", "software"]


def _child_command(mode: str) -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--check-3d", CHILD_FLAG, mode]
    return [sys.executable, "-m", "buckwheat_twin", "check3d", CHILD_FLAG, mode]


def run_child(mode: str) -> int:
    """Open the 3D page with one rendering mode and print what happened."""
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from ..config import load_settings
    from ..ui.app import prepare_web_engine

    settings = load_settings()
    prepare_web_engine(mode)
    application = QApplication.instance() or QApplication(sys.argv[:1])
    from .bridge import WebBridge

    bridge = WebBridge(settings.plant_library)
    bridge.widget.setWindowTitle(f"Checking the 3D view: {mode}")
    bridge.widget.resize(640, 400)
    bridge.widget.show()
    result = {"mode": mode, "outcome": "no answer", "detail": "", "gpu": "", "webgl": ""}

    def on_message(message: dict) -> None:
        if result["outcome"] != "no answer":
            return                                  # the first answer counts
        if message.get("type") == "ready":
            result.update(outcome="works", webgl=message.get("renderer", ""),
                          gpu=message.get("gpu", ""))
        elif message.get("type") == "error":
            result.update(outcome="failed", detail=message.get("message", ""))
        else:
            return
        QTimer.singleShot(300, application.quit)

    bridge.message.connect(on_message)
    QTimer.singleShot(WAIT_MS, application.quit)
    application.exec()
    bridge.shut_down()
    print(RESULT_PREFIX + json.dumps(result), flush=True)
    return 0


def try_mode(mode: str) -> dict:
    try:
        finished = subprocess.run(_child_command(mode), capture_output=True, text=True,
                                  timeout=WAIT_MS / 1000 + 60)
    except subprocess.TimeoutExpired:
        return {"mode": mode, "outcome": "no answer", "detail": "the check did not finish"}
    for line in finished.stdout.splitlines():
        if line.startswith(RESULT_PREFIX):
            return json.loads(line[len(RESULT_PREFIX):])
    last = (finished.stderr or finished.stdout).strip().splitlines()[-3:]
    return {"mode": mode, "outcome": "failed",
            "detail": f"the check stopped (exit code {finished.returncode}) " + " | ".join(last)}


def save_mode(config_file: Path, mode: str) -> None:
    """Set [viewer] rendering in config.toml, keeping everything else."""
    text = config_file.read_text(encoding="utf-8") if config_file.is_file() else ""
    line = f'rendering = "{mode}"'
    if re.search(r"^rendering\s*=.*$", text, flags=re.M):
        text = re.sub(r"^rendering\s*=.*$", line, text, count=1, flags=re.M)
    elif re.search(r"^\[viewer\][ \t]*$", text, flags=re.M):
        text = re.sub(r"^\[viewer\][ \t]*$", "[viewer]\n" + line, text, count=1, flags=re.M)
    else:
        text = text.rstrip("\n") + ("\n\n" if text else "") + "[viewer]\n" + line + "\n"
    config_file.write_text(text, encoding="utf-8")


def main(arguments: list[str]) -> int:
    if CHILD_FLAG in arguments:
        return run_child(arguments[arguments.index(CHILD_FLAG) + 1])

    from ..config import CONFIG_FILE_NAME, load_settings

    settings = load_settings()
    print(f"3D check: {sys.platform}, current setting rendering = \"{settings.rendering}\"")
    working = None
    for mode in ORDER:
        print(f"  trying {mode} ...", flush=True)
        result = try_mode(mode)
        line = f"  {mode:<9}: {result['outcome']}"
        if result.get("gpu"):
            line += f"  ({result['gpu']})"
        if result.get("detail"):
            line += f"  {result['detail']}"
        print(line, flush=True)
        if result["outcome"] == "works":
            working = mode
            break
    if working is None:
        print("No mode drew the 3D view. Update the graphics driver and try again; everything "
              "except the 3D view works without it.")
        return 1
    if working == settings.rendering or (working == "auto" and settings.rendering == "auto"):
        print(f"The 3D view works with the current setting ({working}).")
        return 0
    config_file = settings.project_root / CONFIG_FILE_NAME
    if "--apply" in arguments:
        save_mode(config_file, working)
        print(f'Saved rendering = "{working}" in {config_file}. Start the application again.')
    else:
        print(f'Use rendering = "{working}". To save it, run the check again with --apply, '
              f"or add to {config_file}:\n[viewer]\nrendering = \"{working}\"")
    return 0
