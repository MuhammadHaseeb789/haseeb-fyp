"""Start the desktop application."""

from __future__ import annotations

import os
import sys
import threading

from pathlib import Path

from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from ..config import load_settings
from ..data import DatasetError


def prepare_web_engine(rendering: str) -> None:
    """Everything that must happen before the application object exists: the
    embedded browser shares graphics with the window, serves its own
    addresses, and is told how to draw."""
    from ..viewer import rendering as modes
    from ..viewer.scheme import register_scheme

    modes.apply(rendering)
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    register_scheme()


def prepare_scaling(scaling: str) -> None:
    """The interface is designed in screen pixels (a 1920 x 1080 layout). With
    "design" it is drawn 1:1 whatever Windows' display scaling (125 % would
    otherwise make every font, icon and card a quarter larger and crowd the
    pages); with "windows" Windows' scaling is followed. Must run before the
    application object exists."""
    if scaling != "windows":
        os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")


ICON = Path(__file__).with_name("app_icon.ico")
APP_ID = "BuckwheatTwin.DigitalTwin"


def prepare_taskbar() -> None:
    """On Windows, group the window under its own taskbar entry with the app's icon
    (rather than under Python's)."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except (AttributeError, OSError):
            pass


def bring_down_cloud_data(settings):
    """Start fetching the sensor files the Pi has uploaded to the cloud copy since the
    last start (a few seconds at most; photos follow in the background). The download
    runs while the rest of the application loads. Returns a function that waits for
    it, with a note on screen if it is still going, and gives the report (None when
    no cloud copy is set up)."""
    from ..data import cloud
    try:
        config = cloud.load_cloud_config(settings.project_root, dict(settings.cloud))
    except ValueError as error:
        report = cloud.SyncReport(error=str(error))
        return lambda: report
    if config is None:
        return lambda: None
    outcome: dict = {}

    def fetch() -> None:
        try:
            outcome["report"] = cloud.sync_at_start(settings)
        except BaseException as error:          # raised again where the report is wanted
            outcome["error"] = error

    worker = threading.Thread(target=fetch, name="cloud-at-start", daemon=True)
    worker.start()

    def wait():
        if worker.is_alive():
            from PySide6.QtWidgets import QLabel

            from . import theme
            note = QLabel("  Bringing the newest greenhouse data down from the cloud…  ")
            note.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
            note.setMinimumHeight(56)
            theme.style(note)
            note.show()
            QApplication.processEvents()
            try:
                worker.join()
            finally:
                note.close()
        if "error" in outcome:
            raise outcome["error"]
        return outcome.get("report")
    return wait


def run() -> int:
    settings = load_settings()
    cloud_report = bring_down_cloud_data(settings)      # downloads while the rest loads
    from . import theme
    from .main_window import MainWindow
    from .session import load_session
    from .widgets import set_motion
    prepare_scaling(settings.scaling)
    prepare_web_engine(settings.rendering)
    prepare_taskbar()

    application = QApplication.instance() or QApplication(sys.argv)
    application.setApplicationName("Buckwheat Digital Twin")
    if ICON.is_file():
        application.setWindowIcon(QIcon(str(ICON)))
    application.setStyle("Fusion")       # every control is drawn from the theme's palette
    application.setFont(theme.application_font(theme.load_fonts()))
    set_motion(settings.animations)
    theme.windows_only()
    system = theme.system_theme(application)
    theme.apply(application, system)
    first_sync = cloud_report()
    try:
        session = load_session(settings)
    except DatasetError as error:
        box = QMessageBox(QMessageBox.Icon.Critical, "Dataset not found",
                          f"{error}\n\nCheck the folders in config.toml, "
                          "or put the dataset in the project's dataset folder.",
                          QMessageBox.StandardButton.Ok)
        theme.style(box).exec()
        return 1
    chosen = theme.saved_theme(session.store) or system     # the last choice, else Windows'
    if chosen != system:
        theme.apply(application, chosen)
    from .cloud_feed import CloudFeed
    window = MainWindow(session, cloud_feed=CloudFeed(settings, first_sync))
    window.show()
    window.start_live()      # signs in by itself in the background; never holds up the window
    return application.exec()
