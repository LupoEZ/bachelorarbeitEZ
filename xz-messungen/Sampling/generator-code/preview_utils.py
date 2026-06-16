"""Small utilities for printing preview rows.

This module exists to avoid duplicating the same preview/printing helpers across
sampling modules.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence


class PreviewUtils:
    @staticmethod
    def preview_rows(samples: Sequence[Mapping[str, object]]) -> list[Mapping[str, object]]:
        """Return the first few rows for a human-readable preview."""

        if not samples:
            return []
        return list(samples[:5])

    @staticmethod
    def print_preview_rows(rows: Sequence[Mapping[str, object]]) -> None:
        """Print preview rows in a stable, readable format."""

        if not rows:
            print("    <empty>")
            return

        for row_index, row in enumerate(rows, start=1):
            print(f"    row {row_index}: {dict(row)}")
