"""Data models used by the XZ sampling generator."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class SamplingConfig:
    feature_model_path: Path
    full_configs_csv_path: Path
    output_csv_path: Path
    output_meta_path: Path
    docker_image: str
    random_count: int
    random_seed: int
    distance_count: int
    distance_seed: int
    limit_final_configs: int | None


@dataclass(frozen=True)
class FeatureModelContext:
    xml_tree: ET.ElementTree
    feature_model: object
    binary_options: list[str]
    numeric_options: list[str]
    constraint_count: int
    constraint_details: list[tuple[str, str]]


@dataclass(frozen=True)
class SPLCSamplingResults:
    distribution_aware_samples: list[dict[str, object]]


@dataclass(frozen=True)
class CanonicalSampleTable:
    columns: list[str]
    rows: list[dict[str, int | float]]
