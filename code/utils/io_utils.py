"""Small I/O utilities used across the thesis artefact.

This module is intentionally minimal:
- stable timestamp formatting (UTC, ISO-8601)
- helpers to write JSON with deterministic formatting
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def now_utc_iso() -> str:
    """Return the current UTC time as an ISO-8601 string (no microseconds)."""

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def ensure_dirs(out_dir: str | Path, *, create_figures_dir: bool = True) -> Path:
    """Ensure that a run output directory (and optional subdirs) exist.

    Args:
        out_dir: Base output directory to create.
        create_figures_dir: If True, also create `<out_dir>/figures`.

    Returns:
        The base output directory as a `Path` object.
    """

    p = Path(out_dir)
    p.mkdir(parents=True, exist_ok=True)
    if create_figures_dir:
        (p / "figures").mkdir(parents=True, exist_ok=True)
    return p


def ensure_parent_dir(path: str | Path) -> Path:
    """Ensure `path.parent` exists and return `path` as a `Path` object."""

    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def write_json(path: str | Path, data: Any) -> None:
    """Write `data` to `path` as pretty-printed JSON (UTF-8, stable key order)."""

    p = ensure_parent_dir(path)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def read_text(path: str | Path) -> str:
    """Read a UTF-8 text file and return its content as string."""

    return Path(path).read_text(encoding="utf-8")

