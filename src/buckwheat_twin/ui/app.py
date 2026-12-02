"""Start the desktop application."""

from __future__ import annotations

import os
import sys

from pathlib import Path

from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from ..config import load_settings
from ..data import DatasetError
from . import theme
from .main_window import MainWindow
from .session import load_session
from .widgets import set_motion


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


def run() -> int:
    settings = load_settings()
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
    system = theme.system_theme(application)
    theme.apply(application, system)
    try:
        session = load_session(settings)
    except DatasetError as error:
        QMessageBox.critical(None, "Dataset not found",
                             f"{error}\n\nCheck the folders in config.toml, "
                             "or put the dataset in the project's dataset folder.")
        return 1
    chosen = theme.saved_theme(session.store) or system     # the last choice, else Windows'
    if chosen != system:
        theme.apply(application, chosen)
    window = MainWindow(session)
    window.show()
    window.start_live()      # signs in by itself in the background; never holds up the window
    return application.exec()
