"""Tests for the live sensor client, the stored sign-in, the shared live feed,
the Live Monitoring page and the theme switch.

No network is used. A stand-in for requests.Session plays the greenhouse
dashboard: POST /login sets a session cookie and redirects, GET /api/sensors
answers with JSON for a valid cookie and redirects to /login otherwise. All
readings here are SYNTHETIC TEST DATA.
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
import requests
from requests.cookies import RequestsCookieJar

from buckwheat_twin import config
from buckwheat_twin.live.client import (STATE_MISSING, STATE_OK, STATE_OUT_OF_RANGE, STATE_TEXT,
                                        GreenhouseClient, LiveError, SignInRejected,
                                        parse_snapshot)

URL = "https://greenhouse.example"
USER, PASSWORD = "grower", "not-a-real-password-123"

READINGS = {"airTemperature": 27.43, "humidity": 81.2, "co2": 712, "par": 412.5,
            "soilMoisture1": 301, "soilMoisture2": 318, "soilTemp1": 29.9375,
            "soilTemp2": 30.0625, "nitrogen": 15, "phosphorus": 21, "potassium": 42,
            "available": True}


class FakeResponse:
    def __init__(self, status: int, payload=None, location: str | None = None,
                 content_type: str = "application/json", text: str = ""):
        self.status_code = status
        self._payload = payload
        self.text = text
        self.headers = {"Content-Type": content_type}
        if location is not None:
            self.headers["Location"] = location

    def json(self):
        if self._payload is None:
            raise ValueError("not JSON")
        return self._payload


class FakeDashboard:
    """Stands in for requests.Session talking to the Pi's dashboard."""

    def __init__(self, payload=None):
        self.cookies = RequestsCookieJar()
        self.payload = READINGS if payload is None else payload
        self.token = "token-1"
        self.calls: list[tuple[str, str]] = []
        self.offline = False
        self.refuse_sensors = False
        self.sensor_answer: FakeResponse | None = None
        self.closed = False

    def expire(self) -> None:
        """The Pi restarted: the old cookie no longer works."""
        self.token = "token-2"

    def post(self, url, data=None, timeout=None, allow_redirects=True):
        assert timeout is not None and allow_redirects is False
        self.calls.append(("POST", url))
        if self.offline:
            raise requests.exceptions.ConnectionError(f"Max retries exceeded with url: {url}")
        if data == {"username": USER, "password": PASSWORD}:
            self.cookies.set("session", self.token)
            return FakeResponse(302, location="/", content_type="text/html")
        return FakeResponse(302, location="/login?error=1", content_type="text/html")

    def get(self, url, timeout=None, allow_redirects=True):
        assert timeout is not None and allow_redirects is False
        self.calls.append(("GET", url))
        if self.offline:
            raise requests.exceptions.ConnectTimeout(f"timed out: {url}")
        if self.cookies.get("session") != self.token or self.refuse_sensors:
            return FakeResponse(302, location="/login", content_type="text/html")
        if self.sensor_answer is not None:
            return self.sensor_answer
        return FakeResponse(200, self.payload)

    def close(self):
        self.closed = True


def client_for(dashboard: FakeDashboard, password: str = PASSWORD) -> GreenhouseClient:
    return GreenhouseClient(URL, USER, password, session=dashboard)


# ---- signing in and reading ---------------------------------------------------------

def test_signs_in_once_and_reuses_the_session():
    dashboard = FakeDashboard()
    client = client_for(dashboard)

    assert client.fetch() == READINGS
    assert client.fetch() == READINGS
    assert client.sign_ins == 1
    assert dashboard.calls == [("POST", URL + "/login"), ("GET", URL + "/api/sensors"),
                               ("GET", URL + "/api/sensors")]


def test_signs_in_again_when_the_session_has_expired():
    dashboard = FakeDashboard()
    client = client_for(dashboard)
    client.fetch()
    dashboard.expire()

    assert client.fetch() == READINGS
    assert client.sign_ins == 2


def test_wrong_password_is_rejected_without_reading_or_retrying():
    dashboard = FakeDashboard()
    client = client_for(dashboard, password="wrong")

    with pytest.raises(SignInRejected) as raised:
        client.fetch()
    assert client.sign_ins == 1
    assert ("GET", URL + "/api/sensors") not in dashboard.calls
    assert "wrong" not in str(raised.value)


