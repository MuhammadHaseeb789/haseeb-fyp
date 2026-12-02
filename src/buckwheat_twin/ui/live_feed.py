"""The live connection to the greenhouse Raspberry Pi, shared by every page.

One background thread reads /api/sensors every few seconds (see
live/client.py for signing in and reading). The sign-in comes from the
environment or the project's .env file (live/credentials.py), so the
application connects by itself when it opens; nobody is asked for a
password. The window opens normally when the Pi is offline; the feed then
keeps the last readings, marks them as old, and keeps trying.

Every reading received is also kept in the application's database
(live_readings in app_data/twin.sqlite3), so forecasts can start from the
live values and the history grows while the application runs. The recorded
dataset folder is never written to.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from datetime import datetime

from PySide6.QtCore import QObject, QThread, QTimer, Signal

from ..config import Settings
from ..live.client import (STATE_OK, GreenhouseClient, LiveError, LiveSnapshot, SignInRejected,
                           parse_snapshot)
from ..live.credentials import Credentials, load_credentials

MIN_INTERVAL, MAX_INTERVAL = 2, 600       # seconds between readings
LONGEST_WAIT = 60                         # seconds between tries while the Pi cannot be reached
STALE_AFTER = 3                           # readings are old after this many missed intervals
HISTORY_POINTS = 720                      # an hour of readings at five seconds

OFF = "off"                 # no sign-in has been set up
CONNECTING = "connecting"
LIVE = "live"
RETRYING = "retrying"       # the last try failed; trying again
REJECTED = "rejected"       # the dashboard refused the sign-in; not retried
STOPPED = "stopped"


class _Poller(QThread):
    """Reads the sensors in a loop until stopped. Every signal carries the
    poller's number so the feed can ignore one it has already stopped."""
    received = Signal(int, object)        # number, LiveSnapshot
    failed = Signal(int, str, float)      # number, message, seconds until the next try
    rejected = Signal(int, str)           # number, message

    def __init__(self, client, interval: float, number: int):
        super().__init__()
        self.client = client
        self.interval = float(interval)   # may be changed by the feed while running
        self.number = number
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def _wait(self, failures: int) -> float:
        """The reading interval, doubled after each failure in a row up to a minute,
        so an offline Pi is not asked (or signed in to) every few seconds."""
        if failures == 0:
            return self.interval
        return min(self.interval * 2 ** (failures - 1), max(LONGEST_WAIT, self.interval))

    def run(self) -> None:
        failures = 0
        try:
            while not self._stop.is_set():
                try:
                    snapshot = parse_snapshot(self.client.fetch())
                except SignInRejected as error:
                    self.rejected.emit(self.number, str(error))
                    return
                except LiveError as error:
                    failures += 1
                    self.failed.emit(self.number, str(error), self._wait(failures))
                except Exception as error:        # reported; the loop keeps going
                    failures += 1
                    self.failed.emit(self.number, f"Unexpected problem reading the sensors "
                                                  f"({type(error).__name__}).", self._wait(failures))
                else:
                    failures = 0
                    self.received.emit(self.number, snapshot)
                self._stop.wait(self._wait(failures))
        finally:
            self.client.close()


