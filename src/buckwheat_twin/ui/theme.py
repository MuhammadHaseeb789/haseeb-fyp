"""Colours, fonts and the Qt style sheet used across the interface.

Chart colours follow a palette checked for colour-blind separation. A sensor
always keeps the same colour. Text is never drawn in a series colour.
"""

from __future__ import annotations

import pyqtgraph as pg

PAGE = "#eef1ec"          # window background, a grey with a little leaf green
SURFACE = "#fcfcfb"       # cards and chart background
INK = "#17211b"           # main text
SECONDARY = "#52514e"     # supporting text
MUTED = "#898781"         # axis text, captions
HAIRLINE = "#dcdfd6"      # borders
GRID = "#e1e0d9"          # chart grid
AXIS = "#c3c2b7"          # chart axis lines
ACCENT = "#9c2f45"        # buckwheat-stem crimson: the time cursor and selection
RAIL = "#1f3327"          # navigation rail
RAIL_TEXT = "#e9efe6"
GAP_FILL = (137, 135, 129, 34)   # shading where the logger recorded nothing

SERIES = ("#2a78d6", "#eb6834", "#1baf7a")   # first, second, third line in a chart

FONT_FAMILY = "Segoe UI"

STYLE_SHEET = f"""
QWidget {{ font-family: "{FONT_FAMILY}"; font-size: 13px; color: {INK}; }}
QMainWindow, #page {{ background: {PAGE}; }}
#rail {{ background: {RAIL}; }}
#railTitle {{ color: {RAIL_TEXT}; font-size: 15px; font-weight: 600; padding: 18px 16px 2px 16px; }}
#railNote {{ color: #a9b8ab; font-size: 12px; padding: 0 16px 14px 16px; }}
#rail QPushButton {{ color: {RAIL_TEXT}; background: transparent; border: none;
    border-left: 3px solid transparent; text-align: left; padding: 10px 16px; font-size: 14px; }}
#rail QPushButton:hover {{ background: #2a4333; }}
#rail QPushButton:checked {{ background: #2a4333; border-left: 3px solid #e58aa0; font-weight: 600; }}
#pageTitle {{ font-size: 21px; font-weight: 600; }}
#pageNote {{ color: {SECONDARY}; }}
#card {{ background: {SURFACE}; border: 1px solid {HAIRLINE}; border-radius: 6px; }}
#chartTitle {{ font-size: 13px; font-weight: 600; }}
#chartScroll, #chartHolder {{ background: {SURFACE}; }}
#tileValue {{ font-size: 24px; font-weight: 600; }}
#tileLabel, #caption {{ color: {SECONDARY}; font-size: 12px; }}
#readoutValue {{ font-weight: 600; }}
#chip {{ background: #e6ebe3; border-radius: 9px; padding: 2px 9px; font-size: 12px; }}
#chipObserved {{ background: {INK}; color: #ffffff; border-radius: 9px; padding: 2px 9px; font-size: 12px; }}
#chipSimulated {{ background: #b4541f; color: #ffffff; border-radius: 9px; padding: 2px 9px; font-size: 12px; }}
#chipPredicted {{ background: #1c5cab; color: #ffffff; border-radius: 9px; padding: 2px 9px; font-size: 12px; }}
#chipManual {{ background: #6250d6; color: #ffffff; border-radius: 9px; padding: 2px 9px; font-size: 12px; }}
#photo {{ background: #20241f; color: #cfd6cc; border-radius: 4px; }}
QPushButton {{ background: {SURFACE}; border: 1px solid {AXIS}; border-radius: 4px; padding: 5px 10px; }}
QPushButton:hover {{ border-color: {MUTED}; }}
QPushButton:checked {{ background: #dfe7dc; border-color: {MUTED}; }}
QPushButton:disabled {{ color: {MUTED}; }}
QComboBox, QLineEdit {{ background: {SURFACE}; border: 1px solid {AXIS}; border-radius: 4px; padding: 4px 8px; }}
QTableView {{ background: {SURFACE}; border: 1px solid {HAIRLINE}; gridline-color: {GRID};
    selection-background-color: #dfe7dc; selection-color: {INK}; }}
QHeaderView::section {{ background: #f2f4ef; border: none; border-bottom: 1px solid {HAIRLINE};
    padding: 5px 8px; font-weight: 600; }}
QTabBar::tab {{ padding: 7px 14px; border: none; border-bottom: 2px solid transparent; color: {SECONDARY}; }}
QTabBar::tab:selected {{ border-bottom: 2px solid {ACCENT}; color: {INK}; font-weight: 600; }}
QTabWidget::pane {{ border: none; }}
QSlider::groove:horizontal {{ height: 4px; background: {AXIS}; border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 14px; margin: -6px 0; border-radius: 7px; background: {ACCENT}; }}
QSplitter::handle {{ background: transparent; }}
QSplitter::handle:horizontal {{ width: 8px; }}
QProgressBar {{ border: 1px solid {AXIS}; border-radius: 4px; text-align: center; background: {SURFACE}; }}
QProgressBar::chunk {{ background: #7fa98a; }}
"""


def configure_charts() -> None:
    pg.setConfigOptions(antialias=True, background=SURFACE, foreground=MUTED)
