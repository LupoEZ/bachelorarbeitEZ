"""Project path helpers for the BachelorarbeitEZ artefact.

These helpers exist to avoid hardcoding absolute machine-specific paths and to keep all
repository-layout assumptions in one place.

Note:
This module intentionally assumes the current repo layout where Python sources live under:
`.../Coding/BachelorarbeitEZ/src/bachelorarbeit_ez/...`
and derives the `Coding/` root via a fixed parent offset. If the project structure changes,
update this module instead of duplicating path logic across scripts.
"""

from __future__ import annotations

from pathlib import Path


def coding_root_from_file(from_file: str | Path) -> Path:
    """Return the `Coding/` directory for a file inside `Coding/BachelorarbeitEZ/code/...`."""

    return Path(from_file).resolve().parents[3]


def bachelorarbeit_ez_root_from_file(from_file: str | Path) -> Path:
    """Return the `Coding/BachelorarbeitEZ/` directory for a file inside `Coding/BachelorarbeitEZ/code/...`."""

    return coding_root_from_file(from_file) / "BachelorarbeitEZ"

