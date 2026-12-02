"""Plant-science numbers, the growth model, flower counting, the yield
estimate, the decisions and the stored live readings."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest
from PIL import Image, ImageDraw

from buckwheat_twin.analysis import decisions, flowers, science, yield_model
from buckwheat_twin.data.store import Store
from buckwheat_twin.ml import growth


def test_vpd_dli_and_gdd_follow_their_formulas():
    assert science.svp(20) == pytest.approx(2.338, abs=0.002)
    assert science.vpd(25, 60) == pytest.approx(0.6108 * math.exp(17.27 * 25 / 262.3) * 0.4)
    assert science.gdd_rate(5) == 0 and science.gdd_rate(17) == 10
    assert science.gdd_rate(40) == science.T_UPPER - science.T_BASE
    times = pd.date_range("2026-11-01", periods=288, freq="5min")
    clean = pd.DataFrame({"timestamp": times, "air_temp": 17.0, "humidity": 50.0, "par": 100.0,
                          "soil_moisture_1": 800.0, "soil_moisture_2": 820.0, "co2": 500.0})
    day = science.daily_table(clean).iloc[0]
    assert day["dli"] == pytest.approx(100 * 86400 / 1e6)
    assert day["gdd"] == pytest.approx(10)
    assert day["vpd_mean"] == pytest.approx(float(science.vpd(17, 50)))


def _season():
    days = pd.date_range("2026-10-01", periods=50, freq="D")
    daily = pd.DataFrame({c: 0.0 for c in science.DAILY_COLUMNS}, index=days)
    daily["t_mean"], daily["t_min"], daily["t_max"] = 22.0, 15.0, 29.0
    daily["rh_mean"], daily["vpd_day"], daily["vpd_mean"], daily["vpd_max"] = 65.0, 1.0, 0.8, 1.5
    daily["dli"], daily["gdd"], daily["soil_moisture"], daily["readings"] = 10.0, 15.0, 800.0, 288
    t = np.arange(50)
    sheet = pd.DataFrame({"height": 32 / (1 + np.exp(-(t - 25) / 6)), "leaves": 8 / (1 + np.exp(-(t - 20) / 6)),
                          "branches": 8.5 / (1 + np.exp(-(t - 30) / 3))}, index=days)
    for name in growth.MEASURES:
        sheet[f"{name}_spread"] = 0.5
    return sheet, daily


def test_growth_model_learns_the_season_and_responds_to_heat():
    sheet, daily = _season()
    outlook = growth.build_outlook(sheet, daily, sheet.index[0], today=sheet.index[-1], horizon_days=10)
    assert outlook.model.error["height"] < 2.0
    assert len(outlook.future) >= 10
    assert (outlook.future["height"].diff().dropna() >= -1e-9).all()       # plants do not shrink
    warm = outlook.what_if(growth.WhatIf(temperature=4), 10)
    cool = outlook.what_if(growth.WhatIf(temperature=-6), 10)
    assert warm["cum_gdd"].iloc[-1] > cool["cum_gdd"].iloc[-1]
    assert warm["height"].iloc[-1] >= cool["height"].iloc[-1]


def test_what_if_changes_the_weather_it_names():
    _, daily = _season()
    weather = daily.head(3)
    lit = growth.apply_what_if(weather, growth.WhatIf(lamp_hours=4, lamp_par=150))
    assert lit["dli"].iloc[0] == pytest.approx(10 + 4 * 150 * 3600 / 1e6)
    dry = growth.apply_what_if(weather, growth.WhatIf(humidity=-20))
    assert dry["vpd_day"].iloc[0] > weather["vpd_day"].iloc[0]


def _photo(path, flowers_at):
    image = Image.new("RGB", (960, 540), (150, 120, 90))
    draw = ImageDraw.Draw(image)
    for x, y in flowers_at:
        draw.ellipse((x - 14, y - 14, x + 14, y + 14), fill=(40, 150, 40))      # leaves
        draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill=(250, 250, 250))        # a flower cluster
    image.save(path)
    return path


def test_flowers_are_counted_and_dark_frames_are_skipped(tmp_path):
    spots = [(100 + 90 * k, 150 + 60 * (k % 3)) for k in range(8)]
    found = flowers.measure(_photo(tmp_path / "a.jpg", spots))
    assert found.ok and found.clusters == 8 and 0 < found.white_share < 0.2
    Image.new("RGB", (960, 540), (5, 5, 5)).save(tmp_path / "night.jpg")
    assert not flowers.measure(tmp_path / "night.jpg").ok


def test_side_photos_are_found_by_folder_and_side(tmp_path):
    for day, side in (("10", "front"), ("10", "Left"), ("11", "notes")):
        folder = tmp_path / "2026" / "11" / day
        folder.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (40, 30)).save(folder / f"{side}.jpeg")
    found = flowers.side_photos(tmp_path)
    assert [(d, s) for d, s, _ in found] == [("2026-11-10", "front"), ("2026-11-10", "left")]


def test_yield_estimate_follows_the_flower_count():
    days = pd.date_range("2026-11-01", periods=10, freq="D")
    measures = pd.DataFrame({"path": [f"p{i}" for i in range(10)], "kind": "top",
                             "date": days.strftime("%Y-%m-%d"), "time": "12:00:00", "side": "",
                             "clusters": [6 * (i + 1) for i in range(10)], "flower_px": 100, "canopy_px": 1000,
                             "white_share": 0.1, "green_share": 0.2, "brightness": 120.0, "ok": 1, "mtime": 0.0})
    flower_days = yield_model.daily_flowers(measures)
    assert flower_days["clusters"].iloc[-1] == pytest.approx(60 / yield_model.DEFAULT.top_visibility)
    estimate = yield_model.estimate(flower_days, None, today=days[-1])
    assert estimate.grams_low < estimate.grams < estimate.grams_high
    expected = estimate.daily["opening"].sum() * yield_model.DEFAULT.seed_set * 29 / 1000
    assert estimate.grams == pytest.approx(expected)          # no day above 30 °C


def test_decisions_explain_themselves():
    _, daily = _season()
    days = science.with_totals(daily, daily.index[0])
    hot = decisions.Situation(now={"air_temp": 35.0, "humidity": 30.0}, when=pd.Timestamp("2026-11-20 13:00"),
                              live=True, days=days, forecast={"air_temp": [(1, 36.0, 0.8)]},
                              stage="Flowering")
    found = decisions.decide(hot)
    assert found[0].level == "critical" and "fan" in found[0].title.lower()
    assert any("36.0 °C" in reason for reason in found[0].reasons)


def test_live_readings_are_kept_in_the_database(tmp_path):
    store = Store(tmp_path)
    store.save_live(pd.Timestamp("2026-11-29 10:00"), {"air_temp": 21.5, "humidity": 60.0})
    store.save_live(pd.Timestamp("2026-11-29 10:00:05"), {"air_temp": 21.6})
    live = store.load_live()
    assert len(live) == 2 and live["air_temp"].tolist() == [21.5, 21.6]
    assert store.count_live()[0] == 2
