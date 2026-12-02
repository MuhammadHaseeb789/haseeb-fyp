"""Signing in to the greenhouse dashboard and reading /api/sensors.

The dashboard on the Raspberry Pi uses a form sign-in: POST /login with
username and password, answered by a redirect and a session cookie. The same
requests.Session is then used for GET /api/sensors. When the cookie stops
working (the Pi restarted, or the session expired) the client signs in again,
at most once per reading, so a wrong password is never retried in a loop.

The password is held only in memory, inside the client, for signing in again.
It is never written to a file, printed, or included in an error message.
Nothing here writes to the Pi: only /login and /api/sensors are used.

Live values are kept exactly as the Pi sends them. The live feed states no
units; the unit shown beside a value is the one the recorded dataset uses for
the same column (data/schema.py), and is labelled as such.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urljoin, urlsplit

import requests

from ..data.schema import SENSORS

LOGIN_PATH = "/login"
SENSOR_PATH = "/api/sensors"
TIMEOUT = (5, 10)                 # seconds to connect, seconds to wait for the answer
AVAILABLE_KEY = "available"

STATE_OK = "ok"
STATE_MISSING = "missing"         # key absent, null or NaN
STATE_TEXT = "text"               # present but not a number
STATE_OUT_OF_RANGE = "out_of_range"   # a number the instrument cannot produce


class LiveError(Exception):
    """A problem worth trying again later (network, server). The message is
    written for the person using the application and holds no credentials."""


class SignInRejected(LiveError):
    """The dashboard did not accept the username and password. Not retried:
    the person has to sign in again."""


class GreenhouseClient:
    def __init__(self, base_url: str, username: str, password: str,
                 timeout: tuple[float, float] = TIMEOUT, session=None):
        """session lets tests replace requests.Session with a stand-in."""
        self.base_url = base_url.rstrip("/")
        self.host = urlsplit(self.base_url).hostname or self.base_url
        self.username = username
        self._password = password
        self._timeout = timeout
        self._session = session if session is not None else requests.Session()
        self._signed_in = False
        self.sign_ins = 0                 # how many times /login was used

    def __repr__(self) -> str:            # never shows the password
        return f"GreenhouseClient({self.base_url!r}, user={self.username!r})"

    @property
    def signed_in(self) -> bool:
        return self._signed_in

    def close(self) -> None:
        """Forget the session cookie and the password."""
        self._signed_in = False
        self._password = ""
        self._session.cookies.clear()
        self._session.close()

    # ---- signing in --------------------------------------------------------------

    def sign_in(self) -> None:
        self._signed_in = False
        self._session.cookies.clear()
        self.sign_ins += 1
        response = self._request("post", LOGIN_PATH,
                                 data={"username": self.username, "password": self._password})
        status = response.status_code
        if 300 <= status < 400:
            target = urlsplit(urljoin(self.base_url + "/", response.headers.get("Location", "")))
            if target.path.rstrip("/").endswith(LOGIN_PATH):
                raise SignInRejected("The dashboard did not accept the username and password.")
            self._signed_in = True
            return
        if status == 429:
            raise LiveError("The dashboard is refusing sign-ins for now (too many attempts). "
                            "Waiting before trying again.")
        if status in (200, 401, 403):     # the sign-in form shown again, or refused outright
            raise SignInRejected("The dashboard did not accept the username and password.")
        raise LiveError(f"Signing in failed: the dashboard answered HTTP {status}.")

    # ---- reading the sensors -----------------------------------------------------

    def fetch(self) -> dict:
        """The sensor readings as the Pi sends them (a JSON object)."""
        just_signed_in = False
        if not self._signed_in:
            self.sign_in()
            just_signed_in = True
        response = self._request("get", SENSOR_PATH)
        if _asks_to_sign_in(response):
            if just_signed_in:
                self._signed_in = False
                raise SignInRejected("Signed in, but the dashboard still refuses the sensor "
                                     "readings to this user.")
            self.sign_in()                # the session expired: once more, then give up
            response = self._request("get", SENSOR_PATH)
            if _asks_to_sign_in(response):
                self._signed_in = False
                raise SignInRejected("Signed in again, but the dashboard still refuses the "
                                     "sensor readings to this user.")
        if response.status_code != 200:
            raise LiveError(f"The sensor readings could not be read: HTTP {response.status_code}.")
        try:
            payload = response.json()
        except ValueError:
            raise LiveError("The dashboard answered, but not with sensor readings "
                            "(not JSON).") from None
        if not isinstance(payload, dict):
            raise LiveError("The dashboard answered with JSON of an unexpected shape.")
        return payload

    def _request(self, method: str, path: str, **arguments):
        try:
            return getattr(self._session, method)(self.base_url + path, timeout=self._timeout,
                                                  allow_redirects=False, **arguments)
        except requests.exceptions.SSLError:
            raise LiveError(f"The secure connection to {self.host} failed "
                            "(certificate problem).") from None
        except requests.exceptions.Timeout:
            raise LiveError(f"{self.host} did not answer in time. Is the Pi on and online?") from None
        except requests.exceptions.ConnectionError:
            raise LiveError(f"Cannot reach {self.host}. Check that Tailscale is connected on "
                            "this computer and that the Pi is on.") from None
        except requests.exceptions.RequestException as error:
            raise LiveError(f"The request to {self.host} failed ({type(error).__name__}).") from None


def _asks_to_sign_in(response) -> bool:
    """The sensor address answered with a refusal, a redirect (to the sign-in
    page) or a web page instead of data: the session is not valid."""
    status = response.status_code
    if status in (401, 403) or 300 <= status < 400:
        return True
    content_type = response.headers.get("Content-Type", "")
    return status == 200 and "text/html" in content_type


# ---- what the Pi sent --------------------------------------------------------------

@dataclass(frozen=True)
class LiveField:
    source: str            # key in the JSON, the same as the column in sensor_data.csv
    label: str
    value: object          # exactly as received
    text: str              # the value written out, unrounded
    recorded_unit: str     # the unit of this column in the recorded dataset
    state: str
    note: str = ""
    present: bool = True   # the key was in the answer (possibly with a null value)


@dataclass(frozen=True)
class LiveSnapshot:
    received: datetime                         # this computer's clock when the answer arrived
    fields: tuple[LiveField, ...]              # every known sensor, in the dataset's order
    available: object = None                   # the Pi's "available" field, as received
    extra: dict = field(default_factory=dict)  # keys the application does not know: unit unknown

    def by_source(self, source: str) -> LiveField:
        for item in self.fields:
            if item.source == source:
                return item
        raise KeyError(source)

    @property
    def reported(self) -> int:
        return sum(item.state != STATE_MISSING for item in self.fields)


def write_value(value) -> str:
    """A received value as text, without rounding or conversion."""
    if value is None:
        return "not reported"
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, float) and math.isnan(value):
        return "not reported"
    if isinstance(value, (int, float, str)):
        return str(value)
    return json.dumps(value, ensure_ascii=False)


def parse_snapshot(payload: dict, received: datetime | None = None) -> LiveSnapshot:
    """Match the received keys to the sensors the application knows. Missing or
    odd values are marked, never filled in or converted."""
    fields = []
    for sensor in SENSORS:
        if sensor.optional and sensor.source not in payload:
            continue                       # a probe this Pi does not have
        value = payload.get(sensor.source)
        number = isinstance(value, (int, float)) and not isinstance(value, bool)
        if value is None or (number and math.isnan(value)):
            state, note = STATE_MISSING, "not in the latest answer" if sensor.source not in payload \
                else "the Pi reported no value"
        elif not number:
            state, note = STATE_TEXT, "not a number"
        elif ((sensor.minimum is not None and value < sensor.minimum)
              or (sensor.maximum is not None and value > sensor.maximum)):
            state, note = STATE_OUT_OF_RANGE, "outside what the instrument can measure"
        else:
            state, note = STATE_OK, ""
        fields.append(LiveField(sensor.source, sensor.label, value, write_value(value),
                                sensor.unit, state, note, present=sensor.source in payload))
    known = {sensor.source for sensor in SENSORS} | {AVAILABLE_KEY}
    extra = {key: value for key, value in payload.items() if key not in known}
    return LiveSnapshot(received=received or datetime.now(), fields=tuple(fields),
                        available=payload.get(AVAILABLE_KEY), extra=extra)
