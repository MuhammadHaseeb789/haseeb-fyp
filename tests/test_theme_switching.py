"""The theme carried by the main window itself (as the application runs it), and
theme refreshes that wait until a hidden page is shown."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from buckwheat_twin.ui import theme


@pytest.fixture
def application():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def windows_only(monkeypatch):
    monkeypatch.setattr(theme, "_application_wide", True)
    theme.windows_only()
    yield
    monkeypatch.setattr(theme, "_application_wide", True)


def test_a_followed_window_switches_theme_without_the_application_sheet(application, windows_only):
    before = application.styleSheet()
    theme.apply(application, theme.LIGHT)
    window = QWidget()
    theme.follow(window)
    layout = QVBoxLayout(window)
    muted = QLabel("muted")
    muted.setObjectName("muted")
    layout.addWidget(muted)
    window.show()
    application.processEvents()
    assert window.styleSheet() == theme.build_style_sheet(theme.PALETTES[theme.LIGHT])
    light = muted.palette().color(muted.foregroundRole()).name()
    assert light == theme.qcolor(theme.PALETTES[theme.LIGHT].mu).name()

    theme.apply(application, theme.DARK)
    application.processEvents()
    assert window.styleSheet() == theme.build_style_sheet(theme.PALETTES[theme.DARK])
    assert muted.palette().color(muted.foregroundRole()).name() == \
        theme.qcolor(theme.PALETTES[theme.DARK].mu).name()
    assert application.styleSheet() == before            # the application's own sheet is left alone
    window.close()


def test_a_hidden_page_refreshes_when_it_is_shown(application, windows_only):
    host = QWidget()
    host.show()
    page = QWidget(host)
    page.hide()
    calls = []
    theme.on_change_when_shown(page, lambda: calls.append(theme.current().name))
    theme.apply(application, theme.LIGHT)
    theme.apply(application, theme.DARK)
    assert calls == []                                    # out of sight: nothing yet
    page.show()
    application.processEvents()
    assert calls == [theme.DARK]                          # caught up once, with the current theme
    theme.apply(application, theme.LIGHT)
    assert calls == [theme.DARK, theme.LIGHT]             # on screen: straight away
    host.close()
