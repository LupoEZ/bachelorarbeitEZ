from __future__ import annotations

import importlib
import json
from dataclasses import dataclass
from pathlib import Path


ARTIFACT_ROOT = Path(__file__).resolve().parents[2]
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


def main() -> None:
    config = load_config()
    ensure_output_directories(config)
    print_config_summary(config)
    check_docker_backend(config)
    print("Step 2 complete: configuration and Docker backend were validated.")


if __name__ == "__main__":
    main()