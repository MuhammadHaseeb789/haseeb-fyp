"""The design system: colour tokens for a light and a dark theme, the Qt style
sheet built from them, fonts, and chart styling.

The look is glass and spatial UI: a blurred greenhouse photo fills the window,
the page sits on a large frosted "window" of glass, cards are near-solid frosted
panels in front of it, and the navigation and status bar float as capsules.
Colours are calm: one teal accent, greys for comparisons, and green, amber and
red only for status.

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
from PySide6.QtCore import QEvent, QObject, Qt, Signal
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
    shadow: bool           # cards get a soft drop shadow
    window: str = "rgba(240,247,246,.30)"        # the large frosted window behind the page
    window_edge: str = "rgba(255,255,255,.70)"
    card_bg: str = "rgba(244,250,249,.56)"       # cards: frosted glass, the backdrop's tint shows through
    card_edge: str = "rgba(255,255,255,.80)"
    floating: str = "rgba(244,250,249,.58)"      # navigation capsule
    float_edge: str = "rgba(255,255,255,.82)"
    shade: str = "rgba(20,45,55,.09)"            # drop shadows
    neutral: str = "rgba(14,33,40,.06)"          # tags and quiet button backgrounds
    control: str = "rgba(255,255,255,.55)"       # buttons and inputs
    control_edge: str = "rgba(255,255,255,.85)"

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
    # Glass and spatial UI. The data colours are deliberately few: the teal accent,
    # a muted steel blue for a second series, and greys; green, amber and red are
    # kept for status.
    DARK: Palette(
        name=DARK, bg="#121a1f", bg_glow="rgba(77,182,166,.05)", side="#1c262d",
        card_top="rgba(30,40,47,.86)", card_bottom="rgba(30,40,47,.86)", card="#1e282e",
        sunk="#25313a", input="#1c262d", line="rgba(220,235,238,.08)",
        line2="rgba(220,235,238,.15)", tx="#eef4f5", tx2="#c6d2d5", mu="#95a7ac", mu2="#728589",
        accent="#4db6a6", accent2="#6cc6b7", accent_deep="#2f8f81", on_accent="#06201c",
        blue="#7fa6c2", blue2="#7fa6c2", cyan="#5fc2b3", teal="#4db6a6", green="#5cc48a",
        emerald="#2f8f81", amber="#e3a54e", yellow="#7f9197", red="#f07d72", violet="#8e9cb3",
        orange="#7f9197", slate="#7f9197", grid="rgba(220,235,238,.08)", axis="#95a7ac",
        active="rgba(77,182,166,.16)", active_tx="#6cc6b7", active_bd="rgba(77,182,166,.30)",
        seg_on="rgba(255,255,255,.13)", seg_on_tx="#eef4f5", hover="rgba(255,255,255,.05)", tip="#24303a",
        scene_center="#2a3540", scene_edge="#1a2329", shadow=True,
        window="rgba(26,35,41,.45)", window_edge="rgba(255,255,255,.12)",
        card_bg="rgba(30,40,47,.86)", card_edge="rgba(255,255,255,.08)",
        floating="rgba(28,38,45,.80)", float_edge="rgba(255,255,255,.12)", shade="rgba(0,0,0,.34)",
        neutral="rgba(255,255,255,.07)", control="rgba(255,255,255,.06)", control_edge="rgba(255,255,255,.11)"),
    LIGHT: Palette(
        name=LIGHT, bg="#e6ecec", bg_glow="rgba(29,122,111,.05)", side="#ffffff",
        card_top="rgba(244,250,249,.56)", card_bottom="rgba(244,250,249,.56)", card="#eef4f3",
        sunk="rgba(255,255,255,.42)", input="#ffffff", line="rgba(14,33,40,.08)", line2="rgba(14,33,40,.15)",
        tx="#0e2128", tx2="#2f454d", mu="#56696f", mu2="#7d8e93", accent="#1d7a6f",
        accent2="#176a60", accent_deep="#15584f", on_accent="#ffffff", blue="#4f7a99",
        blue2="#3f6a88", cyan="#2a9d8f", teal="#1d7a6f", green="#2b7a4b", emerald="#15584f",
        amber="#a76200", yellow="#8b9ca2", red="#ad3b33", violet="#7f8fa6", orange="#8b9ca2",
        slate="#8b9ca2", grid="rgba(14,33,40,.08)", axis="#56696f",
        active="#e1eeec", active_tx="#15584f", active_bd="rgba(29,122,111,.28)", seg_on="rgba(255,255,255,.82)",
        seg_on_tx="#0e2128", hover="rgba(255,255,255,.35)", tip="#f6faf9", scene_center="#f2f5f6",
        scene_edge="#dce5e7", shadow=True),
}

# Each metric keeps one colour on every page (a token name of the Palette).
METRIC_COLOUR = {
    "airTemperature": "teal", "air_temp": "teal",
    "humidity": "blue",
    "co2": "teal",
    "par": "teal",
    "soilTemp1": "teal", "soilTemp2": "teal", "soil_temp_1": "teal", "soil_temp_2": "teal",
    "soilMoisture1": "blue", "soilMoisture2": "blue",
    "soil_moisture_1": "blue", "soil_moisture_2": "blue",
    "nitrogen": "teal", "phosphorus": "teal", "potassium": "teal",
    "ph": "teal", "ec": "teal",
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
# windows that carry the style sheet themselves (see follow())
_windows: "weakref.WeakSet" = weakref.WeakSet()
_application_wide = True          # False: only followed windows get the sheet (the app does this)


def notifier() -> _Notifier:
    global _notifier
    if _notifier is None:
        _notifier = _Notifier()
    return _notifier


class _WhenShown(QObject):
    """Runs a widget's theme refresh straight away if the widget is on screen, or
    else the next time it is shown, so pages out of sight cost nothing when the
    theme changes."""

    _widget = None
    _pending = False

    def __init__(self, widget, slot):
        super().__init__(widget)
        self._widget = widget
        self._slot = slot
        self._pending = False
        notifier().changed.connect(self._changed)
        widget.installEventFilter(self)

    def _changed(self, *_) -> None:
        if self._widget.isVisible():
            self._pending = False
            self._slot()
        else:
            self._pending = True

    def eventFilter(self, watched, event) -> bool:
        if self._pending and event.type() == QEvent.Type.Show and watched is self._widget:
            self._pending = False
            self._slot()
        return False


def on_change_when_shown(widget, slot) -> None:
    """Like notifier().changed.connect(slot), for a refresh that only matters while
    widget is on screen: a hidden widget catches up when it is next shown."""
    _WhenShown(widget, slot)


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


STATUS_DOT = {"Observed": "green", "Live": "green", "Simulated": "slate", "Predicted": "accent",
              "Manual": "violet", "Good": "green", "Warning": "amber", "Critical": "red",
              "Neutral": "slate", "Info": "accent", "Accent": "accent"}


def _chip_rules(p: Palette) -> str:
    """Chips and status tags: quiet text on a neutral glass tint; the colour is a
    small dot drawn by widgets.DotChip (room for it is left on the left)."""
    rules = []
    for kind in STATUS_DOT:
        rules.append(f"#chip{kind}, #status{kind} {{ color: {p.tx2}; background: {qss(p.neutral)}; "
                     f"border: none; border-radius: 12px; padding: 4px 11px 4px 24px; "
                     f"font-size: 12.5px; font-weight: 600; }}")
    return "\n".join(rules)


def _banner_rules(p: Palette) -> str:
    kinds = {"banner": p.accent, "bannerWarning": p.amber, "bannerCritical": p.red,
             "bannerInfo": p.accent}
    return "\n".join(f"#{name} {{ background: {qss(p.card_bg)}; border: 1px solid {qss(p.card_edge)}; "
                     f"border-left: 3px solid {c}; border-radius: 18px; }}" for name, c in kinds.items())


def build_style_sheet(p: Palette) -> str:
    image = _control_images(p)
    light = p.name == LIGHT
    line, line2 = qss(p.line), qss(p.line2)
    window, window_edge = qss(p.window), qss(p.window_edge)
    card, card_edge = qss(p.card_bg), qss(p.card_edge)
    floating, float_edge = qss(p.floating), qss(p.float_edge)
    neutral, control, control_edge = qss(p.neutral), qss(p.control), qss(p.control_edge)
    seg_on = qss(p.seg_on)
    hover = qss(p.hover)
    handle = "#ffffff" if light else "#e8f0f1"
    return f"""
