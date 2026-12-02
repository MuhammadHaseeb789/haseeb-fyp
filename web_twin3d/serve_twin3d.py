"""Local server for the 3D greenhouse walk-through (web_twin3d).

    python web_twin3d/serve_twin3d.py            (from the project folder)
    or double-click START_3D_TWIN.bat

What it does
------------
* Serves the three.js page at http://127.0.0.1:8765 (this computer only).
  With --phone it also listens on the local network so a phone (Phone VR /
  Gear VR) can open it; from other devices sign-in, sign-out and refresh are
  refused, so a password is never sent over the network.
* Reads the live sensors from the greenhouse Raspberry Pi exactly like the
  desktop application: the SAME dashboard address (config.toml [live] url or
  the built-in default), the SAME sign-in (GREENHOUSE_USERNAME and
  GREENHOUSE_PASSWORD from the environment or the project's .env file, read
  by buckwheat_twin.live.credentials) and the SAME client
  (buckwheat_twin.live.GreenhouseClient: POST /login, GET /api/sensors).
  So once the desktop app connects by itself, this page does too - no
  sign-in in the browser.
* The username and password stay inside this Python process. They are never
  sent to the browser, written to a file or printed. If no sign-in is stored,
  the page shows a sign-in box; what is typed there is kept in memory only
  until this server stops (same rule as the desktop app).
* Keeps the last 60 minutes of readings in memory for the trend charts.
* Reads (read-only) the sowing date the desktop app stores, so the page can
  show today's growth stage.

Nothing is written to the Pi, the dataset or the application database.
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import os
import sqlite3
import sys
import threading
import time
import webbrowser
from datetime import datetime
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
HISTORY_MINUTES = 60


def find_project_root() -> Path:
    override = os.environ.get("BUCKWHEAT_TWIN_ROOT")
    if override:
        return Path(override).resolve()
    for candidate in (HERE.parent, HERE.parent.parent, Path.cwd()):
        if (candidate / "src" / "buckwheat_twin").is_dir():
            return candidate
    return HERE.parent


PROJECT_ROOT = find_project_root()
sys.path.insert(0, str(PROJECT_ROOT / "src"))

try:   # the desktop application's own modules
    from buckwheat_twin.config import load_settings
    from buckwheat_twin.data.schema import SENSORS
    from buckwheat_twin.live import GreenhouseClient, LiveError, SignInRejected
    from buckwheat_twin.live.credentials import load_credentials
    IMPORT_ERROR = ""
except Exception as error:     # page still works for 3D + growth without live data
    load_settings = SENSORS = GreenhouseClient = load_credentials = None
    LiveError = SignInRejected = Exception
    IMPORT_ERROR = f"{type(error).__name__}: {error}"


def _clean(value):
    """JSON-safe copy (NaN -> None)."""
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return value


class LiveFeed:
    """Polls the Pi in a background thread, like the desktop Live page."""

    def __init__(self):
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.settings = None
        self.client = None
        self.source = ""            # where the sign-in came from (never the values)
        self.state = "starting"     # starting | no_credentials | connecting | live | error | rejected | unavailable
        self.message = ""
        self.latest = None          # (epoch seconds, payload)
        self.last_try = None
        self.history = collections.deque()
        self.interval = 5.0
        self.url = ""
        self.thresholds = {}
        self.sowing_date = None

        if IMPORT_ERROR:
            self.state, self.message = "unavailable", (
                "The desktop application's modules could not be loaded (" + IMPORT_ERROR +
                "). Run this with the project's Python (the one that runs the desktop app).")
            return
        try:
            self.settings = load_settings(PROJECT_ROOT)
            self.interval = max(2.0, float(self.settings.live_interval))
            self.url = self.settings.live_url
            self.thresholds = {key: [low, high] for key, low, high in self.settings.thresholds}
        except Exception as error:
            self.state, self.message = "unavailable", f"config.toml could not be read: {error}"
            return
        self.sowing_date = self._read_sowing_date()
        credentials = load_credentials(PROJECT_ROOT)
        if credentials is None:
            self.state = "no_credentials"
            self.message = ("No sign-in stored (.env GREENHOUSE_USERNAME / GREENHOUSE_PASSWORD). "
                            "Sign in on the page; it is kept in memory only.")
        else:
            self._use(credentials.username, credentials.password, credentials.source)

    def _read_sowing_date(self):
        path = Path(self.settings.app_data) / "twin.sqlite3"
        if not path.is_file():
            return None
        try:
            connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
            try:
                row = connection.execute("SELECT value FROM meta WHERE key = 'sowing_date'").fetchone()
            finally:
                connection.close()
            return row[0] if row else None
        except sqlite3.Error:
            return None

    def _use(self, username, password, source):
        with self.lock:
            if self.client is not None:
                self.client.close()
            self.client = GreenhouseClient(self.url, username, password)
            self.source = source
            self.state, self.message = "connecting", "Signing in to the greenhouse dashboard..."
        self.wake.set()

    def sign_in(self, username, password):
        if IMPORT_ERROR or self.settings is None:
            return False, self.message
        if not username or not password:
            return False, "Enter the username and password."
        self._use(username, password, "typed on the 3D page (memory only)")
        for _ in range(40):             # wait up to ~10 s for the first answer
            time.sleep(0.25)
            with self.lock:
                if self.state in ("live", "rejected", "error"):
                    break
        with self.lock:
            return self.state == "live", self.message

    def sign_out(self):
        with self.lock:
            if self.client is not None:
                self.client.close()
            self.client = None
            self.state, self.message = "no_credentials", "Signed out. Sign in to see live values."

    def refresh(self):
        self.wake.set()

    def run(self):
        while True:
            with self.lock:
                client = self.client
                active = client is not None and self.state != "rejected"
            if active:
                self.last_try = time.time()
                try:
                    payload = client.fetch()
                    now = time.time()
                    with self.lock:
                        if client is self.client:
                            self.latest = (now, _clean(payload))
                            self.history.append(self.latest)
                            cutoff = now - HISTORY_MINUTES * 60
                            while self.history and self.history[0][0] < cutoff:
                                self.history.popleft()
                            self.state, self.message = "live", ""
                except SignInRejected as error:
                    with self.lock:
                        self.state, self.message = "rejected", str(error)
                except LiveError as error:
                    with self.lock:
                        self.state, self.message = "error", str(error)
                except Exception as error:     # never let the thread die
                    with self.lock:
                        self.state, self.message = "error", f"Unexpected problem ({type(error).__name__})."
            self.wake.wait(self.interval)
            self.wake.clear()

    # ---- what the page asks for -------------------------------------------------

    def status(self):
        with self.lock:
            received = self.latest[0] if self.latest else None
            return dict(
                state=self.state, message=self.message,
                host=(self.url.split("//")[-1].split("/")[0] if self.url else ""),
                sign_in_source=self.source, interval=self.interval,
                received=None if received is None else datetime.fromtimestamp(received).isoformat(timespec="seconds"),
                age=None if received is None else round(time.time() - received, 1),
                data=self.latest[1] if self.latest else None,
                can_sign_in=not IMPORT_ERROR and self.settings is not None,
            )

    def history_since(self, minutes):
        cutoff = time.time() - minutes * 60
        with self.lock:
            return [dict(t=round(t, 1), data=p) for t, p in self.history if t >= cutoff]

    def config(self):
        sensors = []
        if SENSORS:
            for s in SENSORS:
                sensors.append(dict(key=s.source, label=s.label, unit=s.unit, device=s.device,
                                    min=s.minimum, max=s.maximum, note=s.note))
        return dict(thresholds=self.thresholds, sowing_date=self.sowing_date, sensors=sensors,
                    interval=self.interval, history_minutes=HISTORY_MINUTES)


FEED: LiveFeed | None = None


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript",
                      ".mjs": "text/javascript", ".glb": "model/gltf-binary", ".json": "application/json",
                      ".wasm": "application/wasm"}

    def log_message(self, fmt, *args):      # quiet: no request log (and nothing sensitive in it)
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store" if self.path.startswith("/api/") else "max-age=60")
        super().end_headers()

    def _json(self, body, status=HTTPStatus.OK):
        data = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _local(self):
        return self.client_address[0] in ("127.0.0.1", "::1", "::ffff:127.0.0.1")

    def _same_origin(self):
        origin = self.headers.get("Origin")
        host = self.headers.get("Host", "")
        return origin is None or origin.split("//")[-1] == host

    def do_GET(self):
        if self.path.startswith("/api/live"):
            st = FEED.status()
            if not self._local():
                st = dict(st, can_sign_in=False)
            return self._json(st)
        if self.path.startswith("/api/history"):
            minutes = HISTORY_MINUTES
            if "minutes=" in self.path:
                try:
                    minutes = max(1, min(HISTORY_MINUTES, int(self.path.split("minutes=")[1].split("&")[0])))
                except ValueError:
                    pass
            return self._json(dict(points=FEED.history_since(minutes)))
        if self.path.startswith("/api/config"):
            return self._json(FEED.config())
        if self.path.startswith("/api/"):
            return self._json(dict(error="unknown"), HTTPStatus.NOT_FOUND)
        return super().do_GET()

    def do_POST(self):
        if not self._same_origin():
            return self._json(dict(error="forbidden"), HTTPStatus.FORBIDDEN)
        if not self._local():
            return self._json(dict(ok=False, message="Sign-in, sign-out and refresh work only on the computer "
                                   "running the twin server."), HTTPStatus.FORBIDDEN)
        length = int(self.headers.get("Content-Length", "0") or 0)
        body = {}
        if length:
            try:
                body = json.loads(self.rfile.read(min(length, 4096)).decode("utf-8"))
            except ValueError:
                body = {}
        if self.path == "/api/sign-in":
            ok, message = FEED.sign_in(str(body.get("username", "")).strip(), str(body.get("password", "")))
            body.clear()                                   # drop the typed password right away
            return self._json(dict(ok=ok, message=message))
        if self.path == "/api/sign-out":
            FEED.sign_out()
            return self._json(dict(ok=True))
        if self.path == "/api/refresh":
            FEED.refresh()
            return self._json(dict(ok=True))
        return self._json(dict(error="unknown"), HTTPStatus.NOT_FOUND)


def lan_addresses():
    """This computer's local-network addresses (nothing is sent anywhere)."""
    import socket
    found = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sk:
            sk.connect(("192.168.1.1", 9))          # UDP connect only picks the outgoing interface
            found.append(sk.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and ip not in found:
                found.append(ip)
    except OSError:
        pass
    return found or ["<this-computer's-IP>"]


def main():
    global FEED
    parser = argparse.ArgumentParser(description="3D greenhouse walk-through with live sensors")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--phone", action="store_true",
                        help="also listen on the local network so a phone can open the twin (Phone VR)")
    args = parser.parse_args()

    FEED = LiveFeed()
    threading.Thread(target=FEED.run, daemon=True).start()

    server = ThreadingHTTPServer(("0.0.0.0" if args.phone else "127.0.0.1", args.port),
                                 partial(Handler, directory=str(HERE)))
    url = f"http://127.0.0.1:{args.port}/"
    print("3D greenhouse twin:", url)
    if args.phone:
        print("Phone VR - open on the phone (same Wi-Fi):")
        for ip in lan_addresses():
            print(f"    http://{ip}:{args.port}/?vr=phone")
        print("    (Chrome on the phone needs this address under chrome://flags ->")
        print("     'Insecure origins treated as secure', or use Tailscale - see README_3D_TWIN.md)")
    print("Live sensors:", FEED.state, "-", FEED.message or "using the desktop app's sign-in")
    print("Close this window (or press Ctrl+C) to stop.")
    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
