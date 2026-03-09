from __future__ import annotations

import importlib
import json
import os
import sys
import tempfile
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path


ARTIFACT_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_ROOT = ARTIFACT_ROOT.parent
SPLC2PY_REPO_ROOT = WORKSPACE_ROOT / "SPLC2py-main"
CONFIG_PATH = Path(__file__).resolve().with_name("sampling-config.json")
REQUIRED_CONFIG_KEYS = {
    "feature_model_path",
    "output_csv_path",
    "output_meta_path",
    "docker_image",
    "random_count",
    "random_seed",
    "distance_count",
    "distance_seed",
    "numeric_mode",
    "numeric_seed",
}
SUPPORTED_NUMERIC_MODES = {"seeded-random"}


@dataclass(frozen=True)
class SamplingConfig:
    feature_model_path: Path
    output_csv_path: Path
    output_meta_path: Path
    docker_image: str
    random_count: int
    random_seed: int
    distance_count: int
    distance_seed: int
    numeric_mode: str
    numeric_seed: int
    limit_final_configs: int | None


@dataclass(frozen=True)
class FeatureModelContext:
    xml_tree: object
    feature_model: object
    binary_options: list[str]
    numeric_options: list[str]
    constraint_count: int
    constraint_details: list[tuple[str, str]]


@dataclass(frozen=True)
class SPLCSamplingResults:
    distribution_aware_samples: list[dict[str, object]]


def load_config(config_path: Path = CONFIG_PATH) -> SamplingConfig:
    if not config_path.exists():
        raise FileNotFoundError(f"Missing sampling config: {config_path}")

    with config_path.open("r", encoding="utf-8") as config_file:
        raw_config = json.load(config_file)

    missing_keys = sorted(REQUIRED_CONFIG_KEYS.difference(raw_config))
    if missing_keys:
        missing = ", ".join(missing_keys)
        raise KeyError(f"Missing required config keys: {missing}")

    numeric_mode = raw_config["numeric_mode"]
    if numeric_mode not in SUPPORTED_NUMERIC_MODES:
        supported_modes = ", ".join(sorted(SUPPORTED_NUMERIC_MODES))
        raise ValueError(
            f"Unsupported numeric_mode '{numeric_mode}'. Supported modes: {supported_modes}"
        )

    config = SamplingConfig(
        feature_model_path=_resolve_artifact_path(raw_config["feature_model_path"]),
        output_csv_path=_resolve_artifact_path(raw_config["output_csv_path"]),
        output_meta_path=_resolve_artifact_path(raw_config["output_meta_path"]),
        docker_image=_validate_non_empty_str(raw_config["docker_image"], "docker_image"),
        random_count=_validate_positive_int(raw_config["random_count"], "random_count"),
        random_seed=_validate_int(raw_config["random_seed"], "random_seed"),
        distance_count=_validate_positive_int(raw_config["distance_count"], "distance_count"),
        distance_seed=_validate_int(raw_config["distance_seed"], "distance_seed"),
        numeric_mode=numeric_mode,
        numeric_seed=_validate_int(raw_config["numeric_seed"], "numeric_seed"),
        limit_final_configs=_validate_optional_positive_int(
            raw_config.get("limit_final_configs"),
            "limit_final_configs",
        ),
    )
    validate_config(config)
    return config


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

    output_paths = (config.output_csv_path, config.output_meta_path)
    for output_path in output_paths:
        if output_path.is_dir():
            raise ValueError(f"Output path points to a directory: {output_path}")


def ensure_output_directories(config: SamplingConfig) -> None:
    config.output_csv_path.parent.mkdir(parents=True, exist_ok=True)
    config.output_meta_path.parent.mkdir(parents=True, exist_ok=True)


def print_config_summary(config: SamplingConfig) -> None:
    print("Loaded sampling configuration:")
    print(f"  artifact_root: {ARTIFACT_ROOT}")
    print(f"  feature_model_path: {config.feature_model_path}")
    print(f"  output_csv_path: {config.output_csv_path}")
    print(f"  output_meta_path: {config.output_meta_path}")
    print(f"  docker_image: {config.docker_image}")
    print(f"  random_count: {config.random_count}")
    print(f"  random_seed: {config.random_seed}")
    print(f"  distance_count: {config.distance_count}")
    print(f"  distance_seed: {config.distance_seed}")
    print(f"  numeric_mode: {config.numeric_mode}")
    print(f"  numeric_seed: {config.numeric_seed}")
    print(f"  limit_final_configs: {config.limit_final_configs}")


def _resolve_artifact_path(path_str: str) -> Path:
    path = Path(path_str)
    if path.is_absolute():
        raise ValueError(
            "Absolute paths are not allowed in sampling-config.json: "
            f"{path_str}"
        )
    return ARTIFACT_ROOT / path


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