QWidget {{ font-family: "{FONT_FAMILY}", "{FALLBACK_FAMILY}"; font-size: 14px; color: {p.tx}; }}
QMainWindow {{ background: {p.bg}; }}
QStackedWidget {{ background: transparent; }}
#content {{ background: transparent; }}
#page, #pageBody, #pageScroll {{ background: transparent; }}
#railTime {{ font-size: 13px; font-weight: 700; color: {p.tx}; }}
#railDate {{ font-size: 11px; font-weight: 600; color: {p.mu}; }}
QDialog {{ background: {p.card}; }}
QToolTip {{ background: {p.tip}; color: {p.tx}; border: 1px solid {line2}; padding: 6px 9px; border-radius: 9px; }}

/* the spatial shell: floating navigation capsule, glass window, floating status bar */
#window {{ background: {window}; border: 1px solid {window_edge}; border-radius: 34px; }}
#windowBare {{ background: transparent; border: none; }}
#navRail {{ background: {floating}; border: 1px solid {float_edge}; border-radius: 34px; }}
QPushButton#navIcon {{ background: transparent; border: none; border-radius: 22px; padding: 0; }}
QPushButton#navIcon:hover {{ background: {hover}; }}
QPushButton#navIcon:checked {{ background: {seg_on}; }}
#navRule {{ background: {line}; max-height: 1px; min-height: 1px; }}
#floatBar {{ background: {floating}; border: 1px solid {float_edge}; border-radius: 28px; }}
#twinStrip {{ background: {floating}; border: 1px solid {float_edge}; border-radius: 30px; }}
#barRule {{ background: {line}; max-width: 1px; min-width: 1px; }}
#barText {{ font-size: 14px; font-weight: 600; color: {p.tx2}; }}
#grab {{ background: {"rgba(255, 255, 255, 242)" if light else "rgba(255, 255, 255, 80)"}; border-radius: 3px; }}
#pill, #pillQuiet {{ background: transparent; border: none; border-radius: 19px; }}
#pillText {{ font-size: 14px; font-weight: 600; color: {p.tx2}; }}
#seg {{ background: {neutral}; border: none; border-radius: 20px; }}
QPushButton#segButton {{ background: transparent; border: none; border-radius: 16px; padding: 7px 15px;
    font-size: 13.5px; font-weight: 600; color: {p.tx2}; }}
