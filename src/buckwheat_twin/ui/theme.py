"""The design system: colour tokens for a light and a dark theme, the Qt style
sheet built from them, fonts, and chart styling.

The token values are those of the design reference (ui-redesign/reference-html/
style.css). Qt has no CSS variables, so the equivalent is used: the tokens live
in a Palette per theme, the whole style sheet is regenerated from the current
Palette when the theme changes, and the main window carries a "data-theme"
property. Tints that the reference makes with color-mix() are computed here.

Pages read the current values through current() (or the module-level names
below, kept for older code) and connect to notifier().changed to redraw.
Charts registered with style_plot() are restyled automatically. Blue is a data
colour only, never an interface accent. Status colours always come with a word.
"""

from __future__ import annotations

import tempfile
import weakref
from dataclasses import dataclass
from pathlib import Path

import pyqtgraph as pg
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette

LIGHT, DARK = "light", "dark"
THEME_KEY = "ui_theme"            # where the choice is kept in the application database
FONT_FAMILY = "Inter"
FALLBACK_FAMILY = "Segoe UI"
FONT_FOLDER = Path(__file__).with_name("fonts")


@dataclass(frozen=True)
class Palette:
    name: str
    bg: str
    bg_glow: str
    side: str
    card_top: str          # cards: a gradient from card_top to card_bottom
    card_bottom: str
    card: str              # solid card colour, for mixing tints
    sunk: str              # inset areas inside cards
    input: str
    line: str
    line2: str
    tx: str
    tx2: str
    mu: str
    mu2: str
    accent: str
    accent2: str
    accent_deep: str
    on_accent: str
    blue: str
    blue2: str
    cyan: str
    teal: str
    green: str
    emerald: str
    amber: str
    yellow: str
    red: str
    violet: str
    orange: str
    slate: str
    grid: str
    axis: str
    active: str
    active_tx: str
    active_bd: str
    seg_on: str
    seg_on_tx: str
    hover: str
    tip: str
    scene_center: str      # 3D view: a radial gradient from centre to edge
    scene_edge: str
    shadow: bool           # cards get a soft drop shadow (light theme)

    # ---- names used by older code ------------------------------------------------
    @property
    def ink(self) -> str: return self.tx
    @property
    def secondary(self) -> str: return self.mu
    @property
    def muted(self) -> str: return self.mu2
    @property
    def surface(self) -> str: return self.card
    @property
    def raised(self) -> str: return self.sunk
    @property
    def hairline(self) -> str: return _solid(self.line, self.card)
    @property
    def brand(self) -> str: return self.accent
    @property
    def brand_soft(self) -> str: return self.active
    @property
    def brand_text(self) -> str: return self.active_tx
    @property
    def on_brand(self) -> str: return self.on_accent
    @property
    def good(self) -> str: return self.green
    @property
    def warning(self) -> str: return self.amber
    @property
    def critical(self) -> str: return self.red
    @property
    def good_text(self) -> str: return self.green
    @property
    def warning_text(self) -> str: return self.amber
    @property
    def critical_text(self) -> str: return self.red
    @property
    def reference(self) -> str: return self.slate
    @property
    def series(self) -> tuple[str, str, str]: return (self.blue, self.orange, self.emerald)
    @property
    def gap_fill(self) -> tuple[int, int, int, int]:
        c = QColor(self.mu2)
        return (c.red(), c.green(), c.blue(), 33)


def _solid(value: str, under: str) -> str:
    """A possibly translucent token flattened over a background, as #rrggbb."""
    c, base = qcolor(value), qcolor(under)
    a = c.alphaF()
    return QColor(round(c.red() * a + base.red() * (1 - a)), round(c.green() * a + base.green() * (1 - a)),
                  round(c.blue() * a + base.blue() * (1 - a))).name()


