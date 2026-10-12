"""Tests for finding the project folder and reading config.toml."""

from __future__ import annotations

import sys

from buckwheat_twin import config


def test_packaged_application_uses_the_folder_of_the_exe(tmp_path, monkeypatch):
    monkeypatch.delenv(config.ROOT_VARIABLE, raising=False)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "BuckwheatTwin.exe"))

    assert config.find_project_root() == tmp_path.resolve()


def test_config_file_paths_are_relative_to_its_folder_or_absolute(tmp_path):
    dataset = tmp_path / "elsewhere" / "data"
    (tmp_path / "config.toml").write_text(
        "[paths]\n"
        f'sensor_root = "{dataset.as_posix()}"\n'
        'plant_library = "assets/exported"\n'
        "[tools]\n"
        'blender = "C:/Blender/blender.exe"\n', encoding="utf-8")
    settings = config.load_settings(tmp_path)

    assert settings.sensor_root == dataset
    assert settings.plant_library == tmp_path.resolve() / "assets" / "exported"
    assert settings.app_data == tmp_path.resolve() / "app_data"
    assert settings.blender is not None and settings.blender.name == "blender.exe"
