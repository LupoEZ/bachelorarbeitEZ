"""Preprocessing for the XZ sampling generator.

Responsibilities:
- Load/validate `sampling-config.json`.
- Ensure output directories exist.
- Check Docker availability (best-effort, non-fatal).
- Load and summarize the SPLConqueror feature model.
"""

from __future__ import annotations

import importlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import cast

from models import FeatureModelContext, SamplingConfig
from paths import ARTIFACT_ROOT, CONFIG_PATH
from splc2py_util import load_feature_model_class


REQUIRED_CONFIG_KEYS = {
    "feature_model_path",
    "full_configs_csv_path",
    "output_csv_path",
    "output_meta_path",
    "docker_image",
    "random_count",
    "random_seed",
    "distance_count",
    "distance_seed",
}


class Preprocessor:
    @staticmethod
    def load_config(config_path: Path = CONFIG_PATH) -> SamplingConfig:
        if not config_path.exists():
            raise FileNotFoundError(f"Missing sampling config: {config_path}")

        with config_path.open("r", encoding="utf-8") as config_file:
            raw_config = json.load(config_file)

        missing_keys = sorted(REQUIRED_CONFIG_KEYS.difference(raw_config))
        if missing_keys:
            missing = ", ".join(missing_keys)
            raise KeyError(f"Missing required config keys: {missing}")

        config = SamplingConfig(
            feature_model_path=_resolve_artifact_path(raw_config["feature_model_path"]),
            full_configs_csv_path=_resolve_artifact_path(raw_config["full_configs_csv_path"]),
            output_csv_path=_resolve_artifact_path(raw_config["output_csv_path"]),
            output_meta_path=_resolve_artifact_path(raw_config["output_meta_path"]),
            docker_image=_validate_non_empty_str(raw_config["docker_image"], "docker_image"),
            random_count=_validate_positive_int(raw_config["random_count"], "random_count"),
            random_seed=_validate_int(raw_config["random_seed"], "random_seed"),
            distance_count=_validate_positive_int(raw_config["distance_count"], "distance_count"),
            distance_seed=_validate_int(raw_config["distance_seed"], "distance_seed"),
            limit_final_configs=_validate_optional_positive_int(
                raw_config.get("limit_final_configs"),
                "limit_final_configs",
            ),
        )
        Preprocessor.validate_config(config)
        return config

    @staticmethod
    def validate_config(config: SamplingConfig) -> None:
        if not config.feature_model_path.exists():
            raise FileNotFoundError(
                f"Feature model does not exist: {config.feature_model_path}"
            )

        if config.feature_model_path.suffix.lower() != ".xml":
            raise ValueError(
                "feature_model_path must point to an XML file: "
                f"{config.feature_model_path}"
            )

        if not config.full_configs_csv_path.exists():
            raise FileNotFoundError(
                "Full configuration CSV does not exist: "
                f"{config.full_configs_csv_path}"
            )

        if config.full_configs_csv_path.suffix.lower() != ".csv":
            raise ValueError(
                "full_configs_csv_path must point to a CSV file: "
                f"{config.full_configs_csv_path}"
            )

        output_paths = (config.output_csv_path, config.output_meta_path)
        for output_path in output_paths:
            if output_path.is_dir():
                raise ValueError(f"Output path points to a directory: {output_path}")

    @staticmethod
    def ensure_output_directories(config: SamplingConfig) -> None:
        config.output_csv_path.parent.mkdir(parents=True, exist_ok=True)
        config.output_meta_path.parent.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def print_config_summary(config: SamplingConfig) -> None:
        print("Loaded sampling configuration:")
        print(f"  artifact_root: {ARTIFACT_ROOT}")
        print(f"  feature_model_path: {config.feature_model_path}")
        print(f"  full_configs_csv_path: {config.full_configs_csv_path}")
        print(f"  output_csv_path: {config.output_csv_path}")
        print(f"  output_meta_path: {config.output_meta_path}")
        print(f"  docker_image: {config.docker_image}")
        print(f"  random_count: {config.random_count}")
        print(f"  random_seed: {config.random_seed}")
        print(f"  distance_count: {config.distance_count}")
        print(f"  distance_seed: {config.distance_seed}")
        print(f"  limit_final_configs: {config.limit_final_configs}")

    @staticmethod
    def check_docker_backend(config: SamplingConfig) -> None:
        try:
            docker_module = importlib.import_module("docker")
        except ImportError as error:
            raise RuntimeError(
                "Python package 'docker' is not installed in the current environment. "
                "Install it in the BachelorarbeitEZ environment before continuing."
            ) from error

        client = docker_module.from_env()

        try:
            client.ping()
        except Exception:
            print(
                "Docker daemon is not reachable from Python. "
                "Make sure Docker Desktop is running and accessible for the current user."
            )
            return

        try:
            client.images.get(config.docker_image)
        except Exception:
            tagged_latest = f"{config.docker_image}:latest"
            try:
                client.images.get(tagged_latest)
            except Exception:
                print(
                    "Required Docker image is not available locally: "
                    f"{config.docker_image}"
                )
                return

        try:
            client.containers.run(
                image=config.docker_image,
                command="mono --version",
                remove=True,
            )
        except Exception:
            print(
                "Docker image exists, but a test container could not be started. "
                f"Check whether the image '{config.docker_image}' is usable on this machine."
            )

    @staticmethod
    def load_feature_model_context(config: SamplingConfig) -> FeatureModelContext:
        try:
            xml_tree = ET.parse(config.feature_model_path)
        except ET.ParseError as error:
            raise ValueError(
                f"Feature model XML could not be parsed: {config.feature_model_path}"
            ) from error

        feature_model_class = load_feature_model_class()
        feature_model = feature_model_class(str(config.feature_model_path))

        binary_options = list(feature_model.binary)
        numeric_options = list(feature_model.numeric)
        constraints = list(getattr(feature_model, "constraints", []))
        constraint_details = _build_constraint_details(constraints, binary_options)

        return FeatureModelContext(
            xml_tree=cast(ET.ElementTree, xml_tree),
            feature_model=feature_model,
            binary_options=binary_options,
            numeric_options=numeric_options,
            constraint_count=len(constraints),
            constraint_details=constraint_details,
        )

    @staticmethod
    def print_feature_model_summary(context: FeatureModelContext) -> None:
        total_options = len(context.binary_options) + len(context.numeric_options)

        print("Loaded feature model summary:")
        print(f"  binary_option_count: {len(context.binary_options)}")
        print(f"  numeric_option_count: {len(context.numeric_options)}")
        print(f"  total_option_count: {total_options}")
        print(f"  constraint_count: {context.constraint_count}")
        print(f"  binary_options: {context.binary_options}")
        print(f"  numeric_options: {context.numeric_options}")
        print("  constraints:")
        for constraint, explanation in context.constraint_details:
            print(f"    - {constraint}: {explanation}")
        print()


