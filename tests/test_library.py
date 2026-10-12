"""Tests for reading plant libraries and for serving their files, on synthetic folders."""

from __future__ import annotations

import pytest

from buckwheat_twin.viewer.files import resolve_request
from buckwheat_twin.viewer.library import LibraryError, find_libraries, load_library

from conftest import write_plant_library


def test_library_is_read_from_its_manifest(tmp_path):
    library = load_library(write_plant_library(tmp_path, "DROUGHT", states=3,
                                               changes={"SOIL_MOISTURE": 15.0}))

    assert (library.key, library.title, library.stress_onset_day) == ("drought", "Drought", 19)
    assert [state.file for state in library.states] == ["state_00.glb", "state_01.glb", "state_02.glb"]
    assert library.states[2].simulated_day == 20.0 and library.days_to_maturity == 50.0
    assert library.scenario_changes == {"SOIL_MOISTURE": 15.0}


def test_healthy_scenario_is_listed_first(tmp_path):
    write_plant_library(tmp_path, "DROUGHT", changes={"SOIL_MOISTURE": 15.0})
    write_plant_library(tmp_path, "OPTIMAL")
    libraries, problems = find_libraries(tmp_path)

    assert [library.scenario for library in libraries] == ["OPTIMAL", "DROUGHT"]
    assert problems == []


def test_library_with_a_missing_model_file_is_reported_and_skipped(tmp_path):
    folder = write_plant_library(tmp_path, "OPTIMAL")
    (folder / "state_01.glb").unlink()
    libraries, problems = find_libraries(tmp_path)

    assert libraries == [] and "state_01.glb" in problems[0]
    with pytest.raises(LibraryError):
        load_library(folder)


def test_no_library_folder_is_not_an_error(tmp_path):
    assert find_libraries(tmp_path / "nothing") == ([], [])


def test_addresses_map_to_files_only_inside_their_folder(tmp_path):
    folder = write_plant_library(tmp_path / "library", "OPTIMAL")
    (tmp_path / "secret.txt").write_text("private")
    roots = {"library": tmp_path / "library"}

    assert resolve_request(roots, "library", "/optimal/state_00.glb") == (folder / "state_00.glb").resolve()
    assert resolve_request(roots, "library", "/optimal/missing.glb") is None
    assert resolve_request(roots, "library", "/../secret.txt") is None
    assert resolve_request(roots, "elsewhere", "/optimal/state_00.glb") is None
