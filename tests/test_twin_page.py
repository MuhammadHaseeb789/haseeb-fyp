"""Tests for the 3D twin page: the walk-in greenhouse served inside the
application. No browser is started; the page's small web server is asked
directly for what the 3D page would read."""

from __future__ import annotations

import json
import os
import urllib.request

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from buckwheat_twin.ui.crop import CropState
from buckwheat_twin.ui.session import load_session
from buckwheat_twin.ui.twin_page import TwinPage
from buckwheat_twin.viewer.greenhouse_server import GreenhouseServer, find_web_twin

from conftest import StandInBridge, build_photo_dataset


@pytest.fixture(scope="module")
def application():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def session(tmp_path, write_day):
    return load_session(build_photo_dataset(tmp_path, write_day))


def _web_twin(folder):
    (folder / "assets").mkdir(parents=True)
    (folder / "index.html").write_text("<!doctype html><title>twin</title>", encoding="utf-8")
    (folder / "assets" / "greenhouse.glb").write_bytes(b"glb")
    return folder


def _get(url):
    with urllib.request.urlopen(url, timeout=5) as answer:
        return answer.read()


def test_page_says_when_the_greenhouse_files_are_missing(application, session):
    page = TwinPage(session, StandInBridge, None, CropState(session))
    assert page.server is None
    page.shut_down()


def test_server_serves_the_page_and_the_growth_for_the_chosen_day(application, tmp_path):
    folder = _web_twin(tmp_path / "web_twin3d")
    assert find_web_twin(tmp_path) == folder
    server = GreenhouseServer(folder)
    try:
        root = server.url.split("/index.html")[0]
        assert b"twin" in _get(server.url)
        server.data.set(growth={"das": 12, "height": 5.5, "fraction": float("nan")})
        growth = json.loads(_get(root + "/api/growth"))
        assert growth["das"] == 12 and growth["fraction"] is None
        live = json.loads(_get(root + "/api/live"))
        assert live["can_sign_in"] is False
        request = urllib.request.Request(root + "/api/sign-in", data=b"{}", method="POST")
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(request, timeout=5)
    finally:
        server.close()


def test_day_can_be_chosen_from_other_pages(application, session, tmp_path):
    _web_twin(session.settings.project_root / "web_twin3d")
    page = TwinPage(session, StandInBridge, None, CropState(session))
    try:
        sown, today, end = page._range()
        page.show_day(end + pd.Timedelta(days=99))          # clamped to the end of the outlook
        assert page._day == end
        page.show_day(sown)
        assert page.day_title.text().startswith("Day 0 ")
        assert page.server.data.get("growth")["das"] == 0
    finally:
        page.shut_down()


def test_results_from_scenario_lab_go_on_the_bed(application, session):
    _web_twin(session.settings.project_root / "web_twin3d")
    page = TwinPage(session, StandInBridge, None, CropState(session))
    try:
        page.show_result("scenario", {"title": "Scenario: Drought · day 30", "day": 30, "growth": 0.6,
                                       "health": 0.5, "stage": "Branching Growth", "stress": "Water",
                                       "dead": 0, "growth_end": 0.7, "ref_growth_end": 0.88,
                                       "health_flowering": 0.5, "ref_health_flowering": 1.0})
        sent = page.server.data.get("growth")
        assert sent["when"] == "SCENARIO" and sent["das"] == 30 and sent["health"] == 0.5
        assert page.back.isVisibleTo(page) and page.source.text().startswith("Scenario")
        page.show_crop()
        assert page.server.data.get("growth")["when"] in ("TODAY", "PAST", "AHEAD")
        assert not page.back.isVisibleTo(page)
        seen = []
        page.immersive.connect(seen.append)
        page.full.click()
        page.full.click()
        assert seen == [True, False]
    finally:
        page.shut_down()


def test_the_bed_follows_the_real_date(application, session, monkeypatch):
    """Left on today, the 3D twin moves to the new day at midnight instead of
    turning into 'PAST'; a day picked by hand stays until the side bar opens the
    page again."""
    _web_twin(session.settings.project_root / "web_twin3d")
    page = TwinPage(session, StandInBridge, None, CropState(session))
    try:
        assert page.server.data.get("growth")["when"] == "TODAY"
        real_now = pd.Timestamp.now()
        later = real_now + pd.Timedelta(days=1)
        monkeypatch.setattr(pd.Timestamp, "now", classmethod(lambda cls, tz=None: later))
        page._tick()                                     # the clock passes midnight
        assert page._day == later.normalize()
        assert page.server.data.get("growth")["when"] == "TODAY"

        sown, today, _ = page._range()
        page.show_day(sown)                              # a day chosen on another page
        page._tick()
        assert page._day == sown and page.server.data.get("growth")["when"] == "PAST"
        page.follow_today()                              # opened again from the side bar
        assert page._day == today and page.server.data.get("growth")["when"] == "TODAY"
    finally:
        page.shut_down()
