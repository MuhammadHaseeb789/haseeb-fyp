"""A small web server inside the application for the walk-in 3D greenhouse.

The 3D greenhouse (web_twin3d: the polycarbonate house, door, exhaust fans,
grow light, every sensor at its place and the plant bed in the round basin)
is a web page. The application serves it on this computer only
(127.0.0.1, a free port) and answers the page's questions from its own data:

  /api/live     the latest live reading, from the application's live feed
  /api/history  the live readings of the last hour, for the sensor charts
  /api/config   sowing date and sensor descriptions
  /api/growth   the plants to show: day, stage, height, leaves, branches and
                the bed's growth stage, from the growth model for the day
                chosen on the 3D page (today by default)

Sign-in requests from the page are refused: the application's own live feed
holds the connection, and no password ever passes through this server.
"""

from __future__ import annotations

import json
import math
import threading
import time
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def _clean(value):
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    return value


class TwinData:
    """What the server hands out; set from the Qt thread, read by the server threads."""

    def __init__(self):
        self.lock = threading.Lock()
        self.live: dict = {"state": "starting", "message": "", "host": "", "interval": 5,
                           "received": None, "age": None, "data": None, "can_sign_in": False,
                           "sign_in_source": "the application"}
        self.history: list = []
        self.config: dict = {"sowing_date": None, "sensors": [], "thresholds": {}, "interval": 5,
                             "history_minutes": 60}
        self.growth: dict = {}

    def set(self, **values) -> None:
        with self.lock:
            for key, value in values.items():
                setattr(self, key, _clean(value))

    def get(self, name: str):
        with self.lock:
            return getattr(self, name)


class _Handler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript",
                      ".mjs": "text/javascript", ".glb": "model/gltf-binary", ".json": "application/json",
                      ".wasm": "application/wasm"}

    def __init__(self, *args, data: TwinData, **kwargs):
        self.data = data
        super().__init__(*args, **kwargs)

    def log_message(self, fmt, *args):     # quiet
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _json(self, payload, status=HTTPStatus.OK):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/api/live"):
            live = dict(self.data.get("live"))
            if live.get("received_at"):
                live["age"] = round(time.time() - live.pop("received_at"), 1)
            return self._json(live)
        if self.path.startswith("/api/history"):
            minutes = 60
            if "minutes=" in self.path:
                try:
                    minutes = max(1, min(60, int(self.path.split("minutes=")[1].split("&")[0])))
                except ValueError:
                    pass
            cutoff = time.time() - minutes * 60
            points = [p for p in self.data.get("history") if p["t"] >= cutoff]
            return self._json({"points": points})
        if self.path.startswith("/api/config"):
            return self._json(self.data.get("config"))
        if self.path.startswith("/api/growth"):
            return self._json(self.data.get("growth"))
        if self.path.startswith("/api/"):
            return self._json({"error": "unknown"}, HTTPStatus.NOT_FOUND)
        return super().do_GET()

    def do_POST(self):
        return self._json({"ok": False, "message": "The desktop application holds the live connection."},
                          HTTPStatus.FORBIDDEN)


class GreenhouseServer:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.data = TwinData()
        handler = partial(_Handler, directory=str(self.folder), data=self.data)
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self._server.daemon_threads = True
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._server.server_address[1]}/index.html?embed=1"

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()


def find_web_twin(project_root: Path) -> Path | None:
    for folder in (Path(project_root) / "web_twin3d", Path(project_root) / "assets" / "web_twin3d"):
        if (folder / "index.html").is_file() and (folder / "assets" / "greenhouse.glb").is_file():
            return folder
    return None
