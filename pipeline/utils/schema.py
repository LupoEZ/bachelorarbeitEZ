"""Dataset schema + lightweight validation helpers.

This module defines the canonical processed dataset format used across the thesis artefact.

Design goals:
- Keep metric columns as named targets (no generic 'y' in processed datasets).
- Use one stable schema for all systems:
  `system`, `source`, `workload_id`, (`config_id` or `config_signature`) + metric columns + feature columns.
- Make it cheap to validate import outputs early (fail fast if required columns are missing).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Sequence

SCHEMA_VERSION = "2026-01-23"


# ---- Core ID columns (present in every processed dataset) ----
COL_SYSTEM = "system"
COL_SOURCE = "source"
COL_WORKLOAD_ID = "workload_id"
COL_WORKLOAD_LADDER = "workload_ladder"
COL_CONFIG_ID = "config_id"
COL_CONFIG_SIGNATURE = "config_signature"  # fallback if no stable numeric/explicit ID exists

CORE_ID_COLUMNS: tuple[str, ...] = (
    COL_SYSTEM,
    COL_SOURCE,
    COL_WORKLOAD_ID,
)


# ---- Default target candidates per system ----
ALLOWED_TARGETS: Mapping[str, Sequence[str]] = {
    # Mühlbauer dashboard/resources/jump3r/measurements.csv
    "jump3r": ("time",),
    # Mühlbauer dashboard/resources/batik/measurements.csv
    "batik": ("time",),
    # Mühlbauer dashboard/resources/dconvert/measurements.csv
    "dconvert": ("time",),
    # Lesoil input_sensitivity/data/lingeling/*.csv
    "lingeling": ("conflicts", "cps", "reductions"),
    # Eigene PostgreSQL-Messungen
    "postgresql": ("throughput", "energy_total"),
    # Eigene XZ-Messungen
    "xz": ("time", "energy_total"),
}

DEFAULT_TARGET: Mapping[str, str] = {
    "jump3r": "time",
    "batik": "time",
    "dconvert": "time",
    # pragmatic default; can be overridden per run via target_col
    "lingeling": "cps",
    "postgresql": "throughput",
    "xz": "time",
}

def get_allowed_targets(system: str) -> Sequence[str]:
    """Return the allowed target/metric column names for a given system."""

    if system not in ALLOWED_TARGETS:
        raise KeyError(f"Unknown system '{system}'. Known: {sorted(ALLOWED_TARGETS.keys())}")
    return ALLOWED_TARGETS[system]


def get_default_target(system: str) -> str:
    """Return the default target/metric column name for a given system."""

    if system not in DEFAULT_TARGET:
        raise KeyError(f"Unknown system '{system}'. Known: {sorted(DEFAULT_TARGET.keys())}")
    return DEFAULT_TARGET[system]


def validate_target_col(*, system: str, target_col: str) -> None:
    """Validate that `target_col` is a supported metric column for `system`."""

    allowed = set(get_allowed_targets(system))
    if target_col not in allowed:
        raise ValueError(
            f"Invalid target_col '{target_col}' for system '{system}'. "
            f"Allowed: {sorted(allowed)}"
        )


def infer_feature_columns(*, columns: Sequence[str], metric_columns: Sequence[str]) -> list[str]:
    """Infer feature columns as 'everything that's not ids or metrics'."""
    exclude = set(CORE_ID_COLUMNS) | {COL_CONFIG_ID, COL_CONFIG_SIGNATURE} | set(metric_columns)
    return [c for c in columns if c not in exclude]


def get_feature_columns_from_metadata(meta: Mapping[str, Any]) -> list[str] | None:
    """Return feature columns as stored in importer metadata.

    Importers are expected to store the resolved feature columns under:
    `meta["columns"]["feature_columns"]`.

    This explicit list is preferred over inferring features from the dataframe columns,
    because it avoids accidentally treating derived/auxiliary columns as model inputs.

    Args:
        meta: Parsed metadata JSON (dict-like).

    Returns:
        The list of feature column names, or `None` if missing/invalid.
    """

    cols = meta.get("columns", {})
    if not isinstance(cols, Mapping):
        return None
    feats = cols.get("feature_columns")
    if isinstance(feats, list) and all(isinstance(x, str) for x in feats):
        return feats
    return None


def get_context_columns_from_metadata(meta: Mapping[str, Any]) -> list[str]:
    """Return optional context columns that should be forwarded to artefacts.

    These columns are *not* used as ML features. They are carried through step 4/5 so
    later analyses can group or filter samples without reparsing workload ids.
    """

    cols = meta.get("columns", {})
    if not isinstance(cols, Mapping):
        return []
    context_cols = cols.get("context_columns")
    if isinstance(context_cols, list) and all(isinstance(x, str) for x in context_cols):
        return context_cols
    return []


@dataclass(frozen=True)
class ProcessedDatasetSchema:
    """Schema expectations for a processed dataset (system-agnostic)."""

    required_id_columns: Sequence[str] = CORE_ID_COLUMNS
    # exactly one of these must be present
    config_identifier_columns: Sequence[str] = (COL_CONFIG_ID, COL_CONFIG_SIGNATURE)

    def validate_columns(
        self,
        *,
        columns: Iterable[str],
        required_metrics: Sequence[str] | None = None,
    ) -> None:
        """Validate that `columns` satisfy the processed dataset schema.

        Checks:
        - required id columns are present (`system`, `source`, `workload_id`)
        - at least one config identifier exists (`config_id` or `config_signature`)
        - (optional) required metric columns are present (e.g. `time` for jump3r)
        """

        colset = set(columns)

        missing = [c for c in self.required_id_columns if c not in colset]
        if missing:
            raise ValueError(f"Missing required id columns: {missing}")

        if not any(c in colset for c in self.config_identifier_columns):
            raise ValueError(
                "Dataset must contain at least one config identifier column: "
                f"{list(self.config_identifier_columns)}"
            )

        if required_metrics:
            miss_m = [m for m in required_metrics if m not in colset]
            if miss_m:
                raise ValueError(f"Missing required metric columns: {miss_m}")


DEFAULT_SCHEMA = ProcessedDatasetSchema()

