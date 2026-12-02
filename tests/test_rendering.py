"""Tests for choosing how the 3D view is drawn (no browser is started)."""

from __future__ import annotations

import os

import pytest

from buckwheat_twin import config
from buckwheat_twin.viewer import rendering
from buckwheat_twin.viewer.check import save_mode


def test_a_mode_adds_its_flags_to_any_already_set(monkeypatch):
    monkeypatch.setenv(rendering.FLAGS_VARIABLE, "--lang=en")
    rendering.apply("warp")
    assert os.environ[rendering.FLAGS_VARIABLE].startswith("--lang=en --use-angle=d3d11-warp")


def test_auto_changes_nothing_and_unknown_modes_are_refused(monkeypatch):
    monkeypatch.delenv(rendering.FLAGS_VARIABLE, raising=False)
    rendering.apply("auto")
    assert rendering.FLAGS_VARIABLE not in os.environ
    with pytest.raises(ValueError, match="Unknown 3D rendering mode"):
        rendering.apply("fast")


def test_the_mode_is_read_from_config_toml(tmp_path):
    assert config.load_settings(tmp_path).rendering == "auto"
    (tmp_path / "config.toml").write_text('[viewer]\nrendering = "software"\n', encoding="utf-8")
    assert config.load_settings(tmp_path).rendering == "software"


@pytest.mark.parametrize("before, after", [
    ("", '[viewer]\nrendering = "warp"\n'),
    ('[paths]\napp_data = "app_data"\n', '[paths]\napp_data = "app_data"\n\n[viewer]\nrendering = "warp"\n'),
    ('[viewer]\n', '[viewer]\nrendering = "warp"\n'),
    ('[viewer]\nrendering = "auto"\n[tools]\n', '[viewer]\nrendering = "warp"\n[tools]\n'),
])
def test_saving_a_mode_keeps_the_rest_of_config_toml(tmp_path, before, after):
    file = tmp_path / "config.toml"
    if before:
        file.write_text(before, encoding="utf-8")
    save_mode(file, "warp")

    assert file.read_text(encoding="utf-8") == after
    assert config.load_settings(tmp_path).rendering == "warp"