QPushButton#segButton:hover {{ color: {p.tx}; }}
QPushButton#segButton:checked {{ background: {seg_on}; color: {p.seg_on_tx}; }}

/* page structure */
#crumbSmall {{ color: {p.mu}; font-size: 12px; font-weight: 700; letter-spacing: 1px; }}
#pageTitle {{ font-size: 30px; font-weight: 700; }}
#pageNote {{ color: {p.tx2}; font-size: 15px; }}
#cardTitle {{ font-size: 16px; font-weight: 700; }}
#cardTitleNote {{ color: {p.mu}; font-size: 13.5px; font-weight: 500; }}
#sectionTitle {{ font-size: 16px; font-weight: 700; }}
#card {{ background: {card}; border: 1px solid {card_edge}; border-radius: 22px; }}
#cardSelected {{ background: {card}; border: 2px solid {p.accent}; border-radius: 22px; }}
#inset {{ background: {qss(p.sunk)}; border: 1px solid {qss(p.card_edge) if light else line}; border-radius: 16px; }}
#glass {{ background: {floating}; border: 1px solid {float_edge}; border-radius: 18px; }}
#chartScroll, #chartHolder {{ background: transparent; }}
#metricLabel {{ color: {p.mu}; font-size: 12.5px; font-weight: 700; letter-spacing: .5px; }}
#metricValue {{ font-size: 32px; font-weight: 700; }}
#metricValueMuted {{ font-size: 32px; font-weight: 700; color: {p.mu}; }}
#metricValue[compact="true"], #metricValueMuted[compact="true"] {{ font-size: 26px; }}
#metricUnit {{ color: {p.tx2}; font-size: 15px; font-weight: 500; }}
#heroValue {{ font-size: 42px; font-weight: 700; }}
#bigValue {{ font-size: 30px; font-weight: 700; }}
#kpiValue {{ font-size: 24px; font-weight: 700; }}
#tileValue {{ font-size: 15px; font-weight: 700; }}
#tileName {{ color: {p.mu}; font-size: 12px; }}
#tileLabel, #caption {{ color: {p.mu}; font-size: 13px; }}
#muted {{ color: {p.mu}; font-size: 13.5px; }}
#faint {{ color: {p.mu2}; font-size: 12.5px; }}
#strong {{ font-weight: 600; }}
#readoutValue {{ font-weight: 700; }}
#link {{ color: {p.accent2}; font-weight: 600; font-size: 13.5px; }}
#viewBar {{ border: none; border-bottom: 1px solid {line}; background: transparent; }}
#statesStrip {{ border: none; border-top: 1px solid {line}; background: transparent; }}
#emptyState {{ color: {p.mu}; background: {qss(p.sunk)}; border: 1px dashed {line2}; border-radius: 16px; padding: 18px; }}
#rule {{ color: {p.mu2}; font-size: 12.5px; border-top: 1px dashed {line2}; padding-top: 8px; }}
#photo {{ background: #0a0d0b; color: #cfd6cc; border-radius: 16px; border: 1px solid {line}; }}
#photoChip {{ color: #ffffff; background: rgba(0, 0, 0, 140); border: 1px solid rgba(255, 255, 255, 51);
    border-radius: 11px; padding: 3px 10px; font-size: 12px; font-weight: 600; }}