def test_sensor_refusal_after_a_fresh_sign_in_is_not_retried_in_a_loop():
    dashboard = FakeDashboard()
    dashboard.refuse_sensors = True
    client = client_for(dashboard)

    with pytest.raises(SignInRejected):
        client.fetch()
    assert client.sign_ins == 1
    assert not client.signed_in


def test_expired_session_that_still_fails_signs_in_only_once_more():
    dashboard = FakeDashboard()
    client = client_for(dashboard)
    client.fetch()
    dashboard.refuse_sensors = True

    with pytest.raises(SignInRejected):
        client.fetch()
    assert client.sign_ins == 2


def test_network_failure_is_readable_and_reconnects_later():
    dashboard = FakeDashboard()
    client = client_for(dashboard)
    dashboard.offline = True

    with pytest.raises(LiveError) as raised:
        client.fetch()
    assert "greenhouse.example" in str(raised.value)
    assert PASSWORD not in str(raised.value)
    assert raised.value.__cause__ is None and raised.value.__suppress_context__

    dashboard.offline = False
    assert client.fetch() == READINGS


def test_html_or_non_json_answers_are_reported():
    dashboard = FakeDashboard()
    client = client_for(dashboard)
    dashboard.sensor_answer = FakeResponse(200, None, content_type="application/json", text="oops")
    with pytest.raises(LiveError, match="not JSON"):
        client.fetch()

    dashboard.sensor_answer = FakeResponse(500, None)
    with pytest.raises(LiveError, match="HTTP 500"):
        client.fetch()

    # The sign-in page served directly instead of data: sign in again, once.
    dashboard.sensor_answer = FakeResponse(200, None, content_type="text/html; charset=utf-8")
    with pytest.raises(SignInRejected):
        client.fetch()


def test_password_is_not_shown_and_is_forgotten_on_close():
    dashboard = FakeDashboard()
    client = client_for(dashboard)
    client.fetch()

    assert PASSWORD not in repr(client)
    client.close()
    assert len(dashboard.cookies) == 0 and dashboard.closed
    assert not client.signed_in
    assert PASSWORD not in vars(client).values()


# ---- what the Pi sent ---------------------------------------------------------------

def test_readings_are_kept_exactly_as_received():
    snapshot = parse_snapshot(READINGS)

    assert snapshot.by_source("soilTemp1").text == "29.9375"
    assert snapshot.by_source("co2").value == 712
    assert snapshot.by_source("airTemperature").recorded_unit == "°C"
    assert snapshot.by_source("soilMoisture1").recorded_unit == "raw counts"
    assert all(item.state == STATE_OK for item in snapshot.fields)
    assert snapshot.reported == 11
    assert snapshot.available is True
    assert snapshot.extra == {}


def test_missing_odd_and_impossible_readings_are_marked_not_filled_in():
    payload = {"airTemperature": None, "humidity": "error", "co2": -5, "par": float("nan"),
               "soilMoisture1": 300, "timestamp": "2026-10-20 10:00:00", "fanState": [1, 0]}
    snapshot = parse_snapshot(payload)

    assert snapshot.by_source("airTemperature").state == STATE_MISSING
    assert snapshot.by_source("airTemperature").text == "not reported"
    assert snapshot.by_source("soilTemp2").state == STATE_MISSING      # key absent
    assert snapshot.by_source("humidity").state == STATE_TEXT
    assert snapshot.by_source("humidity").text == "error"
    assert snapshot.by_source("co2").state == STATE_OUT_OF_RANGE
    assert snapshot.by_source("co2").text == "-5"
    assert snapshot.by_source("par").state == STATE_MISSING
    assert snapshot.available is None
    assert snapshot.extra == {"timestamp": "2026-10-20 10:00:00", "fanState": [1, 0]}


# ---- settings -----------------------------------------------------------------------

def test_live_settings_have_defaults_and_can_be_configured(tmp_path):
    defaults = config.load_settings(tmp_path)
    assert defaults.live_url == config.LIVE_URL
    assert defaults.live_interval == 5.0

    (tmp_path / "config.toml").write_text(
        '[live]\nurl = "https://pi.example"\ninterval_seconds = 10\n', encoding="utf-8")
    configured = config.load_settings(tmp_path)
    assert configured.live_url == "https://pi.example"
    assert configured.live_interval == 10.0




