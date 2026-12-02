"""A sign-in box for the greenhouse dashboard, used only when no sign-in is
stored in the .env file. What is typed is used for this session and never saved."""

from __future__ import annotations

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit,
                               QVBoxLayout)


class SignInDialog(QDialog):
    def __init__(self, url: str, username: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sign in to the greenhouse dashboard")
        self.setMinimumWidth(380)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)
        note = QLabel(f"No sign-in is stored for {url}. What you enter here is used until the "
                      "application closes and is not saved. To connect automatically, put "
                      "GREENHOUSE_USERNAME and GREENHOUSE_PASSWORD in the .env file.")
        note.setObjectName("caption")
        note.setWordWrap(True)
        layout.addWidget(note)
        form = QFormLayout()
        self.username = QLineEdit(username)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Username", self.username)
        form.addRow("Password", self.password)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        self._ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self._ok.setText("Sign in")
        self._ok.setObjectName("primary")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.username.textChanged.connect(self._check)
        self.password.textChanged.connect(self._check)
        self._check()

    def _check(self) -> None:
        self._ok.setEnabled(bool(self.username.text().strip() and self.password.text()))