PALETTES = {
    # Soft UI: surfaces share the page colour and stand out by light from the
    # top left and shade to the bottom right (two soft shadows, see widgets.Card);
    # panels float above the page with space around them. Colours are muted:
    # a calm slate-teal accent instead of neon green.
    DARK: Palette(
        name=DARK, bg="#1d2229", bg_glow="rgba(111,179,191,.05)", side="#222830",
        card_top="#262c35", card_bottom="#20252d", card="#232931",
        sunk="#1a1e24", input="#1b2026", line="rgba(255,255,255,.05)",
        line2="rgba(255,255,255,.09)", tx="#e4e9ef", tx2="#c3cbd5", mu="#8f9aa8", mu2="#677282",
        accent="#6fb3bf", accent2="#8cc7d1", accent_deep="#4f939f", on_accent="#0f1a1d",
        blue="#7b9fd9", blue2="#93b2e6", cyan="#6cc0cf", teal="#66b5a8", green="#74b98f",
        emerald="#5fae94", amber="#d9a55b", yellow="#d4bb5e", red="#e07a72", violet="#a99ae0",
        orange="#e0915e", slate="#94a3b8", grid="rgba(255,255,255,.05)", axis="#7a8695",
        active="#1a1e24", active_tx="#8cc7d1", active_bd="rgba(111,179,191,.30)",
        seg_on="#2b323c", seg_on_tx="#e4e9ef", hover="rgba(255,255,255,.035)", tip="#2a313a",
        scene_center="#2a313a", scene_edge="#1a1e24", shadow=True),
    LIGHT: Palette(
        name=LIGHT, bg="#e7ecf2", bg_glow="rgba(58,125,140,.05)", side="#e7ecf2",
        card_top="#edf1f6", card_bottom="#e3e8ef", card="#e8edf3", sunk="#dde3ea",
        input="#e1e6ed", line="rgba(255,255,255,.75)", line2="rgba(163,177,198,.45)",
        tx="#1f2a37", tx2="#334155", mu="#64748b", mu2="#8a97a8", accent="#3a7d8c",
        accent2="#2f6f7d", accent_deep="#285f6b", on_accent="#ffffff", blue="#4a74c9",
        blue2="#3b63b3", cyan="#3a8fa3", teal="#3d8f84", green="#3f9a6b", emerald="#2f8a72",
        amber="#c98a2b", yellow="#b59a2a", red="#c8554f", violet="#7a68c8", orange="#cf7440",
        slate="#64748b", grid="rgba(100,116,139,.13)", axis="#7b8796",
        active="#dde3ea", active_tx="#285f6b", active_bd="rgba(58,125,140,.28)", seg_on="#f2f5f9",
        seg_on_tx="#1f2a37", hover="rgba(255,255,255,.45)", tip="#f2f5f9", scene_center="#f2f5f9",
        scene_edge="#dce3eb", shadow=True),
}

# Each metric keeps one colour on every page (a token name of the Palette).
METRIC_COLOUR = {
    "airTemperature": "teal", "air_temp": "teal",
    "humidity": "blue",
    "co2": "cyan",
    "par": "amber",
    "soilTemp1": "emerald", "soilTemp2": "emerald", "soil_temp_1": "emerald", "soil_temp_2": "emerald",
    "soilMoisture1": "blue2", "soilMoisture2": "blue2",
    "soil_moisture_1": "blue2", "soil_moisture_2": "blue2",
    "nitrogen": "green", "phosphorus": "amber", "potassium": "yellow",
    "ph": "violet", "ec": "cyan",
}
METRIC_ICON = {
    "airTemperature": "thermo", "air_temp": "thermo", "humidity": "drop", "co2": "cloud",
    "par": "sun", "soilTemp1": "thermo", "soilTemp2": "thermo", "soil_temp_1": "thermo",
    "soil_temp_2": "thermo", "soilMoisture1": "drop", "soilMoisture2": "drop",
    "soil_moisture_1": "drop", "soil_moisture_2": "drop",
    "nitrogen": "N", "phosphorus": "P", "potassium": "K",
    "ph": "pH", "ec": "EC",
}

_current: Palette = PALETTES[DARK]

# Current values under older names, so older code can read theme.INK and so on.
PAGE = SURFACE = INK = SECONDARY = MUTED = HAIRLINE = GRID = AXIS = ACCENT = ""
REFERENCE = BRAND = ""
SERIES: tuple = ()
GAP_FILL: tuple = ()
STYLE_SHEET = ""


class _Notifier(QObject):
    changed = Signal(str)       # the new theme's name


_notifier: _Notifier | None = None
_plots: "weakref.WeakSet" = weakref.WeakSet()


def notifier() -> _Notifier:
    global _notifier
    if _notifier is None:
        _notifier = _Notifier()
    return _notifier