def test_thresholds_and_animation_setting_are_read(tmp_path):
    (tmp_path / "config.toml").write_text(
        '[thresholds]\nairTemperature = [15, 32]\nhumidity = ["", 90]\n[ui]\nanimations = false\n',
        encoding="utf-8")
    settings = config.load_settings(tmp_path)
    assert settings.thresholds == (("airTemperature", 15.0, 32.0), ("humidity", None, 90.0))
    assert settings.animations is False


# ---- stored credentials -------------------------------------------------------------

def test_credentials_come_from_environment_first_then_env_file(tmp_path):
    from buckwheat_twin.live.credentials import load_credentials

    assert load_credentials(tmp_path, environment={}) is None
    (tmp_path / ".env").write_text('# dashboard sign-in\nGREENHOUSE_USERNAME="grower"\n'
                                   "export GREENHOUSE_PASSWORD='p=ss word'\n", encoding="utf-8")
    stored = load_credentials(tmp_path, environment={})
    assert (stored.username, stored.password, stored.source) == ("grower", "p=ss word", ".env file")
    assert "p=ss" not in repr(stored)

    chosen = load_credentials(tmp_path, environment={"GREENHOUSE_USERNAME": "env-user",
                                                     "GREENHOUSE_PASSWORD": "env-pass"})
    assert chosen.username == "env-user" and chosen.source == "environment variables"


# ---- the shared live feed and the Live Monitoring page --------------------------------

@pytest.fixture(scope="module")
def application():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def wait_until(application, condition, seconds: float = 8.0) -> None:
    import time

    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        application.processEvents()
        time.sleep(0.01)
    assert condition()


class Rig:
    """A live feed wired to fake dashboards, and the Live Monitoring page on top."""

    def __init__(self, session, credentials=True, payload=None, password=PASSWORD):
        from buckwheat_twin.live.credentials import Credentials
        from buckwheat_twin.ui.dashboard_page import DashboardPage
        from buckwheat_twin.ui.live_feed import LiveFeed

        self.dashboards: list[FakeDashboard] = []

        def factory(url, username, secret):
            dashboard = FakeDashboard(payload)
            self.dashboards.append(dashboard)
            self.client = GreenhouseClient(url, username, secret, session=dashboard)
            return self.client

        def loader(root):
            return Credentials(USER, password, ".env file") if credentials else None

        self.feed = LiveFeed(session.settings, factory, loader)
        self.feed.set_interval(2)
        self.page = DashboardPage(session, self.feed)

    def close(self):
        self.feed.shut_down()


@pytest.fixture
def session(tmp_path, write_day):
    from conftest import build_photo_dataset
    from buckwheat_twin.ui.session import load_session

    return load_session(build_photo_dataset(tmp_path, write_day))


def test_signs_in_by_itself_and_shows_live_readings(application, session):
    from buckwheat_twin.ui.live_feed import LIVE

    rig = Rig(session)
    assert rig.feed.state == "off" and rig.dashboards == []     # nothing happens until started
    rig.feed.start()
    wait_until(application, lambda: rig.feed.state == LIVE)

    page = rig.page
    assert page.cards["soilTemp1"].value.text() == "29.94"
    assert "29.9375" in page.cards["soilTemp1"].value.toolTip()   # the exact value is kept
    assert page.cards["co2"].value.text() == "712"
    assert page.cards["soilMoisture1"].unit.text() == "raw counts"
    assert page.state_label.text() == "Live" and not rig.feed.stale
    assert not page.banner.isVisibleTo(page)                  # no banner while live
    assert "Air <b>27.43 °C</b>" in page.summary.text()
    assert not page.session_sign_in.isVisible()
    assert rig.client.sign_ins == 1
    rig.close()
    assert rig.dashboards[0].closed


def test_without_stored_sign_in_nothing_is_requested(application, session):
    from buckwheat_twin.ui.live_feed import OFF

    rig = Rig(session, credentials=False)
    rig.feed.start()
    assert rig.feed.state == OFF and rig.dashboards == []
    assert rig.page.state_label.text() == "Live readings are not set up"
    assert ".env" in rig.page.status_label.text()
    rig.close()


