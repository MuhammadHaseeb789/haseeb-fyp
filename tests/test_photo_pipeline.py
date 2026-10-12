"""End-to-end test of the photo analysis on a small synthetic dataset."""

from __future__ import annotations

from PIL import Image

from buckwheat_twin.analysis.photo_pipeline import analyse_photos, write_position_sheet

from conftest import build_photo_dataset as build_dataset


def test_pipeline_classifies_frames_and_finds_positions(tmp_path, write_day):
    settings = build_dataset(tmp_path, write_day)
    analysis = analyse_photos(settings)

    assert analysis.photos["light"].value_counts().to_dict() == {"DAYLIGHT": 12, "DARK": 2}
    assert analysis.positions["frames"].tolist() == [6, 6]
    assert analysis.photos["position_id"].tolist()[:6] == [1] * 6
    assert analysis.photos["position_id"].isna().sum() == 2       # the night frames
    assert (analysis.measured, analysis.reused) == (14, 0)


def test_second_run_reuses_measurements_and_gives_the_same_answer(tmp_path, write_day):
    settings = build_dataset(tmp_path, write_day)
    first = analyse_photos(settings)
    second = analyse_photos(settings)

    assert (second.measured, second.reused) == (0, 14)
    assert second.photos["position_id"].tolist() == first.photos["position_id"].tolist()
    assert second.photos["brightness"].round(3).tolist() == first.photos["brightness"].round(3).tolist()


def test_missing_and_damaged_photos_are_recorded_not_fatal(tmp_path, write_day):
    settings = build_dataset(tmp_path, write_day)
    files = sorted(settings.image_root.rglob("*.jpg"))
    files[0].unlink()
    files[1].write_bytes(b"this is not a picture")
    analysis = analyse_photos(settings)

    assert analysis.photos["photo_status"].value_counts().to_dict() == {
        "OK": 12, "MISSING": 1, "UNREADABLE": 1}


def test_position_sheet_is_written_outside_the_dataset(tmp_path, write_day):
    settings = build_dataset(tmp_path, write_day)
    sheet = write_position_sheet(analyse_photos(settings), tmp_path / "reports" / "sheet.jpg")

    assert sheet.is_file() and Image.open(sheet).size == (960, 2 * 204)