def current() -> Palette:
    return _current


def is_dark() -> bool:
    return _current.name == DARK


def colour(name_or_value: str) -> str:
    """A token name (\"teal\") or a colour value, as a colour value."""
    return getattr(_current, name_or_value, name_or_value)


def metric_colour(key: str) -> str:
    return getattr(_current, METRIC_COLOUR.get(key, "blue"))


# ---- colour arithmetic (what the reference does with color-mix) ----------------------

def qcolor(value: str) -> QColor:
    """A QColor from #hex or rgba(r,g,b,a) with a 0–1 alpha."""
    value = value.strip()
    if value.startswith("rgba"):
        r, g, b, a = (part.strip() for part in value[value.index("(") + 1:-1].split(","))
        result = QColor(int(r), int(g), int(b))
        result.setAlphaF(float(a))
        return result
    return QColor(value)


def rgba(value: str, alpha: float) -> str:
    c = qcolor(value)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {alpha:.3f})"


def qss(value: str) -> str:
    """A colour as Qt style sheets read it (alpha 0–255)."""
    c = qcolor(value)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {c.alpha()})"


def mix(first: str, second: str, share: float) -> str:
    """share of first over second, as a solid colour."""
    a, b = qcolor(first), qcolor(second)
    channel = lambda x, y: round(x * share + y * (1 - share))
    return QColor(channel(a.red(), b.red()), channel(a.green(), b.green()),
                  channel(a.blue(), b.blue())).name()


def tint(value: str, share: float) -> str:
    """color-mix(c share%, transparent): the colour at that opacity."""
    return rgba(value, share)


# ---- the style sheet ---------------------------------------------------------------

def _control_images(p: Palette) -> dict[str, str]:
    """Small SVG images the style sheet needs (check mark, arrows), in the theme's
    colours. Written once per theme to a temporary folder."""
    folder = Path(tempfile.gettempdir()) / "buckwheat_twin_style" / p.name
    folder.mkdir(parents=True, exist_ok=True)
    shapes = {
        "check": (p.on_accent, '<path d="m5 12 5 5 9-10"/>', 3.5),
        "up": (p.mu, '<path d="m6 15 6-6 6 6"/>', 2.2),
        "down": (p.mu, '<path d="m6 9 6 6 6-6"/>', 2.2),
    }
    paths = {}
    for name, (fill, body, width) in shapes.items():
        path = folder / f"{name}.svg"
        text = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
                f'stroke="{fill}" stroke-width="{width}" stroke-linecap="round" '
                f'stroke-linejoin="round">{body}</svg>')
        try:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                path.write_text(text, encoding="utf-8")
        except OSError:
            pass
        paths[name] = path.as_posix()
    return paths


def _chip_rules(p: Palette) -> str:
    """Chips: the colour's text on a 14% tint with a 32% border (fully rounded)."""
    kinds = {"Observed": p.green, "Live": p.green, "Simulated": p.orange, "Predicted": p.blue2,
             "Manual": p.violet, "Good": p.green, "Warning": p.amber, "Critical": p.red,
             "Neutral": p.slate, "Info": p.blue2, "Accent": p.accent2}
    rules = []
    for kind, c in kinds.items():
        rules.append(f"#chip{kind}, #status{kind} {{ color: {c}; background: {tint(c, .12)}; "
                     f"border: 1px solid {tint(c, .22)}; border-radius: 11px; padding: 3px 10px; "
                     f"font-size: 12px; font-weight: 600; }}")
    return "\n".join(rules)


def _banner_rules(p: Palette) -> str:
    kinds = {"banner": p.accent, "bannerWarning": p.amber, "bannerCritical": p.red,
             "bannerInfo": p.accent}
    return "\n".join(f"#{name} {{ background: {mix(c, p.card, .08)}; border: 1px solid "
                     f"{tint(c, .25)}; border-radius: 18px; }}" for name, c in kinds.items())