def test_refused_sign_in_is_not_retried(application, session):
    from buckwheat_twin.ui.live_feed import REJECTED

    rig = Rig(session, password="wrong")
    rig.feed.start()
    wait_until(application, lambda: rig.feed.state == REJECTED)
    assert "wrong" not in rig.page.status_label.text()
    assert rig.page.state_label.text() == "Sign-in refused"
    assert not rig.feed.running and rig.client.sign_ins == 1
    rig.close()


def test_offline_pi_keeps_last_readings_marked_as_old_and_recovers(application, session):
    from buckwheat_twin.ui.live_feed import LIVE, RETRYING

    rig = Rig(session)
    rig.feed.start()
    wait_until(application, lambda: rig.feed.state == LIVE)
    rig.dashboards[0].offline = True
    wait_until(application, lambda: rig.feed.state == RETRYING)

    page = rig.page
    assert rig.feed.stale
    assert page.state_label.text() == "Offline: showing the last readings"
    assert page.cards["co2"].value.text() == "712"            # kept, not cleared
    assert page.cards["co2"].value.objectName() == "metricValueMuted"
    assert "not current" in page.status_label.text()
    assert "Last known" == page.last_known_title.text() and "712 ppm" in page.summary.text()

    rig.dashboards[0].offline = False
    wait_until(application, lambda: rig.feed.state == LIVE)
    assert not rig.feed.stale and page.cards["co2"].value.objectName() == "metricValue"
    rig.close()


def test_fields_missing_from_the_answer_are_not_shown(application, session):
    from buckwheat_twin.ui.live_feed import LIVE

    payload = {key: value for key, value in READINGS.items() if key != "par"}
    payload["co2"] = None
    rig = Rig(session, payload=payload)
    rig.feed.start()
    wait_until(application, lambda: rig.feed.state == LIVE)
    page = rig.page
    assert page.cards["par"].isHidden()
    assert page.cards["co2"].value.text() == "No value"
    assert not page.cards["co2"].isHidden()                  # sent as null: shown as "No value"
    rig.close()


def test_configured_thresholds_flag_readings(application, session):
    from dataclasses import replace

    from buckwheat_twin.live.client import parse_snapshot

    session.settings = replace(session.settings, thresholds=(("airTemperature", None, 25.0),))
    rig = Rig(session)
    rig.feed.record(parse_snapshot(READINGS))
    rig.feed.state = "live"
    rig.page.refresh_live()
    card = rig.page.cards["airTemperature"]
    assert card.flag.text() == "Above range" and card.flag.isVisibleTo(card)
    assert "outside the range set in config.toml (up to 25)" in card.flag.toolTip()
    rig.close()


def test_offline_pi_backs_off_instead_of_hammering_it():
    from buckwheat_twin.ui.live_feed import LONGEST_WAIT, _Poller

    poller = _Poller(client=None, interval=5, number=1)
    assert [poller._wait(n) for n in range(6)] == [5, 5, 10, 20, 40, LONGEST_WAIT]


# ---- themes ---------------------------------------------------------------------------

def test_theme_switches_everywhere_and_is_remembered(application, session):
    from conftest import StandInBridge
    from buckwheat_twin.ui import theme
    from buckwheat_twin.ui.live_feed import LiveFeed
    from buckwheat_twin.ui.main_window import MainWindow

    feed = LiveFeed(session.settings, credential_loader=lambda root: None)
    window = MainWindow(session, StandInBridge, feed)
    theme.apply(application, theme.LIGHT)
    window.set_theme(theme.DARK)
    assert theme.is_dark() and theme.saved_theme(session.store) == theme.DARK
    assert theme.INK == theme.PALETTES[theme.DARK].ink
    chart = window.history.panels[0].plot
    axis = chart.getPlotItem().getAxis("left")
    assert axis.textPen().color().name() == theme.PALETTES[theme.DARK].axis
    assert window.theme_switch.current() == theme.DARK
    assert window.property("data-theme") == theme.DARK

    window.toggle_theme()
    assert not theme.is_dark() and theme.saved_theme(session.store) == theme.LIGHT
    assert axis.textPen().color().name() == theme.PALETTES[theme.LIGHT].axis
    assert window.theme_switch.current() == theme.LIGHT
    window.close()
