"""Flowers & Yield: flowers counted in every photo, and the seed yield they promise.

Flower clusters are counted in the fixed camera's midday photos and in the
front, back, left and right side photos (analysis/flowers.py). The yield
estimate (analysis/yield_model.py) turns the daily count into flowers opened,
seeds set and grams of seed, and carries it to harvest. Its parameters can
be changed on the page.
"""

from __future__ import annotations

import os

import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                               QSizePolicy, QSpinBox, QVBoxLayout, QWidget)

from ..analysis import flowers
from . import charts, theme
from .charts import Tile
from .crop import CropState
from .widgets import FlowGrid, PageHeader, card, card_title, label, page_layout


class YieldPage(QWidget):
    def __init__(self, crop: CropState):
        super().__init__()
        self.setObjectName("page")
        self.crop = crop
        self._overlay_key = None
        self._overlay_image = None
        outer = page_layout(self)
        header = PageHeader(
            "Flowers & Yield",
            "Flower clusters counted in the camera and side photos, and the seed yield they lead to.")
        self.progress = QProgressBar()
        self.progress.setFixedWidth(180)
        self.progress_text = label("", "caption")
        header.actions.addWidget(self.progress_text)
        header.actions.addWidget(self.progress)
        outer.addWidget(header)

        tiles_card, tiles_box = card((14, 14, 14, 14), 8)
        tiles_layout = FlowGrid(min_width=210, max_columns=5, spacing=10, allowed=(5, 3, 1))
        tiles_box.addWidget(tiles_layout)
        self.t_yield = Tile("Expected seed yield", "g", "sun", "amber", big=True)
        self.t_plant = Tile("Per plant", "g", "sprout", "green", big=True)
        self.t_flowers = Tile("Flowers so far", "", "leaf", "violet", big=True)
        self.t_now = Tile("Clusters now", "", "camera", "teal", big=True)
        self.t_white = Tile("White canopy", "%", "drop", "blue", big=True)
        for tile in (self.t_yield, self.t_plant, self.t_flowers, self.t_now, self.t_white):
            tiles_layout.add(tile)
        outer.addWidget(tiles_card)

        body = QHBoxLayout()
        body.setSpacing(16)
        outer.addLayout(body, 1)
        left = QVBoxLayout()
        left.setSpacing(16)
        chart_card, chart_layout = card((18, 14, 18, 12), 6)
        chart_layout.addLayout(card_title("Flower clusters by day", ("activity", "violet")))
        self.legend = label("", "", rich=True)
        chart_layout.addWidget(self.legend)
        self.plot = charts.day_plot(200)
        chart_layout.addWidget(self.plot, 1)
        left.addWidget(chart_card, 3)
        chain, chain_layout = card((20, 14, 20, 14), 6)
        chain_layout.addLayout(card_title("From flowers to grams", ("info", "blue")))
        self.chain = label("", "muted", wrap=True, rich=True)
        chain_layout.addWidget(self.chain)
        chain_layout.addStretch(1)
        left.addWidget(chain, 2)
        body.addLayout(left, 1)

        right_host = QWidget()
        right_host.setFixedWidth(420)
        right = QVBoxLayout(right_host)
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(16)
        photo_card, photo_layout = card((12, 12, 12, 12), 6)
        photo_layout.addLayout(card_title("Flowers found", ("camera", "violet"), note="magenta"))
        self.photo = QLabel()
        self.photo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.photo.setMinimumHeight(220)
        self.photo.setMinimumWidth(1)
        self.photo.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        photo_layout.addWidget(self.photo, 1)
        row = QHBoxLayout()
        self.photo_caption = label("", "caption")
        row.addWidget(self.photo_caption, 1)
        self.toggle = QPushButton("Side view")
        self.toggle.setCheckable(True)
        self.toggle.toggled.connect(self._show_photo)
        row.addWidget(self.toggle)
        photo_layout.addLayout(row)
        right.addWidget(photo_card, 1)

        params, form_layout = card((20, 14, 20, 14), 8)
        form_layout.addLayout(card_title("Estimate settings", ("flask", "teal")))
        form = QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(8)
        self.plants = QSpinBox()
        self.plants.setRange(1, 500)
        self.seed_set = QDoubleSpinBox()
        self.seed_set.setRange(1, 60)
        self.seed_set.setSuffix(" %")
        self.tkw = QDoubleSpinBox()
        self.tkw.setRange(10, 50)
        self.tkw.setSuffix(" g")
        self.per_cluster = QDoubleSpinBox()
        self.per_cluster.setRange(0.5, 6)
        self.per_cluster.setSingleStep(0.5)
        self.visibility = QDoubleSpinBox()
        self.visibility.setRange(20, 100)
        self.visibility.setSuffix(" %")
        form.addRow("Plants in the bed", self.plants)
        form.addRow("Seed set", self.seed_set)
        form.addRow("1000-seed weight", self.tkw)
        form.addRow("Flowers / cluster / day", self.per_cluster)
        form.addRow("Clusters the camera sees", self.visibility)
        form_layout.addLayout(form)
        apply = QPushButton("Recalculate")
        apply.setObjectName("primary")
        apply.clicked.connect(self._apply)
        form_layout.addWidget(apply)
        right.addWidget(params)
        body.addWidget(right_host)

        self._fill_params()
        crop.updated.connect(self.refresh)
        crop.flowers_progress.connect(self._progress)
        theme.notifier().changed.connect(self.refresh)
        self.refresh()

    def _fill_params(self) -> None:
        p = self.crop.params
        self.plants.setValue(p.plants)
        self.seed_set.setValue(p.seed_set * 100)
        self.tkw.setValue(p.tkw_g)
        self.per_cluster.setValue(p.flowers_per_cluster_day)
        self.visibility.setValue(p.top_visibility * 100)

    def _apply(self) -> None:
        from dataclasses import replace
        seed = self.seed_set.value() / 100
        params = replace(self.crop.params, plants=self.plants.value(), seed_set=seed,
                         seed_set_low=max(0.01, seed * 0.5), seed_set_high=min(0.6, seed * 1.5),
                         tkw_g=self.tkw.value(), flowers_per_cluster_day=self.per_cluster.value(),
                         top_visibility=self.visibility.value() / 100)
        self.crop.refresh_yield(params)

    def _progress(self, done: int, total: int) -> None:
        self.progress.setVisible(True)
        self.progress.setRange(0, total)
        self.progress.setValue(done)
        self.progress_text.setText(f"Reading flowers in the photos: {done:,} of {total:,}")

    def refresh(self) -> None:
        reading = self.crop.reading_photos
        self.progress.setVisible(reading)
        self.progress_text.setVisible(reading)
        e = self.crop.estimate
        self.plot.clear()
        if e is None:
            for tile in (self.t_yield, self.t_plant, self.t_flowers, self.t_now, self.t_white):
                tile.set("–")
            self.chain.setText("The flowers are being counted in the photos; the estimate appears as soon as "
                               "the first days are read.")
            self._show_photo()
            return
        p = e.params
        self.t_yield.set(f"{e.grams:,.0f}", f"range {e.grams_low:,.0f}–{e.grams_high:,.0f} g")
        self.t_plant.set(f"{e.per_plant_g:.2f}", f"{p.plants} plants")
        self.t_flowers.set(f"{e.flowers_so_far:,.0f}", f"{e.flowers_total:,.0f} expected by harvest")
        recent = e.daily.loc[~e.daily["ahead"], "clusters"].tail(3).mean()
        self.t_now.set(f"{recent:,.0f}", f"peak on {e.peak_day:%d %b}" if e.peak_day is not None else "")
        self.t_white.set(f"{e.white_share * 100:.1f}", "flower pixels in the plant canopy")

        days = e.daily
        measured, ahead = days[~days["ahead"]], days[days["ahead"]]
        charts.line(self.plot, measured.index, measured["clusters"], "teal", fill=True, symbol="o")
        if len(ahead):
            joined = pd.concat([measured.tail(1), ahead])
            charts.line(self.plot, joined.index, joined["clusters"], "teal", dashed=True)
        fd = self.crop.flower_days
        keys = [("Clusters on the bed", theme.colour("teal"))]
        if not fd.empty and fd["side_clusters"].notna().any():
            side = fd["side_clusters"].dropna()
            charts.line(self.plot, side.index, side, "slate", width=0, symbol="t")
            keys.append(("Side photos", theme.colour("slate")))
        if e.harvest_day is not None:
            charts.today_marker(self.plot, e.harvest_day, "Harvest", left=True)
        charts.today_marker(self.plot, pd.Timestamp.now().normalize(), "Today")
        self.legend.setText(theme.legend_html(keys))

        start = f"{e.flowering_start:%d %b}" if e.flowering_start is not None else "–"
        harvest = f"{e.harvest_day:%d %b}" if e.harvest_day is not None else "–"
        heat_days = int((days["t_max"] > 30).sum())
        self.chain.setText(
            f"Flowering began about <b>{start}</b>; harvest about <b>{harvest}</b> (thermal age "
            f"1,250 °C·day).<br>"
            f"<b>1.</b> Clusters on the bed each day = camera count ÷ {p.top_visibility:.0%} seen from above "
            f"(side photos fill days without a camera count).<br>"
            f"<b>2.</b> Flowers opening = clusters × {p.flowers_per_cluster_day:g} a day → "
            f"<b>{e.flowers_total:,.0f}</b> flowers by harvest.<br>"
            f"<b>3.</b> Seeds = flowers × seed set {p.seed_set:.0%}, lowered on the {heat_days} days above "
            f"30 °C → <b>{e.seeds:,.0f}</b> seeds.<br>"
            f"<b>4.</b> Grams = seeds × {p.tkw_g:g} g / 1000 → <b>{e.grams:,.0f} g</b> "
            f"({e.grams_low:,.0f}–{e.grams_high:,.0f} g with seed set {p.seed_set_low:.0%}–{p.seed_set_high:.0%}).")
        self._show_photo()

    def _overlay(self, path, kind: str):
        """flowers.overlay() for a photo, kept for the photo shown last: the page shows
        it again on every refresh and theme change, and finding the flowers is slow."""
        info = os.stat(path)
        key = (str(path), kind, info.st_mtime_ns, info.st_size)
        if key != self._overlay_key:
            self._overlay_image = flowers.overlay(path, kind)
            self._overlay_key = key
        return self._overlay_image

    def _show_photo(self, *_args) -> None:
        store = self.crop.session.store
        measures = store.load_flowers()
        kind = flowers.SIDE if self.toggle.isChecked() else flowers.TOP
        rows = measures[(measures["kind"] == kind) & (measures["ok"] == 1)] if not measures.empty else measures
        if kind == flowers.TOP and not rows.empty:
            hour = pd.to_numeric(rows["time"].str.slice(0, 2), errors="coerce")
            midday = rows[(hour >= 11) & (hour < 14)]
            rows = midday if not midday.empty else rows
        if rows.empty:
            self.photo.clear()
            self.photo_caption.setText("")
            return
        row = rows.sort_values(["date", "time"], na_position="first").iloc[-1]
        try:
            image = self._overlay(row["path"], kind)
        except OSError:
            self.photo.clear()
            return
        from PIL.ImageQt import ImageQt
        pixmap = QPixmap.fromImage(ImageQt(image))
        width = max(200, self.photo.width() - 8)
        height = max(180, self.photo.height() - 8)
        self.photo.setPixmap(pixmap.scaled(width, height, Qt.AspectRatioMode.KeepAspectRatio,
                                           Qt.TransformationMode.SmoothTransformation))
        side = f" · {row['side']}" if kind == flowers.SIDE else f" {row['time'][:5]}"
        self.photo_caption.setText(f"{pd.Timestamp(row['date']):%d %b}{side} · {int(row['clusters'])} clusters")

