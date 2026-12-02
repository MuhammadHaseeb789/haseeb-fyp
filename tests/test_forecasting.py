"""Tests for the forecasting pipeline, using SYNTHETIC data only: a made-up
daily temperature cycle with noise, so the right answers are known."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from buckwheat_twin.data.store import Store
from buckwheat_twin.ml import dataset, forward, models
from buckwheat_twin.ml.evaluate import evaluate, summary_sentence


def synthetic_clean(days: int = 12, gap: tuple[str, str] | None = None) -> pd.DataFrame:
    """Five-minute readings with a daily cycle, in the importer's column names."""
    times = pd.date_range("2030-01-01", periods=days * 288, freq="5min")
    hours = times.hour + times.minute / 60
    noise = np.random.default_rng(1).normal(0, 0.3, len(times))
    cycle = np.sin(2 * np.pi * (hours - 9) / 24)
    frame = pd.DataFrame({
        "timestamp": times, "air_temp": 28 + 8 * cycle + noise, "humidity": 70 - 20 * cycle + noise,
        "soil_temp_1": 30 + 2 * cycle, "soil_moisture_1": 300.0, "co2": 700 - 50 * cycle,
        "par": np.clip(900 * cycle, 0, None), "nitrogen": 15.0})
    if gap:
        frame = frame[(frame["timestamp"] < gap[0]) | (frame["timestamp"] >= gap[1])]
    return frame.reset_index(drop=True)


def test_regular_series_keeps_gaps_empty():
    series = dataset.regular_series(synthetic_clean(2, gap=("2030-01-01 10:00", "2030-01-01 12:00")))

    assert len(series) == 2 * 96
    assert series.loc["2030-01-01 10:00":"2030-01-01 11:45", "air_temp"].isna().all()
    assert series["air_temp"].notna().sum() == 2 * 96 - 8


def test_examples_use_only_the_past_and_target_the_future():
    series = dataset.regular_series(synthetic_clean(3))
    examples = dataset.build_examples(series, "air_temp", horizon_steps=4)
    moment = examples.index[10]

    assert examples.loc[moment, "target"] == pytest.approx(series.loc[moment + pd.Timedelta("1h"), "air_temp"])
    assert examples.loc[moment, "air_temp_now"] == pytest.approx(series.loc[moment, "air_temp"])
    assert examples.loc[moment, "air_temp_lag4"] == pytest.approx(series.loc[moment - pd.Timedelta("1h"), "air_temp"])
    assert (examples["target_time"] == examples.index + pd.Timedelta("1h")).all()


def test_no_training_target_falls_in_the_test_period():
    series = dataset.regular_series(synthetic_clean(6))
    split = dataset.split_by_time(dataset.build_examples(series, "air_temp", 12),
                                  pd.Timestamp("2030-01-05"))

    assert split.train["target_time"].max() < pd.Timestamp("2030-01-05")
    assert split.test.index.min() >= pd.Timestamp("2030-01-05")
    assert "target" not in split.feature_columns and "target_time" not in split.feature_columns


def test_windows_never_cross_a_gap():
    clean = synthetic_clean(2, gap=("2030-01-01 10:00", "2030-01-01 12:00"))
    windows = dataset.build_windows(dataset.regular_series(clean), "air_temp", 4, steps=8)
    gap_start, gap_end = pd.Timestamp("2030-01-01 10:00"), pd.Timestamp("2030-01-01 12:00")

    assert windows.inputs.shape[1:] == (8, len(dataset.FEATURE_SENSORS) + 2)
    assert not np.isnan(windows.inputs).any()
    for moment in windows.moments:
        first = moment - pd.Timedelta("15min") * 7
        assert moment < gap_start or first >= gap_end


def test_hour_average_is_learned_from_training_days_only():
    series = dataset.regular_series(synthetic_clean(6))
    split = dataset.split_by_time(dataset.build_examples(series, "air_temp", 4), pd.Timestamp("2030-01-05"))
    shifted = split.test.copy()
    shifted["target"] += 100                         # changing test targets must not change it
    before = models.predict_tabular("hour_average", split, "air_temp")
    after = models.predict_tabular("hour_average", dataset.Split(split.train, shifted, split.test_start), "air_temp")

    assert np.allclose(before, after)
    assert np.allclose(models.predict_tabular("last_value", split, "air_temp"), split.test["air_temp_now"])


def test_models_beat_repeating_the_last_value_on_a_daily_cycle(tmp_path):
    evaluation = evaluate(synthetic_clean(12), targets=("air_temp",), horizons=(3,),
                          test_start=pd.Timestamp("2030-01-10"), include_deep=False)
    errors = evaluation.metrics.set_index("model")["mae"]

    assert set(errors.index) == {"last_value", "hour_average", "linear", "forest", "boosted"}
    assert errors["forest"] < 0.5 * errors["last_value"]
    assert errors["hour_average"] < errors["last_value"]
    assert evaluation.metrics["n_test"].nunique() == 1           # every model scored on the same moments
    assert "3 h ahead" in summary_sentence(evaluation.metrics, "air_temp", 3)

    store = Store(tmp_path / "app_data")
    store.save_forecasts(evaluation)
    details, metrics, predictions = store.load_forecasts()
    assert len(metrics) == 5 and len(predictions) == 5 * evaluation.metrics["n_test"].iloc[0]
    assert details["test_start"] == pd.Timestamp("2030-01-10") and not details["deep_learning"]