def load_feature_model_context(config: SamplingConfig) -> FeatureModelContext:
    try:
        xml_tree = ET.parse(config.feature_model_path)
    except ET.ParseError as error:
        raise ValueError(
            f"Feature model XML could not be parsed: {config.feature_model_path}"
        ) from error

    feature_model_class = _load_splc2py_feature_model_class()
    feature_model = feature_model_class(str(config.feature_model_path))

    binary_options = list(feature_model.binary)
    numeric_options = list(feature_model.numeric)
    constraint_details = _build_constraint_details(
        list(getattr(feature_model, "constraints", [])),
        binary_options,
    )

    return FeatureModelContext(
        xml_tree=xml_tree,
        feature_model=feature_model,
        binary_options=binary_options,
        numeric_options=numeric_options,
        constraint_count=len(getattr(feature_model, "constraints", [])),
        constraint_details=constraint_details,
    )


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


def run_raw_sampling(
    config: SamplingConfig,
    feature_model_context: FeatureModelContext,
) -> SPLCSamplingResults:
    try:
        distribution_aware_samples = _sample_with_splc2py_docker(
            config=config,
            feature_model_context=feature_model_context,
            hybrid="distribution-aware",
            params={
                "seed": config.distance_seed,
                "numConfigs": config.distance_count,
            },
        )
    except Exception as error:
        raise RuntimeError(
            "Distribution-aware sampling via splc2py failed. "
            "Check Docker, the feature model and the configured distance-based parameters."
        ) from error

    if not distribution_aware_samples:
        raise RuntimeError("Distribution-aware sampling returned no configurations.")

    return SPLCSamplingResults(
        distribution_aware_samples=list(distribution_aware_samples),
    )


def print_raw_sampling_summary(raw_results: SPLCSamplingResults) -> None:
    print("Raw sampling summary:")
    print(
        "  distribution_aware_sample_count: "
        f"{len(raw_results.distribution_aware_samples)}"
    )
    print(
        "  distribution_aware_sample_preview: "
        f"{_preview_sample(raw_results.distribution_aware_samples)}"
    )


def _load_splc2py_feature_model_class():
    splc2py_fmodel = _import_splc2py_module("splc2py.fmodel")
    return splc2py_fmodel.FeatureModel


def _sample_with_splc2py_docker(
    config: SamplingConfig,
    feature_model_context: FeatureModelContext,
    binary: str | None = None,
    hybrid: str | None = None,
    params: dict[str, object] | None = None,
) -> list[dict[str, object]]:
    sampling_module = _import_splc2py_module("splc2py.sampling")
    splc_module = _import_splc2py_module("splc2py._splc")
    preprocess_module = _import_splc2py_module("splc2py._preprocess")
    logs_module = _import_splc2py_module("splc2py._logs")
    docker_module = importlib.import_module("docker")

    binary_strategy = (
        sampling_module.binary_strategy_string(binary, params) if binary else None
    )
    hybrid_strategy = (
        sampling_module.hybrid_strategy_string(hybrid, params) if hybrid else None
    )

    artifact_id = uuid.uuid4().hex
    host_artifact_repo = Path(tempfile.gettempdir()) / artifact_id
    container_artifact_repo = f"/tmp/splc2py/{artifact_id}"

    script = splc_module.generate_script(
        path=container_artifact_repo,
        binary=binary_strategy,
        hybrid=hybrid_strategy,
    )
    print(script)

    preprocess_module.serialize_data(
        str(host_artifact_repo),
        {"vm.xml": feature_model_context.xml_tree, "script.a": script},
    )

    client = docker_module.from_env()
    command = (
        "mono /application/SPLConqueror/SPLConqueror/CommandLine/bin/Release/"
        f"CommandLine.exe {container_artifact_repo}/script.a"
    )
    client.containers.run(
        image=config.docker_image,
        command=command,
        remove=True,
        volumes={
            str(host_artifact_repo): {
                "bind": container_artifact_repo,
                "mode": "rw",
            }
        },
    )

    configs = logs_module.extract_samples(str(host_artifact_repo))
    return sampling_module._list_to_dict(
        configs,
        feature_model_context.binary_options,
        feature_model_context.numeric_options,
    )


def _import_splc2py_module(module_name: str):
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


def _preview_sample(samples: list[dict[str, object]]) -> dict[str, object] | None:
    if not samples:
        return None
    return samples[0]



# C:/Users/ericz/Desktop/Bachelorarbeit/Coding/.venv/Scripts/python.exe BachelorarbeitEZ/postgresql-messungen/Sampling/generate_postgresql_configs.py
def main() -> None:
    # Step 1: Load and validate configuration
    config = load_config()
    ensure_output_directories(config)
    print_config_summary(config)

    # Step 2: Check Docker backend and image availability
    check_docker_backend(config)

    # Step 3: Load the feature model and summarize its structure for debugging
    feature_model_context = load_feature_model_context(config)
    print_feature_model_summary(feature_model_context)

    # Step 4: Execute distribution-aware sampling via splc2py
    raw_sampling_results = run_raw_sampling(config, feature_model_context)
    print_raw_sampling_summary(raw_sampling_results)

    print("Step 4 complete: distribution-aware sampling results were generated and logged.")


if __name__ == "__main__":
    main()