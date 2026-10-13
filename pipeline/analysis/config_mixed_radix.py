"""Mixed-radix encoding of software configurations (config_id -> config_code).

Maps each configuration to a unique integer ``config_code`` so plots can use
feature structure on the x-axis instead of a performance-based rank.

Encoding places follow the column order in the system config CSVs
(LSB = first place). Place kinds:

- ``binary``: single 0/1 column (base 2)
- ``numeric_levels``: value mapped to index in ``levels`` (base = len(levels))
- ``xor_group``: exactly one active column among a group (base = group size)
- ``at_most_one``: zero or one active column among a group
  (digit 0 = none; otherwise index+1; base = group size + 1)

Inputs: config CSVs under ``ba_root`` for postgresql/xz, or Mühlbauer
``sample.csv`` tables under the pipeline data tree for jump3r/batik/dconvert
(see ``default_config_csv_paths``).
Outputs: DataFrame with columns ``config_id``, ``config_code``.

Used by RQ notebooks (e.g. ``RQ1_2_uq_variation_configuration.ipynb``).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import pandas as pd

from utils.project_paths import pipeline_root_from_ba_root

PlaceKind = Literal["binary", "numeric_levels", "xor_group", "at_most_one"]


@dataclass(frozen=True)
class EncodingPlace:
    """One mixed-radix digit defined over one or more config CSV columns."""

    name: str
    kind: PlaceKind
    columns: tuple[str, ...]
    levels: tuple[float, ...] = ()


ENCODING_PLACES_BY_SYSTEM: dict[str, tuple[EncodingPlace, ...]] = {
    "postgresql": (
        EncodingPlace("trackActivities", "binary", ("trackActivities",)),
        EncodingPlace("trackCounts", "binary", ("trackCounts",)),
        EncodingPlace(
            "tempBuffers",
            "numeric_levels",
            ("tempBuffers",),
            levels=(2.0, 8.0, 32.0),
        ),
        EncodingPlace("fullPageWrites", "binary", ("fullPageWrites",)),
        EncodingPlace("synchronousCommit", "binary", ("synchronousCommit",)),
        EncodingPlace("fsync", "binary", ("fsync",)),
        EncodingPlace(
            "workMem",
            "numeric_levels",
            ("workMem",),
            levels=(256.0, 1024.0, 4096.0),
        ),
        EncodingPlace(
            "sharedBuffers",
            "numeric_levels",
            ("sharedBuffers",),
            levels=(64.0, 128.0, 256.0),
        ),
    ),
    "xz": (
        EncodingPlace(
            "check",
            "xor_group",
            ("checkCrc32", "checkCrc64", "checkSha256", "checkNone"),
        ),
        EncodingPlace(
            "mf",
            "xor_group",
            ("mfHc3", "mfHc4", "mfBt2", "mfBt3", "mfBt4"),
        ),
        EncodingPlace(
            "lc_lp",
            "xor_group",
            (
                "Lc4Lp0",
                "Lc1Lp2",
                "Lc1Lp3",
                "Lc1Lp0",
                "Lc1Lp1",
                "Lc3Lp0",
                "Lc3Lp1",
                "Lc2Lp0",
                "Lc2Lp1",
                "Lc2Lp2",
                "Lc0Lp4",
                "Lc0Lp1",
                "Lc0Lp0",
                "Lc0Lp3",
                "Lc0Lp2",
            ),
        ),
        EncodingPlace("memlimit", "xor_group", ("memlimit4GiB", "memlimit8GiB")),
        EncodingPlace("nice", "xor_group", ("nice50", "nice150")),
        EncodingPlace("depth", "xor_group", ("depth50", "depth100")),
        EncodingPlace("dict", "xor_group", ("dict64KiB", "dict64MiB")),
        EncodingPlace("threads", "xor_group", ("threads1", "threads2")),
        EncodingPlace("block", "xor_group", ("block1MiB", "block256MiB")),
        EncodingPlace("pb", "xor_group", ("pb0", "pb4")),
        EncodingPlace("deltaDist64", "binary", ("deltaDist64",)),
        EncodingPlace("flushTimeout1500", "binary", ("flushTimeout1500",)),
    ),
    # Places roughly follow sample.csv option order; mutually exclusive
    # option groups are collapsed into xor_group / at_most_one digits.
    "jump3r": (
        EncodingPlace("NoRes", "binary", ("NoRes",)),
        EncodingPlace("Downmix", "binary", ("Downmix",)),
        EncodingPlace("MidSideStereo", "binary", ("MidSideStereo",)),
        EncodingPlace("Freeformat", "binary", ("Freeformat",)),
        EncodingPlace("CRC", "binary", ("CRC",)),
        EncodingPlace("SwapBytes", "binary", ("SwapBytes",)),
        EncodingPlace(
            "replay_gain",
            "xor_group",
            ("NoReplayGain", "ReplayGainFast", "ReplayGainAccurate"),
        ),
        EncodingPlace(
            "channel_mode",
            "at_most_one",
            ("Mono", "DualChannels", "Stereo", "JointStereo"),
        ),
        EncodingPlace(
            "Resampling",
            "numeric_levels",
            ("Resampling",),
            levels=(8.0, 22.0, 44.0, 48.0),
        ),
        EncodingPlace(
            "CBR",
            "numeric_levels",
            ("CBR",),
            levels=(8.0, 160.0, 320.0),
        ),
        EncodingPlace(
            "VBRRange",
            "numeric_levels",
            ("VBRRange",),
            levels=(0.0, 1.0, 2.0),
        ),
    ),
    # Batik: exactly one output format; remaining options are independent.
    "batik": (
        EncodingPlace(
            "output_format",
            "xor_group",
            ("tiff", "jpg", "png", "pdf"),
        ),
        EncodingPlace("anyScriptOrigin", "binary", ("anyScriptOrigin",)),
        EncodingPlace("validate", "binary", ("validate",)),
        EncodingPlace("onload", "binary", ("onload",)),
        EncodingPlace(
            "dpi",
            "numeric_levels",
            ("dpi",),
            levels=(50.0, 100.0, 200.0, 400.0),
        ),
        EncodingPlace(
            "resolution",
            "numeric_levels",
            ("resolution",),
            levels=(307200.0, 2073600.0, 8294400.0),
        ),
        EncodingPlace(
            "quality",
            "numeric_levels",
            ("quality",),
            levels=(0.1, 0.9),
        ),
        EncodingPlace(
            "indexed",
            "numeric_levels",
            ("indexed",),
            levels=(1.0, 2.0, 4.0, 8.0),
        ),
    ),
    # DConvert: platform/round are XOR; image format may be unset (at_most_one).
    "dconvert": (
        EncodingPlace(
            "iosCreateImagesetFolders",
            "binary",
            ("iosCreateImagesetFolders",),
        ),
        EncodingPlace(
            "output_format",
            "at_most_one",
            ("bmp", "gif", "jpeg", "png"),
        ),
        EncodingPlace(
            "platform",
            "xor_group",
            ("android", "ios", "web", "win"),
        ),
        EncodingPlace(
            "androidMipmapInsteadOfDrawable",
            "binary",
            ("androidMipmapInsteadOfDrawable",),
        ),
        EncodingPlace("scaleIsHeightDp", "binary", ("scaleIsHeightDp",)),
        EncodingPlace(
            "round_mode",
            "xor_group",
            ("floor", "ceil", "round"),
        ),
        EncodingPlace("antiAliasing", "binary", ("antiAliasing",)),
        EncodingPlace("skipUpscaling", "binary", ("skipUpscaling",)),
        EncodingPlace(
            "androidIncludeLdpiTvdpi",
            "binary",
            ("androidIncludeLdpiTvdpi",),
        ),
        EncodingPlace(
            "threads",
            "numeric_levels",
            ("threads",),
            levels=(10.0, 90.0),
        ),
    ),
}


def default_config_csv_paths(ba_root: Path) -> dict[str, Path]:
    """Return default config CSV paths relative to the BA / pipeline roots."""

    pipeline_root = pipeline_root_from_ba_root(ba_root)
    return {
        "postgresql": (
            ba_root
            / "postgresql-messungen"
            / "job-liste"
            / "experimente"
            / "postgresql-configs"
            / "postgresql-configs-all.csv"
        ),
        "xz": (
            ba_root
            / "xz-messungen"
            / "experimente"
            / "xz-configs"
            / "xz-configs-all.csv"
        ),
        # Mühlbauer dashboard sample tables (not under ba_root measurement trees).
        "jump3r": pipeline_root / "data" / "raw" / "jump3r" / "sample.csv",
        "batik": pipeline_root / "data" / "raw" / "batik" / "sample.csv",
        "dconvert": pipeline_root / "data" / "raw" / "dconvert" / "sample.csv",
    }


def place_base(place: EncodingPlace) -> int:
    """Return the radix base for one encoding place."""

    if place.kind == "binary":
        return 2
    if place.kind == "numeric_levels":
        return len(place.levels)
    if place.kind == "xor_group":
        return len(place.columns)
    if place.kind == "at_most_one":
        # Digit 0 = no option active; digits 1..n map to columns[0..n-1].
        return len(place.columns) + 1
    raise ValueError(f"Unknown PlaceKind: {place.kind}")


def digit_from_row(row: pd.Series, place: EncodingPlace) -> int:
    """Map one config row to the digit of ``place``."""

    if place.kind == "binary":
        col = place.columns[0]
        value = int(row[col])
        if value not in (0, 1):
            raise ValueError(f"{place.name}: expected 0/1, got {value}")
        return value

    if place.kind == "numeric_levels":
        col = place.columns[0]
        value = float(row[col])
        try:
            return place.levels.index(value)
        except ValueError as exc:
            raise ValueError(
                f"{place.name}: value {value} not in levels={place.levels}"
            ) from exc

    if place.kind == "xor_group":
        # Exactly one option in the XOR group must be active (value == 1).
        active = [idx for idx, col in enumerate(place.columns) if int(row[col]) == 1]
        if len(active) != 1:
            raise ValueError(
                f"{place.name}: expected exactly one active option, active={active}"
            )
        return active[0]

    if place.kind == "at_most_one":
        # Zero or one option may be active; digit 0 encodes the empty selection.
        active = [idx for idx, col in enumerate(place.columns) if int(row[col]) == 1]
        if len(active) > 1:
            raise ValueError(
                f"{place.name}: expected at most one active option, active={active}"
            )
        if not active:
            return 0
        return active[0] + 1

    raise ValueError(f"Unknown PlaceKind: {place.kind}")


def mixed_radix_code(digits: list[int], bases: list[int]) -> int:
    """Combine place digits into one integer (LSB = first digit)."""

    code = 0
    weight = 1
    for digit, base in zip(digits, bases, strict=True):
        if not 0 <= digit < base:
            raise ValueError(f"Digit {digit} outside base {base}")
        code += digit * weight
        weight *= base
    return code


def encode_config_row(row: pd.Series, places: tuple[EncodingPlace, ...]) -> int:
    """Encode one config CSV row to ``config_code`` using ``places``."""

    digits = [digit_from_row(row, place) for place in places]
    bases = [place_base(place) for place in places]
    return mixed_radix_code(digits, bases)


def build_config_code_lookup(
    system_name: str,
    *,
    ba_root: Path | None = None,
    config_csv: Path | None = None,
    places: tuple[EncodingPlace, ...] | None = None,
) -> pd.DataFrame:
    """Build a unique ``config_id`` -> ``config_code`` lookup for one system.

    Args:
        system_name: Software system key (e.g. ``postgresql``, ``xz``, ``jump3r``).
        ba_root: BA measurement root; required when ``config_csv`` is omitted.
        config_csv: Optional explicit path to the config CSV.
        places: Optional encoding places; defaults to ``ENCODING_PLACES_BY_SYSTEM``.

    Returns:
        DataFrame with columns ``config_id``, ``config_code``, sorted by code.
        Multiple ``config_id`` values may share one ``config_code`` when the
        config CSV repeats identical option combinations.

    Raises:
        KeyError: Unknown system without explicit ``places`` / ``config_csv``.
        FileNotFoundError: Config CSV missing.
        ValueError: Missing columns, duplicate ids, colliding feature encodings,
            or invalid place values.
    """

    if places is None:
        if system_name not in ENCODING_PLACES_BY_SYSTEM:
            raise KeyError(f"No encoding spec for system={system_name}")
        places = ENCODING_PLACES_BY_SYSTEM[system_name]

    if config_csv is None:
        if ba_root is None:
            raise ValueError("Either config_csv or ba_root must be provided.")
        csv_by_system = default_config_csv_paths(ba_root)
        if system_name not in csv_by_system:
            raise KeyError(
                f"No default config CSV for system={system_name}. "
                f"Known: {sorted(csv_by_system)}"
            )
        config_csv = csv_by_system[system_name]

    if not config_csv.exists():
        raise FileNotFoundError(f"Config CSV missing: {config_csv}")

    config_df = pd.read_csv(config_csv)
    required_cols = {"config_id", *(col for place in places for col in place.columns)}
    missing_cols = sorted(required_cols.difference(config_df.columns))
    if missing_cols:
        raise ValueError(f"{system_name}: config CSV missing columns: {missing_cols}")

    feature_cols = [col for place in places for col in place.columns]
    lookup_df = config_df.loc[:, ["config_id", *feature_cols]].copy()
    lookup_df["config_id"] = lookup_df["config_id"].astype(str)
    lookup_df["config_code"] = lookup_df.apply(
        lambda row: encode_config_row(row, places), axis=1
    )

    if lookup_df["config_id"].duplicated().any():
        raise ValueError(f"{system_name}: duplicate config_id in config CSV")

    # Codes must be injective over feature vectors. Duplicate codes are allowed
    # when the CSV repeats the same option combination under different config_ids
    # (observed for jump3r sample.csv).
    n_unique_codes = int(lookup_df["config_code"].nunique())
    n_unique_feature_vectors = int(lookup_df[feature_cols].drop_duplicates().shape[0])
    if n_unique_codes != n_unique_feature_vectors:
        raise ValueError(
            f"{system_name}: config_code collides across distinct feature vectors "
            f"(n_codes={n_unique_codes}, n_feature_vectors={n_unique_feature_vectors})"
        )

    return (
        lookup_df[["config_id", "config_code"]]
        .sort_values("config_code")
        .reset_index(drop=True)
    )