#chip {{ color: {p.tx2}; background: {neutral}; border: none; border-radius: 12px; padding: 4px 11px;
    font-size: 12.5px; font-weight: 600; }}
{_chip_rules(p)}
{_banner_rules(p)}
#bannerIcon {{ border-radius: 10px; }}

/* controls */
QPushButton {{ background: {control}; border: 1px solid {control_edge}; border-radius: 18px; padding: 9px 16px;
    font-size: 13.5px; font-weight: 600; color: {p.tx2}; }}
QPushButton:hover {{ color: {p.tx}; background: {"#ffffff" if light else "rgba(255, 255, 255, 26)"}; }}
QPushButton:pressed, QPushButton:checked {{ background: {p.active}; color: {p.active_tx}; border-color: {qss(p.active_bd)}; }}
QPushButton:disabled {{ color: {p.mu2}; background: {neutral}; border-color: transparent; }}
QPushButton#primary {{ background: {p.accent}; border: 1px solid {p.accent}; color: {p.on_accent}; }}
QPushButton#primary:hover {{ background: {p.accent_deep if light else p.accent2}; color: {p.on_accent}; }}
QPushButton#primary:checked {{ background: {p.accent_deep if light else p.accent2}; color: {p.on_accent}; }}
QPushButton#primary:disabled {{ background: {neutral}; border-color: transparent; color: {p.mu2}; }}
QPushButton#stepButton {{ border-radius: 14px; padding: 0; font-size: 16px; font-weight: 600; color: {p.tx2};
    background: {neutral}; border: 1px solid transparent; }}