def build_style_sheet(p: Palette) -> str:
    image = _control_images(p)
    card = (f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {qss(p.card_top)}, "
            f"stop:1 {qss(p.card_bottom)})")
    page = (f"qradialgradient(cx:0.15, cy:-0.2, radius:1.1, fx:0.15, fy:-0.2, "
            f"stop:0 {mix('#ffffff' if p.name == LIGHT else '#3a4452', p.bg, .35)}, stop:1 {p.bg})")
    raised = (f"qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {qss(p.card_top)}, "
              f"stop:1 {qss(p.card_bottom)})")
    pressed = (f"qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {mix(p.sunk, '#000000', .97)}, "
               f"stop:1 {mix(p.card, p.sunk, .5)})")
    edge_light = "rgba(255, 255, 255, 190)" if p.name == LIGHT else "rgba(255, 255, 255, 14)"
    edge_dark = "rgba(163, 177, 198, 90)" if p.name == LIGHT else "rgba(0, 0, 0, 90)"
    line, line2 = qss(p.line), qss(p.line2)
    return f"""
QWidget {{ font-family: "{FONT_FAMILY}", "{FALLBACK_FAMILY}"; font-size: 14px; color: {p.tx}; }}
QMainWindow, QStackedWidget {{ background: {p.bg}; }}
#content {{ background: {page}; }}
#page, #pageBody {{ background: transparent; }}
QDialog {{ background: {p.card}; }}
QToolTip {{ background: {p.tip}; color: {p.tx}; border: 1px solid {line2}; padding: 6px 8px; border-radius: 8px; }}

/* sidebar */
#sidebarHost {{ background: transparent; }}
#sidebar {{ background: {raised}; border: 1px solid {line}; border-radius: 26px; }}
#brandName {{ font-size: 17px; font-weight: 700; }}
#brandNote {{ color: {p.mu}; font-size: 12px; }}
#navSection {{ color: {p.mu2}; font-size: 11px; font-weight: 600; letter-spacing: 1px; padding: 16px 12px 8px 12px; }}
QPushButton#nav {{ background: transparent; border: 1px solid transparent; border-radius: 14px; text-align: left;
    padding: 10px 12px; margin: 2px 0; font-size: 14px; font-weight: 500; color: {p.tx2}; }}
QPushButton#nav:hover {{ background: {qss(p.hover)}; }}
QPushButton#nav:checked {{ background: {pressed}; color: {p.active_tx}; border-top: 1px solid {edge_dark};
    border-left: 1px solid {edge_dark}; border-bottom: 1px solid {edge_light}; border-right: 1px solid {edge_light};
    font-weight: 600; }}
#sideCard {{ background: {pressed}; border: 1px solid {line}; border-radius: 18px; }}
#sideCardTitle {{ font-size: 13px; font-weight: 700; }}
#sideCardNote {{ color: {p.mu}; font-size: 12px; }}
#sideFoot {{ color: {p.mu2}; font-size: 12px; padding: 12px 6px 0 6px; }}

/* top bar */
#topBar {{ background: transparent; border: none; }}
#topPanel {{ background: {raised}; border: 1px solid {line}; border-radius: 22px; }}
#crumb {{ color: {p.mu}; font-size: 14px; }}
#pill {{ background: {pressed}; border: 1px solid {line}; border-radius: 17px; }}
#pillQuiet {{ background: {pressed}; border: 1px solid {line}; border-radius: 17px; }}
#pillText {{ font-size: 13px; color: {p.tx2}; }}
#seg {{ background: {pressed}; border: 1px solid {line}; border-radius: 14px; }}
QPushButton#segButton {{ background: transparent; border: none; border-radius: 10px; padding: 6px 12px;
    font-size: 13px; font-weight: 500; color: {p.mu}; }}
QPushButton#segButton:hover {{ color: {p.tx}; }}
QPushButton#segButton:checked {{ background: {raised}; color: {p.seg_on_tx}; font-weight: 600;
    border-top: 1px solid {edge_light}; border-left: 1px solid {edge_light}; border-bottom: 1px solid {edge_dark};
    border-right: 1px solid {edge_dark}; }}

/* page structure */
#pageTitle {{ font-size: 24px; font-weight: 700; }}
#pageNote {{ color: {p.mu}; font-size: 14px; }}
#cardTitle {{ font-size: 15px; font-weight: 600; }}
#cardTitleNote {{ color: {p.mu}; font-size: 13px; font-weight: 500; }}
#sectionTitle {{ font-size: 15px; font-weight: 700; }}
#card {{ background: {raised}; border: 1px solid {line}; border-radius: 20px; }}
#cardSelected {{ background: {raised}; border: 2px solid {p.accent}; border-radius: 20px; }}
#inset {{ background: {pressed}; border-top: 1px solid {edge_dark}; border-left: 1px solid {edge_dark};
    border-bottom: 1px solid {edge_light}; border-right: 1px solid {edge_light}; border-radius: 14px; }}
#glass {{ background: {tint(p.card, .72)}; border: 1px solid {line}; border-radius: 18px; }}
#chartScroll, #chartHolder {{ background: transparent; }}
#metricLabel {{ color: {p.mu}; font-size: 13px; font-weight: 500; }}
#metricValue {{ font-size: 30px; font-weight: 700; }}
#metricValueMuted {{ font-size: 30px; font-weight: 700; color: {p.mu}; }}
#metricUnit {{ color: {p.mu}; font-size: 15px; font-weight: 500; }}
#heroValue {{ font-size: 40px; font-weight: 800; }}
#bigValue {{ font-size: 28px; font-weight: 800; }}
#kpiValue {{ font-size: 24px; font-weight: 700; }}
#tileValue {{ font-size: 15px; font-weight: 700; }}
#tileName {{ color: {p.mu}; font-size: 11px; }}
#tileLabel, #caption {{ color: {p.mu}; font-size: 12px; }}
#muted {{ color: {p.mu}; font-size: 13px; }}
#faint {{ color: {p.mu2}; font-size: 12px; }}
#strong {{ font-weight: 600; }}
#readoutValue {{ font-weight: 600; }}
#link {{ color: {p.accent2}; font-weight: 600; font-size: 13px; }}
#viewBar {{ border: none; border-bottom: 1px solid {line}; background: transparent; }}
#statesStrip {{ border: none; border-top: 1px solid {line}; background: transparent; }}
#emptyState {{ color: {p.mu}; background: {p.sunk}; border: 1px dashed {line2}; border-radius: 14px; padding: 18px; }}
#rule {{ color: {p.mu2}; font-size: 12px; border-top: 1px dashed {line2}; padding-top: 8px; }}
#photo {{ background: #0a0d0b; color: #cfd6cc; border-radius: 12px; border: 1px solid {line}; }}
#photoChip {{ color: #ffffff; background: rgba(0, 0, 0, 140); border: 1px solid rgba(255, 255, 255, 51);
    border-radius: 11px; padding: 3px 10px; font-size: 12px; font-weight: 600; }}
#chip {{ color: {p.mu}; background: {tint(p.slate, .14)}; border: 1px solid {tint(p.slate, .32)};
    border-radius: 11px; padding: 3px 10px; font-size: 12px; font-weight: 600; }}
{_chip_rules(p)}
{_banner_rules(p)}
#bannerIcon {{ border-radius: 10px; }}

/* controls */
QPushButton {{ background: {raised}; border-top: 1px solid {edge_light}; border-left: 1px solid {edge_light};
    border-bottom: 1px solid {edge_dark}; border-right: 1px solid {edge_dark}; border-radius: 12px; padding: 9px 16px;
    font-size: 13px; font-weight: 600; color: {p.tx2}; }}
QPushButton:hover {{ color: {p.accent2}; }}
QPushButton:pressed {{ background: {pressed}; border-top: 1px solid {edge_dark}; border-left: 1px solid {edge_dark};
    border-bottom: 1px solid {edge_light}; border-right: 1px solid {edge_light}; }}
QPushButton:checked {{ background: {pressed}; color: {p.active_tx}; border-top: 1px solid {edge_dark};
    border-left: 1px solid {edge_dark}; border-bottom: 1px solid {edge_light}; border-right: 1px solid {edge_light}; }}
QPushButton:disabled {{ color: {p.mu2}; background: {p.sunk}; }}
QPushButton#primary {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {p.accent}, stop:1 {p.accent_deep});
    border: 1px solid {p.accent_deep}; color: {p.on_accent}; }}
QPushButton#primary:hover {{ background: {p.accent}; color: {p.on_accent}; }}
QPushButton#primary:disabled {{ background: {p.sunk}; border-color: {line}; color: {p.mu2}; }}
QPushButton#ghost {{ background: transparent; border: 1px solid transparent; color: {p.mu}; padding: 6px 10px; }}
QPushButton#ghost:hover {{ background: {qss(p.hover)}; color: {p.tx}; }}
QPushButton#ghost:checked {{ background: {p.seg_on}; color: {p.seg_on_tx}; }}
QPushButton#link {{ background: transparent; border: none; color: {p.accent2}; padding: 2px 0; text-align: left;
    font-weight: 600; font-size: 13px; }}
QPushButton#link:hover {{ text-decoration: underline; }}
QPushButton#toggleChip {{ border-radius: 15px; padding: 6px 12px; font-size: 13px; color: {p.mu};
    background: transparent; border: 1px solid {line2}; }}
QPushButton#toggleChip:checked {{ color: {p.accent2}; background: {tint(p.accent2, .14)};
    border: 1px solid {tint(p.accent2, .32)}; font-weight: 600; }}
QPushButton#frameChip {{ background: {p.sunk}; border: 1px solid {line}; border-radius: 10px; padding: 6px 4px;
    font-size: 12px; font-weight: 500; color: {p.mu}; min-width: 44px; }}
QPushButton#frameChip:checked {{ background: {p.active}; border: 1.5px solid {p.accent}; color: {p.active_tx}; font-weight: 700; }}
QPushButton#floating {{ background: {p.card}; border: none; border-radius: 8px; padding: 7px; }}
QPushButton#floating:hover {{ background: {qss(p.hover)}; }}
#floatingBar {{ background: {p.card}; border: 1px solid {line}; border-radius: 10px; }}
QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox, QDateEdit {{ background: {pressed};
    border-top: 1px solid {edge_dark}; border-left: 1px solid {edge_dark}; border-bottom: 1px solid {edge_light};
    border-right: 1px solid {edge_light}; border-radius: 12px; padding: 7px 12px; min-height: 20px; font-size: 13px;
    selection-background-color: {p.active}; selection-color: {p.tx}; }}
QComboBox:hover, QLineEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover, QDateEdit:hover {{ border-color: {p.accent}; }}
QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus {{ border-color: {p.accent}; }}
QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QDateEdit:disabled {{ color: {p.mu2}; background: {p.sunk}; }}
QComboBox QAbstractItemView {{ background: {p.card}; border: 1px solid {line2}; padding: 4px;
    selection-background-color: {p.active}; selection-color: {p.active_tx}; outline: none; }}
QCheckBox {{ spacing: 9px; font-size: 13px; font-weight: 500; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1.5px solid {line2}; border-radius: 5px; background: {p.input}; }}
QCheckBox::indicator:hover {{ border-color: {p.accent}; }}
QCheckBox::indicator:checked {{ background: {p.accent}; border-color: {p.accent}; image: url({image["check"]}); }}
QCheckBox::indicator:disabled {{ background: {p.sunk}; border-color: {line}; }}
QSpinBox, QDoubleSpinBox {{ padding-right: 24px; }}
QAbstractSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right; width: 22px;
    border: none; background: transparent; margin-top: 3px; margin-right: 3px; }}
QAbstractSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: bottom right; width: 22px;
    border: none; background: transparent; margin-bottom: 3px; margin-right: 3px; }}
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover {{ background: {qss(p.hover)}; border-radius: 5px; }}
QAbstractSpinBox::up-arrow {{ image: url({image["up"]}); width: 10px; height: 10px; }}
QAbstractSpinBox::down-arrow {{ image: url({image["down"]}); width: 10px; height: 10px; }}
QAbstractSpinBox::up-arrow:disabled, QAbstractSpinBox::down-arrow:disabled {{ image: none; }}
QComboBox::drop-down, QDateEdit::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right;
    width: 28px; border: none; }}
QComboBox::down-arrow, QDateEdit::down-arrow {{ image: url({image["down"]}); width: 12px; height: 12px; }}
QComboBox {{ padding-right: 28px; }}
QTableView {{ background: transparent; border: none; gridline-color: transparent; font-size: 13px;
    selection-background-color: {p.active}; selection-color: {p.tx}; alternate-background-color: {p.sunk}; outline: none; }}
QTableView::item {{ border-bottom: 1px solid {line}; padding: 6px 10px; color: {p.tx2}; }}
QTableView::item:selected {{ background: {p.active}; color: {p.tx}; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{ background: transparent; color: {p.mu}; border: none; border-bottom: 1px solid {line};
    padding: 8px 10px; font-weight: 500; font-size: 12px; }}
QTableCornerButton::section {{ background: transparent; border: none; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ padding: 10px 16px; border: none; border-bottom: 2px solid transparent; color: {p.mu};
    background: transparent; font-weight: 500; margin-right: 6px; }}
QTabBar::tab:hover {{ color: {p.tx}; }}
QTabBar::tab:selected {{ border-bottom: 2px solid {p.accent}; color: {p.tx}; font-weight: 600; }}
QTabWidget::pane {{ border: none; border-top: 1px solid {line}; background: transparent; }}
QTabWidget > QWidget {{ background: transparent; }}
QSlider::groove:horizontal {{ height: 8px; background: {pressed}; border-radius: 4px;
    border-top: 1px solid {edge_dark}; border-bottom: 1px solid {edge_light}; }}
QSlider::sub-page:horizontal {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {p.accent_deep},
    stop:1 {p.accent}); border-radius: 4px; }}
QSlider::handle:horizontal {{ width: 18px; height: 18px; margin: -6px 0; border-radius: 10px; background: {raised};
    border-top: 1px solid {edge_light}; border-left: 1px solid {edge_light}; border-bottom: 1px solid {edge_dark};
    border-right: 1px solid {edge_dark}; }}
QSlider::handle:horizontal:disabled {{ border-color: {p.mu2}; }}
QSplitter::handle {{ background: transparent; }}
QSplitter::handle:horizontal {{ width: 16px; }}
QProgressBar {{ border: none; border-radius: 3px; text-align: center; background: {pressed};
    max-height: 6px; color: transparent; }}
QProgressBar::chunk {{ background: {p.accent}; border-radius: 3px; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {line2}; border-radius: 3px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {p.mu2}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {line2}; border-radius: 3px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QMenu {{ background: {p.card}; border: 1px solid {line2}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {p.active}; color: {p.active_tx}; }}
QCalendarWidget QWidget {{ alternate-background-color: {p.sunk}; background: {p.card}; }}
QCalendarWidget QToolButton {{ color: {p.tx}; background: transparent; padding: 4px; }}
QCalendarWidget #qt_calendar_navigationbar {{ background: {p.sunk}; }}
"""


