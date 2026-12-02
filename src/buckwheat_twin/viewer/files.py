"""Which file an address inside the embedded browser refers to."""

from __future__ import annotations

from pathlib import Path

WEB_ROOT = Path(__file__).resolve().parent / "web"
MIME_TYPES = {".html": b"text/html", ".js": b"text/javascript", ".json": b"application/json",
              ".glb": b"model/gltf-binary", ".css": b"text/css"}
DEFAULT_MIME_TYPE = b"application/octet-stream"


def resolve_request(roots: dict[str, Path], host: str, path: str) -> Path | None:
    """The file for twin://<host>/<path>, or None if it is missing or outside
    the folder that host is allowed to serve."""
    root = roots.get(host)
    if root is None:
        return None
    root = Path(root).resolve()
    target = (root / path.lstrip("/")).resolve()
    if root not in target.parents:
        return None
    return target if target.is_file() else None