QPushButton#stepButton:hover {{ background: {p.active}; color: {p.active_tx}; }}
QPushButton#ghost {{ background: transparent; border: 1px solid transparent; color: {p.mu}; padding: 6px 10px; }}
QPushButton#ghost:hover {{ background: {hover}; color: {p.tx}; }}
QPushButton#ghost:checked {{ background: {seg_on}; color: {p.seg_on_tx}; }}
QPushButton#link {{ background: transparent; border: none; color: {p.accent2}; padding: 2px 0; text-align: left;
    font-weight: 600; font-size: 13.5px; }}
QPushButton#link:hover {{ text-decoration: underline; }}
QPushButton#toggleChip {{ border-radius: 16px; padding: 6px 13px; font-size: 13px; color: {p.tx2};
    background: {neutral}; border: 1px solid transparent; }}
QPushButton#toggleChip:checked {{ color: {p.active_tx}; background: {p.active}; border: 1px solid {qss(p.active_bd)};
    font-weight: 600; }}
QPushButton#frameChip {{ background: {neutral}; border: 1px solid transparent; border-radius: 10px; padding: 6px 4px;
    font-size: 12px; font-weight: 500; color: {p.tx2}; min-width: 44px; }}
QPushButton#frameChip:checked {{ background: {p.active}; border: 1.5px solid {p.accent}; color: {p.active_tx}; font-weight: 700; }}
QPushButton#floating {{ background: {floating}; border: 1px solid {float_edge}; border-radius: 10px; padding: 7px; }}
QPushButton#floating:hover {{ background: {control}; }}
#floatingBar {{ background: {floating}; border: 1px solid {float_edge}; border-radius: 12px; }}
QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox, QDateEdit {{ background: {control};
    border: 1px solid {line2}; border-radius: 12px; padding: 7px 12px; min-height: 20px; font-size: 13.5px;
    selection-background-color: {p.active}; selection-color: {p.tx}; }}
QComboBox:hover, QLineEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover, QDateEdit:hover {{ border-color: {p.accent}; }}
QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus {{ border-color: {p.accent}; }}
QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QDateEdit:disabled {{ color: {p.mu2}; background: {neutral}; }}
QComboBox QAbstractItemView {{ background: {p.tip}; border: 1px solid {line2}; padding: 4px;
    selection-background-color: {p.active}; selection-color: {p.active_tx}; outline: none; }}
QCheckBox {{ spacing: 9px; font-size: 13.5px; font-weight: 500; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1.5px solid {line2}; border-radius: 5px; background: {control}; }}
QCheckBox::indicator:hover {{ border-color: {p.accent}; }}
QCheckBox::indicator:checked {{ background: {p.accent}; border-color: {p.accent}; image: url({image["check"]}); }}
QCheckBox::indicator:disabled {{ background: {neutral}; border-color: {line}; }}
QSpinBox, QDoubleSpinBox {{ padding-right: 24px; }}
QAbstractSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right; width: 22px;
    border: none; background: transparent; margin-top: 3px; margin-right: 3px; }}
QAbstractSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: bottom right; width: 22px;
    border: none; background: transparent; margin-bottom: 3px; margin-right: 3px; }}
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover {{ background: {hover}; border-radius: 5px; }}
QAbstractSpinBox::up-arrow {{ image: url({image["up"]}); width: 10px; height: 10px; }}
QAbstractSpinBox::down-arrow {{ image: url({image["down"]}); width: 10px; height: 10px; }}
QAbstractSpinBox::up-arrow:disabled, QAbstractSpinBox::down-arrow:disabled {{ image: none; }}
QComboBox::drop-down, QDateEdit::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right;
    width: 28px; border: none; }}
QComboBox::down-arrow, QDateEdit::down-arrow {{ image: url({image["down"]}); width: 12px; height: 12px; }}
QComboBox {{ padding-right: 28px; }}
QTableView {{ background: transparent; border: none; gridline-color: transparent; font-size: 13.5px;
    selection-background-color: {p.active}; selection-color: {p.tx}; alternate-background-color: {neutral}; outline: none; }}