def qt_palette(p: Palette) -> QPalette:
    """The palette for Qt's own drawing (calendars, combo lists, focus)."""
    palette = QPalette()
    roles = {
        QPalette.ColorRole.Window: p.bg, QPalette.ColorRole.WindowText: p.tx,
        QPalette.ColorRole.Base: p.input, QPalette.ColorRole.AlternateBase: p.sunk,
        QPalette.ColorRole.Text: p.tx, QPalette.ColorRole.Button: p.card,
        QPalette.ColorRole.ButtonText: p.tx, QPalette.ColorRole.Highlight: p.accent,
        QPalette.ColorRole.HighlightedText: p.on_accent, QPalette.ColorRole.ToolTipBase: p.tip,
        QPalette.ColorRole.ToolTipText: p.tx, QPalette.ColorRole.PlaceholderText: p.mu2,
        QPalette.ColorRole.Link: p.accent2, QPalette.ColorRole.Mid: p.axis,
        QPalette.ColorRole.Light: p.sunk, QPalette.ColorRole.Dark: p.axis,
        QPalette.ColorRole.Shadow: p.mu2, QPalette.ColorRole.BrightText: p.red,
    }
    for role, value in roles.items():
        palette.setColor(role, qcolor(value))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText,
                 QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, qcolor(p.mu2))
    return palette