class LiveFeed(QObject):
    changed = Signal()          # a new reading, or the connection state changed
    ticked = Signal()           # once a second, for "updated N s ago"

    def __init__(self, settings: Settings, client_factory=GreenhouseClient,
                 credential_loader=load_credentials):
        """client_factory and credential_loader let tests use stand-ins."""
        super().__init__()
        self.settings = settings
        self.url = settings.live_url
        self.interval = float(min(max(settings.live_interval, MIN_INTERVAL), MAX_INTERVAL))
        self._client_factory = client_factory
        self._credential_loader = credential_loader
        self._credentials: Credentials | None = None
        self._poller: _Poller | None = None
        self._stopping: list[_Poller] = []
        self._number = 0
        self.state = OFF
        self.message = ""
        self.retry_in = 0.0
        self.last_snapshot: LiveSnapshot | None = None
        self.last_success: float | None = None       # time.monotonic() of the last reading
        self.history: dict[str, deque] = {}
        self.store = None             # the application's database; set by the main window
        self._clock = QTimer(self)
        self._clock.setInterval(1000)
        self._clock.timeout.connect(self.ticked.emit)
        self._clock.start()

    # ---- what pages read ---------------------------------------------------------

    @property
    def username(self) -> str:
        return self._credentials.username if self._credentials else ""

    @property
    def configured(self) -> bool:
        return self._credentials is not None

    def age(self) -> float | None:
        """Seconds since the last reading arrived."""
        return None if self.last_success is None else time.monotonic() - self.last_success

    @property
    def stale(self) -> bool:
        """The readings on screen are not current: the latest try failed, or no
        reading has arrived for several intervals."""
        if self.last_snapshot is None:
            return False
        age = self.age() or 0.0
        return self.state != LIVE or age > STALE_AFTER * self.interval

    def series(self, source: str) -> list[float]:
        return [value for _, value in self.history.get(source, ())]

    # ---- connecting --------------------------------------------------------------

    def start(self) -> None:
        """Sign in with the stored credentials and start reading."""
        self._credentials = self._credential_loader(self.settings.project_root)
        if self._credentials is None:
            self._stop_poller()
            self._set(OFF, "Live readings are not set up. Add GREENHOUSE_USERNAME and "
                           "GREENHOUSE_PASSWORD to the .env file in the application folder.")
            return
        self._launch()

    def use_credentials(self, username: str, password: str) -> None:
        """Sign in for this session only (when no sign-in is stored). Not saved."""
        self._credentials = Credentials(username, password, "entered for this session")
        self._launch()

    def _launch(self) -> None:
        self._stop_poller()
        credentials = self._credentials
        client = self._client_factory(self.url, credentials.username, credentials.password)
        self._number += 1
        poller = _Poller(client, self.interval, self._number)
        poller.received.connect(self._received)
        poller.failed.connect(self._failed)
        poller.rejected.connect(self._rejected)
        poller.finished.connect(self._forget_stopped)
        self._poller = poller
        self._set(CONNECTING, "Connecting to the greenhouse…")
        poller.start()

    def stop(self) -> None:
        self._stop_poller()
        self._set(STOPPED, "Live readings are paused.")

    def _stop_poller(self) -> None:
        """The poller finishes a request in progress on its own; the window is not held up."""
        poller, self._poller = self._poller, None
        if poller is not None:
            poller.stop()
            self._stopping.append(poller)

    def _forget_stopped(self) -> None:
        self._stopping = [poller for poller in self._stopping if poller.isRunning()]

    def shut_down(self) -> None:
        """On close: stop reading and wait for a request in progress (at most the
        network time-out) so no thread outlives the window."""
        self._clock.stop()
        self._stop_poller()
        for poller in self._stopping:
            poller.wait()
        self._stopping.clear()

    def set_interval(self, seconds: float) -> None:
        self.interval = float(min(max(seconds, MIN_INTERVAL), MAX_INTERVAL))
        if self._poller is not None:
            self._poller.interval = self.interval

    @property
    def running(self) -> bool:
        return self._poller is not None

    # ---- what the poller reports ---------------------------------------------------

    def _current(self, number: int) -> bool:
        return self._poller is not None and number == self._poller.number

    def _received(self, number: int, snapshot: LiveSnapshot) -> None:
        if not self._current(number):
            return
        self.record(snapshot)
        self._set(LIVE, "")

    def record(self, snapshot: LiveSnapshot) -> None:
        """Keep a reading as the latest, and its numbers for the trend lines."""
        self.last_snapshot = snapshot
        self.last_success = time.monotonic()
        for item in snapshot.fields:
            if isinstance(item.value, (int, float)) and not isinstance(item.value, bool) \
                    and item.value == item.value:
                self.history.setdefault(item.source, deque(maxlen=HISTORY_POINTS)).append(
                    (snapshot.received, float(item.value)))
        self._keep(snapshot)

    def _keep(self, snapshot: LiveSnapshot) -> None:
        """Write the reading's numbers to the database (live_readings)."""
        if self.store is None:
            return
        from ..data.schema import SENSORS
        values = {}
        for sensor in SENSORS:
            try:
                item = snapshot.by_source(sensor.source)
            except KeyError:
                continue
            value = item.value
            if item.state == STATE_OK and isinstance(value, (int, float)) and not isinstance(value, bool):
                values[sensor.name] = float(value)
        try:
            self.store.save_live(snapshot.received, values)
        except Exception:          # the database being busy must never stop the live view
            pass

    def _failed(self, number: int, message: str, retry_in: float) -> None:
        if not self._current(number):
            return
        self.retry_in = retry_in
        self._set(RETRYING, message)

    def _rejected(self, number: int, message: str) -> None:
        if not self._current(number):
            return
        self._stop_poller()
        source = self._credentials.source if self._credentials else ""
        self._set(REJECTED, f"{message} Check the sign-in in the {source or '.env file'}, "
                            "then choose Retry.")

    def _set(self, state: str, message: str) -> None:
        self.state, self.message = state, message
        self.changed.emit()


def received_text(moment: datetime) -> str:
    today = datetime.now().date()
    return f"{moment:%H:%M:%S}" if moment.date() == today else f"{moment:%d %b %Y, %H:%M:%S}"


def age_text(seconds: float | None) -> str:
    if seconds is None:
        return ""
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds} s"
    if seconds < 3600:
        return f"{seconds // 60} min {seconds % 60} s"
    return f"{seconds // 3600} h {seconds % 3600 // 60} min"
