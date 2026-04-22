"""Helpers for importing and using the local `splc2py` repository.

We intentionally import `splc2py` from the workspace checkout (SPLC2py-main) to
avoid relying on network access at runtime.
"""

from __future__ import annotations

import importlib
import sys

from paths import SPLC2PY_REPO_ROOT


def import_splc2py_module(module_name: str):
    """Import a `splc2py.*` module from the local SPLC2py checkout."""

    if not SPLC2PY_REPO_ROOT.exists():
        raise FileNotFoundError(
            f"SPLC2py repository was not found: {SPLC2PY_REPO_ROOT}"
        )

    if str(SPLC2PY_REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(SPLC2PY_REPO_ROOT))

    try:
        return importlib.import_module(module_name)
    except ImportError as error:
        raise RuntimeError(
            "splc2py could not be imported from the local repository. "
            "Check whether the repository exists and whether required dependencies such as xmlschema are installed."
        ) from error


def load_feature_model_class():
    """Return the `splc2py.fmodel.FeatureModel` class."""

    splc2py_fmodel = import_splc2py_module("splc2py.fmodel")
    return splc2py_fmodel.FeatureModel