def _publish(p: Palette) -> None:
    """Copy the palette into the module names older code reads."""
    global _current, PAGE, SURFACE, INK, SECONDARY, MUTED, HAIRLINE, GRID, AXIS, ACCENT
    global REFERENCE, BRAND, SERIES, GAP_FILL, STYLE_SHEET
    _current = p
    PAGE, SURFACE, INK, SECONDARY, MUTED = p.bg, p.card, p.tx, p.mu, p.mu2
    HAIRLINE, GRID, AXIS, ACCENT = p.hairline, _solid(p.grid, p.card), p.axis, p.tx
    REFERENCE, BRAND, SERIES, GAP_FILL = p.slate, p.accent, p.series, p.gap_fill
    STYLE_SHEET = build_style_sheet(p)


_publish(PALETTES[DARK])


# ---- fonts -------------------------------------------------------------------------

def load_fonts() -> str:
    """Load the bundled Inter font. Returns the family to use (Segoe UI if it fails)."""
    loaded = False
    for path in sorted(FONT_FOLDER.glob("Inter-*.ttf")):
        if QFontDatabase.addApplicationFont(str(path)) >= 0:
            loaded = True
    return FONT_FAMILY if loaded and FONT_FAMILY in QFontDatabase.families() else FALLBACK_FAMILY


