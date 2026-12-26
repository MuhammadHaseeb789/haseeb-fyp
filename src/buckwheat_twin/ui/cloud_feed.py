"""The cloud copy (Cloudflare R2) while the application runs.

When the application starts, app.py brings the newest sensor files down from the
cloud before the data is loaded. After that this feed checks the bucket every
`interval_minutes` (30 by default) in a background thread: it downloads new or
grown day files and the photos the [cloud] photos setting asks for. When a check
brings down newer readings than the ones loaded, the cloud button in the
navigation capsule says so; clicking it restarts the application to load them.
See data/cloud.py for what is downloaded and where it is kept.
"""

from __future__ import annotations

import sys
import time
from datetime import datetime

from PySide6.QtCore import QObject, QProcess, QThread, QTimer, Signal

from ..data import cloud

OFF, CHECKING, SYNCED, FAILED = "off", "checking", "synced", "failed"
PHOTO_SECONDS = 600            # one background check spends at most this long on photos


class _Worker(QThread):
    done = Signal(object, object)

    def __init__(self, sync: cloud.CloudSync):
        super().__init__()
        self.sync = sync

    def run(self) -> None:
        data = self.sync.sync_data()
        photos = cloud.SyncReport() if data.error else \
            self.sync.sync_photos(deadline=time.monotonic() + PHOTO_SECONDS)
        self.done.emit(data, photos)


class CloudFeed(QObject):
    changed = Signal()

    def __init__(self, settings, first: cloud.SyncReport | None = None):
        super().__init__()
        self.settings = settings
        self.state, self.text, self.error = OFF, "", ""
        self.newest_day = ""
        self.new_data = False          # newer readings were downloaded after the data was loaded
        self.last_check: datetime | None = None
        self.photos_waiting = 0
        self._worker: _Worker | None = None
        self.sync: cloud.CloudSync | None = None
        try:
            self.config = cloud.load_cloud_config(settings.project_root, dict(settings.cloud))
        except ValueError as error:
            self.config, self.error, self.state = None, str(error), FAILED
        if self.config is not None:
            try:
                self.sync = cloud.CloudSync(self.config, settings.app_data, settings.image_root)
            except cloud.CloudError as error:
                self.error, self.state = str(error), FAILED
        self._timer = QTimer(self)
        if self.config is not None:
            self._timer.setInterval(int(self.config.interval_minutes * 60_000))
        self._timer.timeout.connect(self.check)
        if first is not None:
            self._record(first, cloud.SyncReport(), at_start=True)
        self._describe()

    @property
    def enabled(self) -> bool:
        return self.config is not None

    def start(self) -> None:
        if self.sync is None:
            return
        self._timer.start()
        QTimer.singleShot(4000, self.check)       # photos and anything newer, soon after opening

    def stop(self) -> None:
        self._timer.stop()

    def check(self) -> None:
        """Check the bucket now, in the background."""
        if self.sync is None or (self._worker is not None and self._worker.isRunning()):
            return
        self.state = CHECKING
        self._describe()
        self._worker = _Worker(self.sync)
        self._worker.done.connect(lambda data, photos: self._record(data, photos))
        self._worker.start()

    def _record(self, data: cloud.SyncReport, photos: cloud.SyncReport, at_start: bool = False) -> None:
        self.last_check = datetime.now()
        self.error = data.error or photos.error
        self.state = FAILED if self.error else SYNCED
        self.newest_day = data.newest_day or self.newest_day
        self.photos_waiting = photos.photos_waiting
        if data.sensor_files and not at_start:
            self.new_data = True
        self._describe()

    def _describe(self) -> None:
        if self.config is None:
            self.text = self.error or "No cloud copy set up"
        elif self.state == CHECKING:
            self.text = "Checking the cloud copy…"
        elif self.state == FAILED:
            self.text = f"Cloud copy: {self.error}"
        elif self.last_check is None:
            self.text = "Cloud copy: not checked yet"
        else:
            newest = self.newest_day.replace("/", "-") if self.newest_day else "–"
            lines = [f"Cloud copy checked at {self.last_check:%H:%M}; newest day file {newest}"]
            if self.photos_waiting:
                lines.append(f"{self.photos_waiting:,} photos still to download")
            if self.new_data:
                lines.append("Newer readings were downloaded: restart to load them")
            self.text = "\n".join(lines)
        self.changed.emit()


def restart_application() -> None:
    """Start the application again (to load newly downloaded data) and close this one."""
    from PySide6.QtWidgets import QApplication

    if getattr(sys, "frozen", False):
        program, arguments = sys.executable, sys.argv[1:]
    else:
        original = getattr(sys, "orig_argv", None) or [sys.executable, *sys.argv]
        program, arguments = sys.executable, list(original[1:])
    QProcess.startDetached(program, arguments)
    QApplication.quit()