QTableView::item {{ border-bottom: 1px solid {line}; padding: 7px 10px; color: {p.tx2}; }}
QTableView::item:selected {{ background: {p.active}; color: {p.tx}; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{ background: transparent; color: {p.mu}; border: none; border-bottom: 1px solid {line};
    padding: 8px 10px; font-weight: 700; font-size: 12px; }}
QTableCornerButton::section {{ background: transparent; border: none; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ padding: 8px 16px; border: none; border-radius: 16px; color: {p.tx2};
    background: transparent; font-weight: 600; margin-right: 4px; }}
QTabBar::tab:hover {{ color: {p.tx}; background: {hover}; }}
QTabBar::tab:selected {{ background: {seg_on}; color: {p.tx}; }}
QTabWidget::pane {{ border: none; background: transparent; }}
QTabWidget > QWidget {{ background: transparent; }}
QSlider::groove:horizontal {{ height: 8px; background: {line2}; border-radius: 4px; }}
QSlider::sub-page:horizontal {{ background: {p.accent}; border-radius: 4px; }}
QSlider::handle:horizontal {{ width: 18px; height: 18px; margin: -7px 0; border-radius: 11px; background: {handle};
    border: 2px solid {p.accent}; }}
QSlider::handle:horizontal:disabled {{ border-color: {p.mu2}; }}
QSplitter::handle {{ background: transparent; }}
QSplitter::handle:horizontal {{ width: 16px; }}
QProgressBar {{ border: none; border-radius: 3px; text-align: center; background: {line2};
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
QMenu {{ background: {p.tip}; border: 1px solid {line2}; padding: 4px; border-radius: 10px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {p.active}; color: {p.active_tx}; }}
QCalendarWidget QWidget {{ alternate-background-color: {qss(p.sunk)}; background: {p.tip}; }}
QCalendarWidget QToolButton {{ color: {p.tx}; background: transparent; padding: 4px; }}
QCalendarWidget #qt_calendar_navigationbar {{ background: {qss(p.sunk)}; }}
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
    # long series (a whole season of 5-minute readings) are thinned to about one point
    # per pixel and only the visible part is drawn: page switches stay quick
    item.setDownsampling(auto=True, mode="peak")
    item.setClipToView(True)
    if left_width is not None:
        item.getAxis("left").setWidth(left_width)
    for name in ("left", "bottom"):
        axis = item.getAxis(name)
        font = QFont(FONT_FAMILY)
        font.setPixelSize(11)
        axis.setTickFont(font)
        axis.setStyle(tickLength=0, tickTextOffset=8, maxTickLevel=1)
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
        if _application_wide:
            application.setStyleSheet(STYLE_SHEET)
        else:
            # each window restyled from its own root: Qt redoes an application-wide
            # sheet once for every level above each widget, several times the work
            for window in _followed_windows():
                window.setStyleSheet(STYLE_SHEET)
    for plot in list(_plots):
        try:
            _restyle(plot)
        except RuntimeError:          # the chart's window has been closed
            pass
    notifier().changed.emit(p.name)


def windows_only() -> None:
    """Give the style sheet to followed windows (and to what they show: menus, lists,
    tooltips, dialogs) rather than to the whole application. Building a page then
    costs far less: Qt passes an application-wide sheet down every branch each time
    a widget is put into a layout. Windows made before the main window (a message
    box) are given the sheet with style()."""
    global _application_wide
    _application_wide = False


def style(window):
    """Give a stand-alone window (one with no parent) the current theme's sheet."""
    window.setStyleSheet(STYLE_SHEET)
    return window


def follow(window) -> None:
    """After windows_only(): let a main window carry the theme's style sheet itself,
    so a theme switch restyles it in one pass. Call it before the window's contents
    are built: the sheet is then read once, when the widgets are first shown.
    Otherwise the application's sheet covers the window and this does nothing."""
    if _application_wide:
        return
    _windows.add(window)
    window.setStyleSheet(STYLE_SHEET)


def _followed_windows() -> list:
    windows = []
    for window in list(_windows):
        try:
            window.objectName()             # still alive?
        except RuntimeError:
            continue
        windows.append(window)
    return windows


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
