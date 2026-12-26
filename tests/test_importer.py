"""Tests for the sensor importer, using synthetic data only (see conftest)."""

from __future__ import annotations

import math

import pytest

from buckwheat_twin.data import DatasetError, load_sensor_data
from buckwheat_twin.data.schema import IGNORED_SOURCES, SENSOR_NAMES

from conftest import HEADER, synthetic_row


def test_reads_rows_with_application_column_names(write_day):
    write_day("2030-01-01", [synthetic_row("2030-01-01 00:00:00"),
                             synthetic_row("2030-01-01 00:05:00")])
    result = load_sensor_data(write_day.root)

    assert len(result.readings) == 2
    assert list(result.readings.columns) == ["timestamp", *SENSOR_NAMES, "image", "status"]
    assert result.readings["air_temp"].tolist() == [28.1, 28.1]
    assert not set(IGNORED_SOURCES) & set(result.readings.columns)
    assert result.issues.empty
    assert result.gaps.empty


def test_files_are_combined_in_time_order(write_day):
    write_day("2030-01-02", [synthetic_row("2030-01-02 00:00:00")])
    write_day("2030-01-01", [synthetic_row("2030-01-01 23:55:00")])
    result = load_sensor_data(write_day.root)

    assert result.readings["timestamp"].is_monotonic_increasing
    assert len(result.files) == 2


def test_nul_bytes_from_a_power_cut_are_reported_not_fatal(write_day):
    write_day("2030-01-01", [synthetic_row("2030-01-01 00:00:00")], tail=b"\x00" * 50)
    result = load_sensor_data(write_day.root)

    assert len(result.readings) == 1
    assert result.files.loc[0, "nul_bytes"] == 50
    assert (result.issues["code"] == "DAMAGED_FILE").sum() == 1


def test_broken_lines_are_skipped_and_counted(write_day):
    write_day("2030-01-01", [synthetic_row("2030-01-01 00:00:00"),
                             "2030-01-01 00:05:00,30.5,30.25",
                             synthetic_row("not a time"),
                             synthetic_row("2030-01-01 00:10:00")])
    result = load_sensor_data(write_day.root)

    assert len(result.readings) == 2
    assert result.files.loc[0, "skipped_lines"] == 2


def test_empty_sensor_value_becomes_missing_value_issue(write_day):
    write_day("2030-01-01", [synthetic_row("2030-01-01 00:00:00", soilTemp2="")])
    result = load_sensor_data(write_day.root)

    assert math.isnan(result.readings.loc[0, "soil_temp_2"])
    issue = result.issues.iloc[0]
    assert (issue["column"], issue["code"]) == ("soil_temp_2", "MISSING_VALUE")


def test_impossible_value_is_kept_raw_and_blanked_in_clean_copy(write_day):
    write_day("2030-01-01", [synthetic_row("2030-01-01 12:00:00", par="54519"),
                             synthetic_row("2030-01-01 12:05:00", par="900")])
    result = load_sensor_data(write_day.root)

    assert result.readings["par"].tolist() == [54519.0, 900.0]
    clean = result.clean()
    assert math.isnan(clean.loc[0, "par"]) and clean.loc[1, "par"] == 900.0
    assert result.issues["code"].tolist() == ["OUT_OF_RANGE"]


def test_zero_soil_moisture_is_a_valid_reading(write_day):
    write_day("2030-01-01", [synthetic_row("2030-01-01 00:00:00", soilMoisture1="0")])
    result = load_sensor_data(write_day.root)

    assert result.issues.empty
    assert result.clean().loc[0, "soil_moisture_1"] == 0.0


def test_text_in_a_number_column_is_reported(write_day):
    write_day("2030-01-01", [synthetic_row("2030-01-01 00:00:00", co2="err")])
    result = load_sensor_data(write_day.root)

    assert set(result.issues["code"]) == {"NOT_A_NUMBER", "MISSING_VALUE"}


def test_gap_is_found_with_its_length(write_day):
    write_day("2030-01-01", [synthetic_row("2030-01-01 00:00:00"),
                             synthetic_row("2030-01-01 00:05:00"),
                             synthetic_row("2030-01-01 01:05:00")])
    result = load_sensor_data(write_day.root)

    assert len(result.gaps) == 1
    gap = result.gaps.iloc[0]
    assert gap["minutes"] == 60.0 and gap["missing_readings"] == 11


def test_duplicate_timestamps_keep_the_first_copy(write_day):
    write_day("2030-01-01", [synthetic_row("2030-01-01 00:00:00", co2="700"),
                             synthetic_row("2030-01-01 00:00:00", co2="999")])
    result = load_sensor_data(write_day.root)

    assert result.readings["co2"].tolist() == [700.0]
    assert result.issues["code"].tolist() == ["DUPLICATE_TIMESTAMP"]


def test_backslashes_in_image_path_are_normalised(write_day):
    write_day("2030-01-01", [synthetic_row("2030-01-01 00:00:00",
                                           image="images\\2030\\01\\01\\a.jpg")])
    result = load_sensor_data(write_day.root)

    assert result.readings.loc[0, "image"] == "images/2030/01/01/a.jpg"


def test_missing_column_gives_a_clear_error(write_day):
    write_day("2030-01-01", [], header=HEADER.replace(",par", ""))
    with pytest.raises(DatasetError, match="par"):
        load_sensor_data(write_day.root)


def test_missing_folder_gives_a_clear_error(tmp_path):
    with pytest.raises(DatasetError, match="not found"):
        load_sensor_data(tmp_path / "nowhere")


def test_source_files_are_not_modified(write_day):
    path = write_day("2030-01-01", [synthetic_row("2030-01-01 00:00:00")],
                     tail=b"\x00" * 10)
    before = path.read_bytes()
    load_sensor_data(write_day.root)

    assert path.read_bytes() == before


def test_files_read_together_give_the_same_result_as_one_by_one(write_day, monkeypatch):
    import pandas as pd
    from buckwheat_twin.data import importer

    write_day("2030-01-01", [synthetic_row("2030-01-01 00:00:00"),
                             synthetic_row("2030-01-01 00:05:00", co2="abc"),
                             "not a time," + synthetic_row("2030-01-01 00:10:00").split(",", 1)[1],
                             synthetic_row("2030-01-01 00:15:00", humidity="999")])
    write_day("2030-01-02", [synthetic_row("2030-01-02 00:00:00", par="x", nitrogen="?"),
                             synthetic_row("2030-01-02 00:05:00")], tail=b"\x00" * 9)
    write_day("2030-01-03", [synthetic_row("2030-01-02 00:05:00", co2="1"),
                             synthetic_row("2030-01-03 00:00:00")])
    write_day("2030-01-04", [synthetic_row("2030-01-04 00:00:00") + ",6.5"], header=HEADER + ",ph")
    together = load_sensor_data(write_day.root)
    monkeypatch.setattr(importer, "_to_readings_together",
                        lambda frames: [importer._to_readings(frame) for frame in frames])
    one_by_one = load_sensor_data(write_day.root)
    for name in ("readings", "issues", "gaps", "files"):
        pd.testing.assert_frame_equal(getattr(together, name), getattr(one_by_one, name))
    assert len(together.issues) >= 4