def _resolve_artifact_path(path_str: str) -> Path:
    path = Path(path_str)
    if path.is_absolute():
        raise ValueError(
            "Absolute paths are not allowed in sampling-config.json: "
            f"{path_str}"
        )
    return ARTIFACT_ROOT / path


def _build_constraint_details(
    constraints: list[str],
    binary_options: list[str],
) -> list[tuple[str, str]]:
    return [
        (constraint, _explain_constraint(constraint, binary_options))
        for constraint in constraints
    ]


def _explain_constraint(constraint: str, binary_options: list[str]) -> str:
    stripped = constraint.strip()

    if stripped in binary_options:
        return f"Mandatory binary option: '{stripped}' must always be enabled."

    if stripped.startswith("!") and " | " in stripped:
        left_side, right_side = stripped.split(" | ", maxsplit=1)
        child = left_side.removeprefix("!").strip()
        parent = right_side.strip()
        if child in binary_options and parent in binary_options:
            return (
                f"Parent-child implication: if '{child}' is enabled, "
                f"'{parent}' must also be enabled."
            )

    return "Boolean constraint parsed from the SPLConqueror feature model."


def _validate_int(value: object, key: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{key} must be an integer, got {type(value).__name__}")
    return value


def _validate_non_empty_str(value: object, key: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{key} must be a string, got {type(value).__name__}")
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{key} must not be empty")
    return stripped


def _validate_positive_int(value: object, key: str) -> int:
    validated = _validate_int(value, key)
    if validated <= 0:
        raise ValueError(f"{key} must be > 0, got {validated}")
    return validated


def _validate_optional_positive_int(value: object, key: str) -> int | None:
    if value is None:
        return None
    return _validate_positive_int(value, key)
