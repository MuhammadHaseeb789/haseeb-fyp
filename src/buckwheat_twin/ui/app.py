"""Start the desktop application."""

from __future__ import annotations

import sys

from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QMessageBox

from ..config import load_settings
from ..data import DatasetError
from . import theme
from .main_window import MainWindow
from .session import load_session


def prepare_web_engine(rendering: str) -> None:
    """Everything that must happen before the application object exists: the
    embedded browser shares graphics with the window, serves its own
    addresses, and is told how to draw."""
    from ..viewer import rendering as modes
    from ..viewer.scheme import register_scheme

    modes.apply(rendering)
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    register_scheme()


def run() -> int:
    settings = load_settings()
    prepare_web_engine(settings.rendering)

    application = QApplication.instance() or QApplication(sys.argv)
    application.setApplicationName("Buckwheat Digital Twin")
    try:        # the interface is designed in a light theme; keep it in Windows dark mode
        application.styleHints().setColorScheme(Qt.ColorScheme.Light)
    except AttributeError:
        pass
    application.setFont(QFont(theme.FONT_FAMILY, 10))
    application.setStyleSheet(theme.STYLE_SHEET)
    theme.configure_charts()
    try:
        session = load_session(settings)
    except DatasetError as error:
        QMessageBox.critical(None, "Dataset not found",
                             f"{error}\n\nCheck the folders in config.toml, "
                             "or put the dataset in the project's dataset folder.")
        return 1
    window = MainWindow(session)
    window.show()
    return application.exec()
