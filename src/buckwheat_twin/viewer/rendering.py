"""How the embedded browser draws the 3D view.

  auto      the computer's graphics card, as Chromium chooses (the default)
  warp      Windows' built-in software renderer (Direct3D WARP)
  software  Chromium's own software renderer (SwiftShader)

The two software modes are slower but work where the graphics driver is old,
blocked by Chromium, or missing (for example over Remote Desktop or in a
virtual machine). The mode is set in config.toml:

    [viewer]
    rendering = "warp"

and must be applied before the application object is created.
"""

from __future__ import annotations

import os

FLAGS_VARIABLE = "QTWEBENGINE_CHROMIUM_FLAGS"
MODES = {
    "auto": "",
    "warp": "--use-angle=d3d11-warp --ignore-gpu-blocklist",
    "software": "--use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader "
                "--ignore-gpu-blocklist",
}


def apply(mode: str) -> None:
    """Add the browser flags for a mode to any flags already set."""
    if mode not in MODES:
        raise ValueError(f"Unknown 3D rendering mode {mode!r}; use one of {', '.join(MODES)}")
    flags = MODES[mode]
    if flags:
        existing = os.environ.get(FLAGS_VARIABLE, "")
        os.environ[FLAGS_VARIABLE] = f"{existing} {flags}".strip()
