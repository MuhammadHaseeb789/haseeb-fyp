"""The embedded browser that draws the 3D bed, wrapped in a small interface.

The rest of the application only uses: widget, show_state(), reset_view()
and the message signal. Tests replace it with a stand-in that needs no
browser.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView

from .scheme import SCHEME, WEB_ROOT, FolderHandler

MESSAGE_PREFIX = "TWIN:"
PAGE_ADDRESS = "twin://app/viewer.html"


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
        self._page.message.connect(self.message)
        self.widget.setPage(self._page)
        self.widget.setContextMenuPolicy(self.widget.contextMenuPolicy().NoContextMenu)
        self._page.load(QUrl(PAGE_ADDRESS))

    def show_state(self, library_key: str, soil_file: str, state_file: str,
                   next_file: str | None) -> None:
        base = f"twin://library/{library_key}/"
        arguments = [base + soil_file, base + state_file, base + next_file if next_file else None]
        self._page.runJavaScript(f"window.twin && window.twin.show(...{json.dumps(arguments)});")

    def reset_view(self) -> None:
        self._page.runJavaScript("window.twin && window.twin.resetView();")

    def shut_down(self) -> None:
        """Release the browser page before the application exits."""
        self.widget.setPage(None)
        self._page.deleteLater()