def application_font(family: str) -> QFont:
    """The base font: 14 px with tabular figures, so numbers line up."""
    font = QFont(family)
    font.setPixelSize(14)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    try:
        font.setFeature(QFont.Tag("tnum"), 1)
    except (AttributeError, TypeError):
        pass
    return font


# ---- charts --------------------------------------------------------------------------

def configure_charts() -> None:
    pg.setConfigOptions(antialias=True, background=None, foreground=qcolor(_current.axis))


def style_plot(plot: pg.PlotWidget, left_width: int | None = 44) -> pg.PlotWidget:
    """Give a chart the theme's axes and grid on a transparent background (the card
    shows through); it follows theme changes."""
    plot.setMenuEnabled(False)
    plot.hideButtons()
    item = plot.getPlotItem()
    if left_width is not None:
        item.getAxis("left").setWidth(left_width)
    for name in ("left", "bottom"):
        axis = item.getAxis(name)
        font = QFont(FONT_FAMILY)
        font.setPixelSize(11)
        axis.setTickFont(font)
        axis.setStyle(tickLength=0, tickTextOffset=8)
    _plots.add(plot)
    _restyle(plot)
    return plot


def _restyle(plot: pg.PlotWidget) -> None:
    p = _current
    plot.setBackground(None)
    plot.setStyleSheet("background: transparent; border: none;")
    item = plot.getPlotItem()
    for name in ("left", "bottom"):
        axis = item.getAxis(name)
        axis.setPen(pg.mkPen(qcolor(p.grid)))
        axis.setTextPen(pg.mkPen(qcolor(p.axis)))
    if item.ctrl.yGridCheck.isChecked() or item.ctrl.xGridCheck.isChecked():
        # pyqtgraph draws gridlines in the axis colour at the alpha given here
        item.showGrid(x=item.ctrl.xGridCheck.isChecked(), y=item.ctrl.yGridCheck.isChecked(),
                      alpha=qcolor(p.grid).alphaF())


