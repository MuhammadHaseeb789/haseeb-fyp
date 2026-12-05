"""Small chart and tile helpers shared by the crop pages."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout

from . import theme
from .session import to_seconds
from .widgets import Badge, label


class Plot(pg.PlotWidget):
    """A chart whose preferred height is its minimum height, so pages lay out at their
    natural size (pyqtgraph's default preference is 640 × 480) and charts grow only
    into spare room."""

    def sizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(320, max(self.minimumHeight(), 120))


def day_plot(height: int = 220) -> pg.PlotWidget:
    plot = Plot(axisItems={"bottom": pg.DateAxisItem(utcOffset=0)})
    theme.style_plot(plot)
    plot.showGrid(x=False, y=True, alpha=0.25)
    plot.setMinimumHeight(height)
    plot.getPlotItem().getViewBox().setMouseEnabled(x=False, y=False)
    return plot


def seconds(index) -> np.ndarray:
    return to_seconds(pd.Series(pd.DatetimeIndex(index)))


def line(plot, index, values, colour: str, width: float = 2.2, dashed: bool = False, fill: bool = False,
         symbol: str | None = None, fill_level: float = 0.0):
    """A line (or area) on a time axis. Long series are drawn without anti-aliasing,
    which paints them many times faster."""
    pen = pg.mkPen(theme.qcolor(theme.colour(colour)), width=width,
                   style=Qt.PenStyle.DashLine if dashed else Qt.PenStyle.SolidLine)
    x, y = seconds(index), np.asarray(values, dtype="float64")
    item = plot.plot(x, y, pen=pen if width > 0 else None, connect="finite", antialias=len(x) < 3000)
    if fill:
        from .history_page import area_brush
        item.setFillLevel(fill_level)
        item.setBrush(area_brush(theme.colour(colour)))
    if symbol:
        item.setSymbol(symbol)
        item.setSymbolSize(6)
        item.setSymbolBrush(theme.qcolor(theme.colour(colour)))
        item.setSymbolPen(None)
    return item


def bars(plot, index, values, colour: str, alpha: float = 0.55, width_days: float = 0.7):
    c = theme.qcolor(theme.colour(colour))
    c.setAlphaF(alpha)
    item = pg.BarGraphItem(x=seconds(index), height=np.nan_to_num(np.asarray(values, dtype="float64")),
                           width=86400 * width_days, brush=c, pen=None)
    plot.addItem(item)
    return item


def today_marker(plot, day: pd.Timestamp, text: str = "Today", left: bool = False):
    """A dashed ink line with a small bold label: "now" / "today"."""
    p = theme.current()
    x = float(seconds([day])[0])
    ink = theme.qcolor(p.tx)
    line_colour = theme.qcolor(p.tx)
    line_colour.setAlphaF(0.35)
    marker = pg.InfiniteLine(pos=x, angle=90, movable=False,
                             pen=pg.mkPen(line_colour, width=1.2, style=Qt.PenStyle.DashLine),
                             label=text.lower() if text else text,
                             labelOpts={"position": 0.95, "color": ink, "fill": None,
                                        "anchors": [(1.05, 0), (1.05, 0)] if left else [(-0.05, 0), (-0.05, 0)]})
    if text:
        font = marker.label.textItem.font()
        font.setBold(True)
        font.setPixelSize(12)
        marker.label.textItem.setFont(font)
    plot.addItem(marker)
    return marker


def band(plot, low: float, high: float):
    """A quiet horizontal target band (the comfortable range)."""
    c = theme.qcolor(theme.current().tx)
    c.setAlphaF(0.035 if not theme.is_dark() else 0.06)
    region = pg.LinearRegionItem(values=(low, high), orientation="horizontal", movable=False, brush=c,
                                 pen=pg.mkPen(None))
    region.setZValue(-10)
    plot.addItem(region)
    return region


def second_axis(plot: pg.PlotWidget) -> pg.ViewBox:
    """A right-hand axis with its own view box (for a second measure in another unit);
    made once per chart and kept in line with the chart's size."""
    item = plot.getPlotItem()
    box = getattr(plot, "_second_box", None)
    if box is None:
        box = pg.ViewBox()
        item.showAxis("right")
        item.scene().addItem(box)
        item.getAxis("right").linkToView(box)
        box.setXLink(item)
        box.setMouseEnabled(x=False, y=False)
        sync = lambda: box.setGeometry(item.vb.sceneBoundingRect())
        item.vb.sigResized.connect(sync)
        sync()
        axis = item.getAxis("right")
        axis.setWidth(40)
        from PySide6.QtGui import QFont
        font = QFont(theme.FONT_FAMILY)
        font.setPixelSize(11)
        axis.setTickFont(font)
        axis.setStyle(tickLength=0, tickTextOffset=8)
        plot._second_box = box
    p = theme.current()
    item.getAxis("right").setPen(pg.mkPen(None))
    item.getAxis("right").setTextPen(pg.mkPen(theme.qcolor(p.axis)))
    box.clear()
    return box


def ahead_region(plot, start: pd.Timestamp, end: pd.Timestamp):
    c = theme.qcolor(theme.current().accent)
    c.setAlphaF(0.07)
    region = pg.LinearRegionItem(values=(float(seconds([start])[0]), float(seconds([end])[0])),
                                 movable=False, brush=c, pen=pg.mkPen(None))
    region.setZValue(-10)
    plot.addItem(region)
    return region


class Tile(QFrame):
    """A soft inset tile: badge, name, value with unit, and a short note."""

    def __init__(self, name: str, unit: str = "", icon: str = "info", colour: str = "teal", big: bool = False):
        super().__init__()
        self.setObjectName("inset")
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 12, 14, 12)
        row.setSpacing(12)
        row.addWidget(Badge(icon, colour, small=not big), 0, Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(2)
        self.name = label(name, "metricLabel", wrap=True)
        text.addWidget(self.name)
        value_row = QHBoxLayout()
        value_row.setSpacing(6)
        self.value = label("–", "metricValue" if big else "kpiValue")
        value_row.addWidget(self.value, 0, Qt.AlignmentFlag.AlignBaseline)
        self.unit = label(unit, "metricUnit")
        value_row.addWidget(self.unit, 0, Qt.AlignmentFlag.AlignBaseline)
        value_row.addStretch(1)
        text.addLayout(value_row)
        self.note = label("", "caption", wrap=True)
        text.addWidget(self.note)
        row.addLayout(text, 1)

    def set(self, value: str, note: str = "", unit: str | None = None) -> None:
        self.value.setText(value)
        self.note.setText(note)
        self.note.setVisible(bool(note))
        if unit is not None:
            self.unit.setText(unit)


def fmt(value, digits: int = 1, unit: str = "") -> str:
    if value is None or (isinstance(value, float) and not np.isfinite(value)):
        return "–"
    text = f"{value:,.{digits}f}"
    return f"{text} {unit}".strip()
