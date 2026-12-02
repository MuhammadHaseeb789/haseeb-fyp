"""The embedded browser that draws the 3D bed, wrapped in a small interface.

The rest of the application only uses: widget, show_state(), reset_view(),
set_view(), set_auto_rotate(), set_theme() and the message signal. Tests replace it with a stand-in that needs no
browser.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QColor
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView

from .scheme import SCHEME, WEB_ROOT, FolderHandler

MESSAGE_PREFIX = "TWIN:"
PAGE_ADDRESS = "twin://app/viewer.html"
START_TIMEOUT_MS = 25000          # longer than the page's own 15-second check


class _Page(QWebEnginePage):
    message = Signal(dict)

    def javaScriptConsoleMessage(self, level, text, line, source) -> None:
        if text.startswith(MESSAGE_PREFIX):
            try:
                self.message.emit(json.loads(text[len(MESSAGE_PREFIX):]))
            except ValueError:
                pass
        else:                                   # keep script problems visible
            print(f"[3D view] {text} ({source}:{line})", file=sys.stderr)


class WebBridge(QObject):
    message = Signal(dict)       # {"type": "ready" | "shown" | "error", ...}

    def __init__(self, library_root: Path, parent=None):
        super().__init__(parent)
        profile = QWebEngineProfile.defaultProfile()
        self._handler = FolderHandler({"app": WEB_ROOT, "library": Path(library_root)}, self)
        profile.installUrlSchemeHandler(SCHEME, self._handler)
        self.widget = QWebEngineView()
        self._page = _Page(profile, self.widget)
        self._page.message.connect(self._from_page)
        self._page.loadFinished.connect(self._loaded)
        self._page.renderProcessTerminated.connect(self._render_process_ended)
        self.widget.setPage(self._page)
        self.widget.setContextMenuPolicy(self.widget.contextMenuPolicy().NoContextMenu)
        self._heard_from_page = False
        self._watchdog = QTimer(self)
        self._watchdog.setSingleShot(True)
        self._watchdog.timeout.connect(self._no_answer)
        self._watchdog.start(START_TIMEOUT_MS)
        self._page.load(QUrl(PAGE_ADDRESS))

    # ---- problems the page cannot report itself ----------------------------------

    def _from_page(self, message: dict) -> None:
        self._heard_from_page = True
        self.message.emit(message)

    def _loaded(self, ok: bool) -> None:
        if not ok:
            self.message.emit({"type": "error", "message": "the 3D page could not be loaded"})

    def _render_process_ended(self, status, exit_code: int) -> None:
        if status == QWebEnginePage.RenderProcessTerminationStatus.NormalTerminationStatus:
            return                                  # the page was closed on purpose
        name = getattr(status, "name", str(status))
        self.message.emit({"type": "error", "message": f"the browser process that draws the 3D "
                           f"view stopped ({name}, exit code {exit_code})"})

    def _no_answer(self) -> None:
        if not self._heard_from_page:
            self.message.emit({"type": "error", "message": "the 3D view did not answer within "
                               f"{START_TIMEOUT_MS // 1000} seconds"})

    def show_state(self, library_key: str, soil_file: str, state_file: str,
                   next_file: str | None) -> None:
        base = f"twin://library/{library_key}/"
        arguments = [base + soil_file, base + state_file, base + next_file if next_file else None]
        self._page.runJavaScript(f"window.twin && window.twin.show(...{json.dumps(arguments)});")

    def reset_view(self) -> None:
        self._page.runJavaScript("window.twin && window.twin.resetView();")

    def set_view(self, name: str) -> None:
        """Move the camera to a named view: home, front, side or top."""
        self._page.runJavaScript(f"window.twin && window.twin.setView({json.dumps(name)});")

    def set_auto_rotate(self, on: bool) -> None:
        self._page.runJavaScript(f"window.twin && window.twin.setAutoRotate({json.dumps(bool(on))});")

    def set_theme(self, colours: dict, motion: bool) -> None:
        """Colours of the 3D scene's background and overlays (keys: center, edge, ink,
        muted, card, line, orange, hover), and whether camera moves are eased."""
        arguments = json.dumps([colours, bool(motion)])
        self._page.runJavaScript(f"window.twin && window.twin.setTheme(...{arguments});")
        self.widget.page().setBackgroundColor(QColor(colours.get("edge", "#000000")))

    def shut_down(self) -> None:
        """Release the browser page before the application exits."""
        self._watchdog.stop()
        self._page.renderProcessTerminated.disconnect(self._render_process_ended)
        self.widget.setPage(None)
        self._page.deleteLater()
