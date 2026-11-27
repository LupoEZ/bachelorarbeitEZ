"""Plot-only display names for workload IDs and workload ladders.

Maps machine-readable identifiers from CSVs / DataFrames to thesis-facing
labels used on plot axes and legends. Tables, joins, filters, and filenames
keep the original IDs.

Only ``postgresql`` and ``xz`` are remapped; other systems are returned
unchanged (identity).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from typing import Literal

LabelKind = Literal["workload_id", "ladder"]
LabelFormatter = Callable[[str], str]

_POSTGRESQL_FAMILIES: dict[str, str] = {
    "smallbank": "SmallBank",
    "tpcc": "TPC-C",
    "ycsb": "YCSB",
    "voter": "Voter",
}

_XZ_FAMILIES: dict[str, str] = {
    "can": "Canterbury",
    "sil": "Silesia",
    "ew8": "enwik8",
}

_XZ_SCHEMES: dict[str, str] = {
    "lofo": "Lofo",
    "loco": "Loco",
    "lodo": "Lodo",
}

_PG_WORKLOAD_SCALEFACTOR = re.compile(
    r"^(?P<family>smallbank|tpcc|ycsb|voter)_scalefactor_sf(?P<value>\d+)$"
)
_PG_WORKLOAD_TERMINALS = re.compile(
    r"^(?P<family>smallbank|tpcc|ycsb|voter)_terminals_t(?P<value>\d+)$"
)
_PG_WORKLOAD_MIX = re.compile(
    r"^(?P<family>smallbank|tpcc|ycsb|voter)_weights_[a-z0-9]+_mix(?P<value>\d+)$"
)
_PG_LADDER_SCALEFACTOR = re.compile(
    r"^(?P<family>smallbank|tpcc|ycsb|voter)_scalefactor$"
)
_PG_LADDER_TERMINALS = re.compile(
    r"^(?P<family>smallbank|tpcc|ycsb|voter)_terminals$"
)
_PG_LADDER_MIX = re.compile(
    r"^(?P<family>smallbank|tpcc|ycsb|voter)_weights_[a-z0-9]+$"
)

_XZ_PERCENT = re.compile(r"^ew8_p(?P<pct>\d{3})$")
_XZ_VARIANT = re.compile(
    r"^(?P<family>can|sil)_(?P<scheme>lofo|loco|lodo)_(?P<rest>.+)$"
)
_XZ_LADDER_SCHEME = re.compile(
    r"^(?P<family>can|sil)_(?P<scheme>lofo|loco|lodo)$"
)


def display_workload_id(system: str, workload_id: str) -> str:
    """Return the plot display name for one ``workload_id``."""

    raw = str(workload_id)
    system_key = str(system).strip().lower()
    if system_key == "postgresql":
        return _display_postgresql_workload_id(raw)
    if system_key == "xz":
        return _display_xz_workload_id(raw)
    return raw


def display_workload_ladder(system: str, ladder: str) -> str:
    """Return the plot display name for one ``analysis_workload_ladder``."""

    raw = str(ladder)
    system_key = str(system).strip().lower()
    if system_key == "postgresql":
        return _display_postgresql_ladder(raw)
    if system_key == "xz":
        return _display_xz_ladder(raw)
    return raw


def map_labels(
    system: str,
    labels: Iterable[str],
    *,
    kind: LabelKind,
) -> list[str]:
    """Map a sequence of raw labels to display names (stable order)."""

    formatter = label_formatter(system, kind=kind)
    return [formatter(str(label)) for label in labels]


def label_formatter(system: str, *, kind: LabelKind) -> LabelFormatter:
    """Return a ``Callable[[str], str]`` for the given system and label kind."""

    if kind == "workload_id":
        return lambda raw: display_workload_id(system, raw)
    if kind == "ladder":
        return lambda raw: display_workload_ladder(system, raw)
    raise ValueError(f"Unknown label kind: {kind!r}")


def relabel_square_matrix(
    matrix_df,
    formatter: LabelFormatter | None,
):
    """Return a copy whose index/columns use display names (plot-only).

    Summary tables and adjacency scopes should keep the original matrix.
    If ``formatter`` is ``None`` or display names collide, the input is
    returned unchanged.
    """

    if formatter is None or matrix_df is None:
        return matrix_df
    if getattr(matrix_df, "empty", True):
        return matrix_df

    raw_labels = [str(label) for label in matrix_df.index]
    display_labels = [formatter(label) for label in raw_labels]
    if len(display_labels) != len(set(display_labels)):
        # Keep machine IDs if the mapping would break uniqueness.
        return matrix_df

    relabeled = matrix_df.copy()
    relabeled.index = display_labels
    relabeled.columns = display_labels
    return relabeled


def _display_postgresql_workload_id(workload_id: str) -> str:
    match = _PG_WORKLOAD_SCALEFACTOR.fullmatch(workload_id)
    if match:
        family = _POSTGRESQL_FAMILIES[match.group("family")]
        return f"{family}_SF{match.group('value')}"

    match = _PG_WORKLOAD_TERMINALS.fullmatch(workload_id)
    if match:
        family = _POSTGRESQL_FAMILIES[match.group("family")]
        return f"{family}_T{match.group('value')}"

    match = _PG_WORKLOAD_MIX.fullmatch(workload_id)
    if match:
        family = _POSTGRESQL_FAMILIES[match.group("family")]
        return f"{family}_Mix{match.group('value')}"

    return workload_id


def _display_postgresql_ladder(ladder: str) -> str:
    match = _PG_LADDER_SCALEFACTOR.fullmatch(ladder)
    if match:
        family = _POSTGRESQL_FAMILIES[match.group("family")]
        return f"{family}_SF"

    match = _PG_LADDER_TERMINALS.fullmatch(ladder)
    if match:
        family = _POSTGRESQL_FAMILIES[match.group("family")]
        return f"{family}_T"

    match = _PG_LADDER_MIX.fullmatch(ladder)
    if match:
        family = _POSTGRESQL_FAMILIES[match.group("family")]
        return f"{family}_Mix"

    return ladder


def _display_xz_workload_id(workload_id: str) -> str:
    if workload_id in _XZ_FAMILIES:
        return _XZ_FAMILIES[workload_id]

    match = _XZ_PERCENT.fullmatch(workload_id)
    if match:
        # Thesis labels use two digits (P10..P90); full corpus is ``enwik8``.
        return f"enwik8_P{int(match.group('pct')):02d}"

    match = _XZ_VARIANT.fullmatch(workload_id)
    if match:
        family = _XZ_FAMILIES[match.group("family")]
        scheme = _XZ_SCHEMES[match.group("scheme")]
        return f"{family}_{scheme}_{match.group('rest')}"

    return workload_id


def _display_xz_ladder(ladder: str) -> str:
    if ladder in _XZ_FAMILIES:
        return _XZ_FAMILIES[ladder]

    match = _XZ_LADDER_SCHEME.fullmatch(ladder)
    if match:
        family = _XZ_FAMILIES[match.group("family")]
        scheme = _XZ_SCHEMES[match.group("scheme")]
        return f"{family}_{scheme}"

    return ladder
