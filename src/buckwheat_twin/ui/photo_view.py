"""Show one photograph without freezing the window.

Photos are decoded at reduced size on a background thread. Only the most
recent request is displayed, so dragging quickly across a day stays smooth.
"""

from __future__ import annotations

from collections import OrderedDict

from PySide6.QtCore import QObject, QRectF, QRunnable, QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QImage, QImageReader, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QLabel, QSizePolicy

DECODE_SIZE = QSize(960, 540)
CACHE_LIMIT = 48


class _Signals(QObject):
    loaded = Signal(str, QImage)


class _LoadTask(QRunnable):
    def __init__(self, path: str, signals: _Signals):
        super().__init__()
        self._path, self._signals = path, signals

    def run(self) -> None:
        reader = QImageReader(self._path)
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid():
            reader.setScaledSize(size.scaled(DECODE_SIZE, Qt.KeepAspectRatio))
        self._signals.loaded.emit(self._path, reader.read())


class PhotoView(QLabel):
    def __init__(self):
        super().__init__()
        self.setObjectName("photo")
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(320, 180)
        policy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        policy.setHeightForWidth(True)       # keep the 16:9 shape of the photos
        self.setSizePolicy(policy)
        self.setWordWrap(True)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(2)
        self._signals = _Signals()
        self._signals.loaded.connect(self._on_loaded)
        self._cache: OrderedDict[str, QPixmap] = OrderedDict()
        self._wanted: str | None = None
        self._pixmap: QPixmap | None = None
        self._delay = QTimer(self)
        self._delay.setSingleShot(True)
        self._delay.setInterval(60)
        self._delay.timeout.connect(self._start_load)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return width * 9 // 16

    def sizeHint(self) -> QSize:
        return QSize(480, 270)

    def show_message(self, text: str) -> None:
        self._wanted, self._pixmap = None, None
        self._delay.stop()
        self.setPixmap(QPixmap())
        self.setText(text)

    def show_photo(self, path: str) -> None:
        self._wanted = path
        cached = self._cache.get(path)
        if cached is not None:
            self._cache.move_to_end(path)
            self._display(cached)
        else:
            self._delay.start()

    def _start_load(self) -> None:
        if self._wanted:
            self._pool.start(_LoadTask(self._wanted, self._signals))

    def _on_loaded(self, path: str, image: QImage) -> None:
        if image.isNull():
            if path == self._wanted:
                self.show_message("This photo file could not be opened.")
            return
        pixmap = QPixmap.fromImage(image)
        self._cache[path] = pixmap
        while len(self._cache) > CACHE_LIMIT:
            self._cache.popitem(last=False)
        if path == self._wanted:
            self._display(pixmap)

    def _display(self, pixmap: QPixmap) -> None:
        self._pixmap = pixmap
        self.setText("")
        self.setPixmap(QPixmap())
        self.update()

    def paintEvent(self, event) -> None:
        if self._pixmap is None:
            super().paintEvent(event)
            return
        # The photo fills the frame (cropped evenly at the edges) inside rounded corners.
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), 12, 12)
        painter.setClipPath(clip)
        scaled = self._pixmap.size().scaled(self.size(), Qt.KeepAspectRatioByExpanding)
        x = (self.width() - scaled.width()) / 2
        y = (self.height() - scaled.height()) / 2
        painter.drawPixmap(QRectF(x, y, scaled.width(), scaled.height()), self._pixmap,
                           QRectF(self._pixmap.rect()))

    def wait_for_idle(self) -> None:
        """Used by tests: finish any background decoding."""
        if self._delay.isActive():
            self._delay.stop()
            self._start_load()
        self._pool.waitForDone()