def test_summary_says_so_when_no_model_beats_the_simple_forecasts():
    metrics = pd.DataFrame([
        {"target": "co2", "horizon_hours": 3, "model": "last_value", "kind": "Baseline", "mae": 30.0, "n_test": 50},
        {"target": "co2", "horizon_hours": 3, "model": "hour_average", "kind": "Baseline", "mae": 20.0, "n_test": 50},
        {"target": "co2", "horizon_hours": 3, "model": "forest", "kind": "Machine learning", "mae": 21.0, "n_test": 50}])

    assert summary_sentence(metrics, "co2", 3).startswith("3 h ahead, no trained model beat the simple forecasts")


def test_small_networks_learn_the_daily_cycle():
    pytest.importorskip("torch")
    series = dataset.regular_series(synthetic_clean(10))
    windows = dataset.build_windows(series, "air_temp", 4, steps=12)
    start = pd.Timestamp("2030-01-09")
    test = windows.moments >= start
    last_value_error = np.mean(np.abs(windows.current[test] - windows.targets[test]))
    for key in ("lstm", "gru"):
        predicted = models.predict_deep(key, windows, start, epochs=40, patience=10)
        error = np.mean(np.abs(predicted.to_numpy() - windows.targets[test]))
        assert len(predicted) == test.sum()
        assert error < last_value_error, key


# ---- forecasting past the end of the recording --------------------------------

def test_forecasts_start_from_the_latest_unbroken_run():
    clean = synthetic_clean(3)
    clean = clean[(clean["timestamp"] < "2030-01-03 12:00") | (clean["timestamp"] >= "2030-01-03 22:00")]
    series = dataset.regular_series(clean)

    assert forward.latest_origin(series) == pd.Timestamp("2030-01-03 11:45")    # the tail is too short


def test_forward_forecast_uses_the_best_model_and_its_measured_error(tmp_path):
    clean = synthetic_clean(12, gap=("2030-01-12 18:00", "2030-01-13"))
    evaluation = evaluate(clean, targets=("air_temp",), horizons=(1, 3),
                          test_start=pd.Timestamp("2030-01-10"), include_deep=False)
    result = forward.forward_forecast(clean, evaluation.metrics, targets=("air_temp",),
                                      horizons=(1, 3), include_deep=False)
    origin = pd.Timestamp("2030-01-12 17:45")
    points = result.part("air_temp", "model")
    metrics = evaluation.metrics

    assert result.origin == origin
    assert list(points["time"]) == [origin + pd.Timedelta("1h"), origin + pd.Timedelta("3h")]
    for point in points.itertuples():
        rows = metrics[metrics["horizon_hours"] == point.horizon_hours].sort_values("mae")
        assert point.model == rows.iloc[0]["model"] and point.error == pytest.approx(rows.iloc[0]["mae"])
        hours = point.time.hour + point.time.minute / 60
        truth = 28 + 8 * np.sin(2 * np.pi * (hours - 9) / 24)      # the known synthetic cycle
        assert abs(point.value - truth) < 1.5
    assert points["actual"].isna().all()                          # inside the gap: nothing to check
    assert "cannot be checked" in forward.forward_sentence(result, "air_temp")
    typical = result.part("air_temp", "typical")
    assert len(typical) == 96 and typical["time"].iloc[0] == origin + pd.Timedelta("15min")
    hour_average = metrics[metrics["model"] == "hour_average"].sort_values("horizon_hours")
    assert typical["error"].iloc[0] == pytest.approx(hour_average["mae"].iloc[-1])
    recent = result.part("air_temp", "recent")
    assert recent["time"].max() == origin and len(recent) == 96

    store = Store(tmp_path / "app_data")
    store.save_forward(result)
    loaded = store.load_forward()
    assert loaded.origin == origin and len(loaded.values) == len(result.values)
    store.save_forecasts(evaluation)                  # a new evaluation clears the old forecast
    assert store.load_forward() is None


def test_forecasts_page_draws_the_next_24_hours(tmp_path):
    pytest.importorskip("PySide6")
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QLabel

    from buckwheat_twin.config import Settings
    from buckwheat_twin.data.store import Store as AppStore
    from buckwheat_twin.ui.forecast_page import ForecastPage

    app = QApplication.instance() or QApplication([])
    clean = synthetic_clean(12)
    evaluation = evaluate(clean, targets=("air_temp",), horizons=(1, 3),
                          test_start=pd.Timestamp("2030-01-10"), include_deep=False)
    store = AppStore(tmp_path / "app_data")
    store.save_forecasts(evaluation)
    store.save_forward(forward.forward_forecast(clean, evaluation.metrics, targets=("air_temp",),
                                                horizons=(1, 3), include_deep=False))

    class FakeSession:                    # only what the page reads
        def __init__(self):
            self.store = store
            self.readings = clean
            self.clean = clean
            self.settings = Settings(tmp_path, tmp_path, tmp_path, tmp_path, tmp_path / "app_data")

    page = ForecastPage(FakeSession())
    assert page.tabs.tabText(0) == "Outlook" and not page.horizon_box.isEnabled()
    card = page.outlook_cards["air_temp"]
    assert len(card.rows_data) == 2                     # the 1 h and 3 h forecasts
    assert "In 1 h" in card.ahead.text() and "In 3 h" in card.ahead.text()
    assert "(00:45)" in card.ahead.toolTip()            # from 12 Jan 23:45
    assert len(card.plot.getPlotItem().listDataItems()) >= 2       # recorded day and typical day drawn
    assert "12 Jan 2030, 23:45" in page.update_note.text()
    accuracy = page.accuracy.set_index("measurement")
    assert accuracy.loc["Air temperature", "e1"].startswith("±")
    page.tabs.setCurrentIndex(1)
    assert page.horizon_box.isEnabled()
    app.processEvents()
