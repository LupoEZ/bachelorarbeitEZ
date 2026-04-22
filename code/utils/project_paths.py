"""Project path helpers for the BachelorarbeitEZ artefact.

These helpers exist to avoid hardcoding absolute machine-specific paths and to keep all
repository-layout assumptions in one place.

Note:
This module intentionally assumes the current repo layout and derives well-known project
roots (e.g. `Coding/`, `Coding/BachelorarbeitEZ/`, `Coding/BachelorarbeitEZ/code/`) from a
starting path.

If the project structure changes, update this module instead of duplicating path logic
across scripts and notebooks.
"""

from __future__ import annotations

from pathlib import Path


def coding_root_from_file(from_file: str | Path) -> Path:
    """Return the `Coding/` directory for a file inside `Coding/BachelorarbeitEZ/code/...`."""

    return Path(from_file).resolve().parents[3]


def bachelorarbeit_ez_root_from_file(from_file: str | Path) -> Path:
    """Return the `Coding/BachelorarbeitEZ/` directory for a file inside `Coding/BachelorarbeitEZ/code/...`."""

    return coding_root_from_file(from_file) / "BachelorarbeitEZ"


def find_coding_root(start: str | Path | None = None) -> Path:
    """Find the `Coding/` repository root by walking upwards from `start`.

    This is primarily used by notebooks, where the working directory may differ depending
    on how Jupyter/VSCode started the kernel.

    Args:
        start: Starting directory (or file path). If omitted, uses `Path.cwd()`.

    Returns:
        The resolved `Coding/` directory.

    Raises:
        RuntimeError: If no parent directory named `Coding` can be found.
    """

    p = Path.cwd() if start is None else Path(start)
    p = p.resolve()
    if p.is_file():
        p = p.parent

    cur = p
    while cur.name != "Coding" and cur != cur.parent:
        cur = cur.parent
    if cur.name != "Coding":
        raise RuntimeError(f"Could not find Coding/ root from start path: {p}")
    return cur


def bachelorarbeit_ez_root_from_coding(coding_root: str | Path) -> Path:
    """Return `Coding/BachelorarbeitEZ/` given `Coding/`."""

    return Path(coding_root) / "BachelorarbeitEZ"


def code_root_from_ba_root(ba_root: str | Path) -> Path:
    """Return `Coding/BachelorarbeitEZ/code/` given `Coding/BachelorarbeitEZ/`."""

    return Path(ba_root) / "code"


def roots_from_code_root(code_root: str | Path) -> tuple[Path, Path, Path]:
    """Return `(coding_root, ba_root, code_root)` given `Coding/BachelorarbeitEZ/code/`.

    This helper is useful for notebooks: once `code_root` is known (and added to
    `sys.path`), we can derive all other roots without repeating path logic.

    Args:
        code_root: Path to `Coding/BachelorarbeitEZ/code/`.

    Returns:
        A tuple `(coding_root, ba_root, code_root)` (all resolved).

    Raises:
        ValueError: If `code_root` does not look like a `.../Coding/BachelorarbeitEZ/code` path.
    """

    p = Path(code_root).resolve()
    if p.name != "code" or p.parent.name != "BachelorarbeitEZ" or p.parent.parent.name != "Coding":
        raise ValueError(f"Expected code_root at .../Coding/BachelorarbeitEZ/code, got: {p}")
    ba_root = p.parent
    coding_root = p.parent.parent
    return coding_root, ba_root, p


def processed_dataset_paths(*, ba_root: str | Path, system: str) -> tuple[Path, Path]:
    """Return the processed dataset CSV + metadata JSON paths for a system."""

    ba = Path(ba_root)
    processed_dir = ba / "data" / "processed"
    return processed_dir / f"{system}.csv", processed_dir / f"{system}_metadata.json"


def results_root(*, ba_root: str | Path, system: str) -> Path:
    """Return the base results directory for a system."""

    return Path(ba_root) / "results" / system

