"""Where the greenhouse dashboard sign-in comes from.

The Live dashboard signs in by itself, so nobody types a password when the
application opens. The username and password are read, in this order, from:

  1. the environment variables GREENHOUSE_USERNAME and GREENHOUSE_PASSWORD
  2. a file named .env in the project folder (or next to BuckwheatTwin.exe),
     with lines such as GREENHOUSE_USERNAME=... ; .gitignore keeps it out of Git

They are never part of the source code, config.toml, the database or a log.
See .env.example for the file's layout.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ENV_FILE_NAME = ".env"
USERNAME_KEY = "GREENHOUSE_USERNAME"
PASSWORD_KEY = "GREENHOUSE_PASSWORD"


@dataclass(frozen=True)
class Credentials:
    username: str
    password: str = ""
    source: str = ""           # where they were found, for the status line

    def __repr__(self) -> str:                  # never shows the password
        return f"Credentials(username={self.username!r}, source={self.source!r})"


def read_env_file(path: Path) -> dict[str, str]:
    """KEY=VALUE lines; blank lines and # comments are skipped, quotes removed."""
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return values
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        values[key] = value
    return values


def load_credentials(project_root: Path, environment: dict | None = None) -> Credentials | None:
    """The dashboard sign-in, or None when it has not been set up."""
    environment = os.environ if environment is None else environment
    username, password = environment.get(USERNAME_KEY, ""), environment.get(PASSWORD_KEY, "")
    if username and password:
        return Credentials(username, password, "environment variables")
    stored = read_env_file(Path(project_root) / ENV_FILE_NAME)
    username, password = stored.get(USERNAME_KEY, ""), stored.get(PASSWORD_KEY, "")
    if username and password:
        return Credentials(username, password, f"{ENV_FILE_NAME} file")
    return None
