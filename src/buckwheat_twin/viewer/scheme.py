"""Serve the viewer page and the plant libraries to the embedded browser.

Web pages opened straight from disk are not allowed to load script modules
or model files. So the application answers addresses of its own:

    twin://app/viewer.html              the files in viewer/web
    twin://library/optimal/state_04.glb the exported plant libraries

Nothing is sent over the network and no port is opened.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QFile, QIODevice
from PySide6.QtWebEngineCore import (QWebEngineUrlRequestJob, QWebEngineUrlScheme,
                                     QWebEngineUrlSchemeHandler)

from .files import DEFAULT_MIME_TYPE, MIME_TYPES, WEB_ROOT, resolve_request  # noqa: F401

SCHEME = b"twin"


def register_scheme() -> None:
    """Must be called before the QApplication is created."""
    if QWebEngineUrlScheme.schemeByName(SCHEME).name():
        return
    scheme = QWebEngineUrlScheme(SCHEME)
    scheme.setSyntax(QWebEngineUrlScheme.Syntax.Host)
    scheme.setFlags(QWebEngineUrlScheme.Flag.SecureScheme
                    | QWebEngineUrlScheme.Flag.LocalAccessAllowed
                    | QWebEngineUrlScheme.Flag.CorsEnabled
                    | QWebEngineUrlScheme.Flag.FetchApiAllowed)
    QWebEngineUrlScheme.registerScheme(scheme)


class FolderHandler(QWebEngineUrlSchemeHandler):
    def __init__(self, roots: dict[str, Path], parent=None):
        super().__init__(parent)
        self._roots = roots

    def requestStarted(self, job: QWebEngineUrlRequestJob) -> None:
        url = job.requestUrl()
        target = resolve_request(self._roots, url.host(), url.path())
        if target is None:
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
            return
        file = QFile(str(target), job)          # closed and deleted with the request
        if not file.open(QIODevice.OpenModeFlag.ReadOnly):
            job.fail(QWebEngineUrlRequestJob.Error.RequestFailed)
            return
        job.reply(MIME_TYPES.get(target.suffix.lower(), DEFAULT_MIME_TYPE), file)