def legend_html(keys: list[tuple[str, str]]) -> str:
    """Short coloured line keys followed by names in muted text (never in the series colour)."""
    return "".join(f'&nbsp;&nbsp;&nbsp;<span style="color:{qcolor(c).name()}">&#9644;</span> '
                   f'<span style="font-weight:500;font-size:12px;color:{_current.mu}">{name}</span>'
                   for name, c in keys)


def quiet(text: str) -> str:
    """Supporting text inside a rich-text title."""
    return f'<span style="font-weight:500;font-size:13px;color:{_current.mu}">{text}</span>'


# ---- switching ---------------------------------------------------------------------

def apply(application, name: str) -> None:
    """Switch the whole application to a theme without restarting."""
    p = PALETTES.get(name, PALETTES[DARK])
    _publish(p)
    configure_charts()
    if application is not None:
        try:
            application.styleHints().setColorScheme(
                Qt.ColorScheme.Dark if p.name == DARK else Qt.ColorScheme.Light)
        except AttributeError:
            pass
        application.setPalette(qt_palette(p))
        application.setStyleSheet(STYLE_SHEET)
    for plot in list(_plots):
        try:
            _restyle(plot)
        except RuntimeError:          # the chart's window has been closed
            pass
    notifier().changed.emit(p.name)


def system_theme(application) -> str:
    try:
        scheme = application.styleHints().colorScheme()
        return LIGHT if scheme == Qt.ColorScheme.Light else DARK
    except AttributeError:
        return DARK


def saved_theme(store) -> str | None:
    value = store.get_value(THEME_KEY) if store is not None else None
    return value if value in PALETTES else None


def save_theme(store, name: str) -> None:
    if store is not None:
        store.set_value(THEME_KEY, name)
