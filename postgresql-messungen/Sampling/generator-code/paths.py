"""Path constants for the PostgreSQL sampling generator.

This module centralizes path resolution so the generator keeps working even if the
orchestrator file is moved within the Sampling folder.

All paths are resolved relative to the BachelorarbeitEZ artifact root to keep the
project self-contained and portable (e.g., for Slurm runs).
"""

from __future__ import annotations

from pathlib import Path


GENERATOR_CODE_DIR = Path(__file__).resolve().parent
SAMPLING_DIR = GENERATOR_CODE_DIR.parent
POSTGRESQL_MEASUREMENTS_DIR = SAMPLING_DIR.parent
ARTIFACT_ROOT = POSTGRESQL_MEASUREMENTS_DIR.parent
WORKSPACE_ROOT = ARTIFACT_ROOT.parent

SPLC2PY_REPO_ROOT = WORKSPACE_ROOT / "SPLC2py-main"
CONFIG_PATH = SAMPLING_DIR / "sampling-config.json"
