"""Draw the application icon: src/buckwheat_twin/ui/app_icon.ico and app_icon.png.

    python scripts\\make_icon.py

A buckwheat plant (stem, two heart-shaped leaves and the white flower cluster)
on the app's green rounded square, over a faint ground line. The large sizes
are drawn from the full design; 16-32 px use a bolder, simpler one so the icon
stays readable in the taskbar and title bar. Needs PySide6 and Pillow, which
the application already uses.
"""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PIL import Image  # noqa: E402
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "src" / "buckwheat_twin" / "ui"
SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)

BACKGROUND = """
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#34d27f"/>
      <stop offset="0.55" stop-color="#169a57"/>
      <stop offset="1" stop-color="#0b5e37"/>
    </linearGradient>
    <linearGradient id="shine" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#ffffff" stop-opacity="0.22"/>
      <stop offset="0.5" stop-color="#ffffff" stop-opacity="0"/>
    </linearGradient>
    <radialGradient id="glow" cx="0.5" cy="0.32" r="0.5">
      <stop offset="0" stop-color="#d9ffe9" stop-opacity="0.35"/>
      <stop offset="1" stop-color="#d9ffe9" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect x="8" y="8" width="240" height="240" rx="58" fill="url(#bg)"/>
  <rect x="8" y="8" width="240" height="240" rx="58" fill="url(#shine)"/>
  <rect x="8" y="8" width="240" height="240" rx="58" fill="url(#glow)"/>
  <rect x="9.5" y="9.5" width="237" height="237" rx="56.5" fill="none" stroke="#ffffff" stroke-opacity="0.18" stroke-width="3"/>
"""

# A heart-shaped (sagittate) buckwheat leaf pointing up, base at the origin.
LEAF = "M0 0 C -30 -6 -44 -34 -34 -54 C -24 -70 -6 -62 0 -50 C 6 -62 24 -70 34 -54 C 44 -34 30 -6 0 0 Z"

FULL = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">{BACKGROUND}
  <ellipse cx="128" cy="210" rx="70" ry="13" fill="none" stroke="#ffffff" stroke-opacity="0.35" stroke-width="5"/>
  <ellipse cx="128" cy="210" rx="38" ry="6" fill="#ffffff" fill-opacity="0.18"/>
  <path d="M128 210 C 126 176 132 146 128 104" fill="none" stroke="#ffffff" stroke-width="10" stroke-linecap="round"/>
  <g transform="translate(127 168) rotate(-62)"><path d="{LEAF}" fill="#ffffff"/></g>
  <g transform="translate(129 140) rotate(58) scale(0.86)"><path d="{LEAF}" fill="#ffffff" fill-opacity="0.92"/></g>
  <path d="M127 168 L 96 152 M129 140 L 156 126" stroke="#169a57" stroke-opacity="0.45" stroke-width="3" stroke-linecap="round"/>
  <g fill="#ffffff">
    <circle cx="128" cy="70" r="15"/>
    <circle cx="104" cy="84" r="13"/>
    <circle cx="152" cy="84" r="13"/>
    <circle cx="114" cy="56" r="11"/>
    <circle cx="142" cy="56" r="11"/>
    <circle cx="128" cy="96" r="11"/>
  </g>
  <g fill="#f9b9cf">
    <circle cx="128" cy="70" r="5"/>
    <circle cx="104" cy="84" r="4.5"/>
    <circle cx="152" cy="84" r="4.5"/>
    <circle cx="114" cy="56" r="4"/>
    <circle cx="142" cy="56" r="4"/>
    <circle cx="128" cy="96" r="4"/>
  </g>
</svg>"""

SMALL = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">{BACKGROUND}
  <path d="M128 222 L 128 116" stroke="#ffffff" stroke-width="22" stroke-linecap="round"/>
  <g transform="translate(126 182) rotate(-60) scale(1.25)"><path d="{LEAF}" fill="#ffffff"/></g>
  <g transform="translate(130 150) rotate(60) scale(1.1)"><path d="{LEAF}" fill="#ffffff"/></g>
  <g fill="#ffffff">
    <circle cx="128" cy="74" r="26"/>
    <circle cx="96" cy="90" r="20"/>
    <circle cx="160" cy="90" r="20"/>
  </g>
  <circle cx="128" cy="74" r="9" fill="#f9b9cf"/>
</svg>"""


def render(svg: str, size: int) -> Image.Image:
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode())).render(painter, QRectF(0, 0, size, size))
    painter.end()
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return Image.open(io.BytesIO(bytes(buffer.data()))).convert("RGBA")


def main() -> int:
    app = QGuiApplication.instance() or QGuiApplication(sys.argv)  # noqa: F841
    frames = [render(SMALL if size <= 32 else FULL, size) for size in SIZES]
    frames[-1].save(OUT / "app_icon.ico", format="ICO", sizes=[(s, s) for s in SIZES],
                    append_images=frames[:-1])
    render(FULL, 512).save(OUT / "app_icon.png")
    print(f"icon written: {OUT / 'app_icon.ico'} and app_icon.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
