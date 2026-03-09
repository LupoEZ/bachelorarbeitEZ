from __future__ import annotations

import importlib
import itertools
import json
import random
import sys
import tempfile
import uuid
import xml.etree.ElementTree as ET
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import cast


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
}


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
        xml_tree=cast(ET.ElementTree, xml_tree),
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
    print()


def run_splc_sampling(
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


def print_splc_sampling_summary(splc_results: SPLCSamplingResults) -> None:
    print("SPLC sampling summary:")
    print(
        "  distribution_aware_sample_count: "
        f"{len(splc_results.distribution_aware_samples)}"
    )
    print("  distribution_aware_preview_head:")
    _print_preview_rows(_preview_rows(splc_results.distribution_aware_samples))
    print()


def normalize_distribution_aware_samples(
    splc_results: SPLCSamplingResults,
    feature_model_context: FeatureModelContext,
) -> CanonicalSampleTable:
    canonical_columns = (
        list(feature_model_context.binary_options)
        + list(feature_model_context.numeric_options)
    )
    normalized_rows: list[dict[str, int | float]] = []

    for sample_index, sample in enumerate(splc_results.distribution_aware_samples, start=1):
        normalized_row: dict[str, int | float] = {}

        for option_name in feature_model_context.binary_options:
            if option_name not in sample:
                raise ValueError(
                    "Distribution-aware sample is missing binary option "
                    f"'{option_name}' in row {sample_index}."
                )

            normalized_row[option_name] = _normalize_binary_value(
                sample[option_name],
                option_name,
                sample_index,
            )

        for option_name in feature_model_context.numeric_options:
            if option_name not in sample:
                raise ValueError(
                    "Distribution-aware sample is missing numeric option "
                    f"'{option_name}' in row {sample_index}."
                )

            normalized_row[option_name] = _normalize_numeric_value(
                sample[option_name],
                option_name,
                sample_index,
            )

        normalized_rows.append(normalized_row)

    return CanonicalSampleTable(columns=canonical_columns, rows=normalized_rows)


def print_canonical_table_summary(
    canonical_table: CanonicalSampleTable,
    label: str,
) -> None:
    print(f"{label} summary:")
    print(f"  row_count: {len(canonical_table.rows)}")
    print(f"  columns: {canonical_table.columns}")
    print("  preview_head:")
    _print_preview_rows(_preview_rows(canonical_table.rows))
    print()


def run_random_sampling(
    config: SamplingConfig,
    feature_model_context: FeatureModelContext,
) -> tuple[CanonicalSampleTable, dict[str, list[float]], int, int, int]:
    binary_configurations = _build_postgresql_binary_configurations(
        feature_model_context.binary_options,
    )
    numeric_value_map = _extract_postgresql_numeric_value_map(
        feature_model_context.xml_tree,
        feature_model_context.numeric_options,
    )
    numeric_tuples = _build_numeric_tuples(
        feature_model_context.numeric_options,
        numeric_value_map,
    )

    if not binary_configurations:
        raise RuntimeError("Random sampling found no valid binary configurations.")

    if not numeric_tuples:
        raise RuntimeError("Random sampling found no valid numeric tuples.")

    configuration_space_size = len(binary_configurations) * len(numeric_tuples)
    if config.random_count > configuration_space_size:
        raise ValueError(
            "Requested random_count exceeds the available full configuration space: "
            f"{config.random_count} > {configuration_space_size}."
        )

    rng = random.Random(config.random_seed)
    selected_indices = rng.sample(range(configuration_space_size), config.random_count)

    random_rows: list[dict[str, int | float]] = []
    numeric_tuple_count = len(numeric_tuples)
    for index in selected_indices:
        binary_index, numeric_index = divmod(index, numeric_tuple_count)
        random_rows.append(
            _build_canonical_row(
                feature_model_context.binary_options,
                feature_model_context.numeric_options,
                binary_configurations[binary_index],
                numeric_tuples[numeric_index],
            )
        )

    return (
        CanonicalSampleTable(
            columns=list(feature_model_context.binary_options)
            + list(feature_model_context.numeric_options),
            rows=random_rows,
        ),
        numeric_value_map,
        configuration_space_size,
        len(binary_configurations),
        len(numeric_tuples),
    )


def print_random_sampling_summary(
    random_table: CanonicalSampleTable,
    numeric_value_map: dict[str, list[float]],
    configuration_space_size: int,
    binary_configuration_count: int,
    numeric_tuple_count: int,
) -> None:
    print("Random sampling summary:")
    print(f"  binary_configuration_count: {binary_configuration_count}")
    print(f"  numeric_tuple_count: {numeric_tuple_count}")
    print(f"  configuration_space_size: {configuration_space_size}")
    print(f"  numeric_value_map: {numeric_value_map}")
    print(f"  random_sample_count: {len(random_table.rows)}")
    print("  random_preview_head:")
    _print_preview_rows(_preview_rows(random_table.rows))
    print()


def _load_splc2py_feature_model_class():
    splc2py_fmodel = _import_splc2py_module("splc2py.fmodel")
    return splc2py_fmodel.FeatureModel


def _build_postgresql_binary_configurations(
    binary_option_names: list[str],
) -> list[dict[str, int]]:
    if "root" not in binary_option_names:
        raise ValueError("PostgreSQL binary options must contain 'root'.")

    optional_binary_options = [
        option_name for option_name in binary_option_names if option_name != "root"
    ]
    configurations: list[dict[str, int]] = []

    for option_values in itertools.product((0, 1), repeat=len(optional_binary_options)):
        configuration = {"root": 1}
        for option_name, option_value in zip(optional_binary_options, option_values):
            configuration[option_name] = option_value
        configurations.append(configuration)

    return configurations


def _extract_postgresql_numeric_value_map(
    xml_tree: ET.ElementTree,
    numeric_option_names: list[str],
) -> dict[str, list[float]]:
    root = xml_tree.getroot()
    if root is None:
        raise ValueError("Feature model XML has no root element.")

    numeric_section = root.find("numericOptions")
    if numeric_section is None:
        raise ValueError("Feature model is missing the 'numericOptions' section.")

    value_map: dict[str, list[float]] = {}
    for option_node in numeric_section.findall("configurationOption"):
        option_name = _require_child_text(option_node, "name")
        if option_name not in numeric_option_names:
            continue

        current_value = float(_require_child_text(option_node, "minValue"))
        max_value = float(_require_child_text(option_node, "maxValue"))
        step_multiplier = _extract_postgresql_step_multiplier(
            _require_child_text(option_node, "stepFunction"),
            option_name,
        )
        values = [current_value]

        while current_value < max_value:
            next_value = current_value * step_multiplier
            if next_value <= current_value:
                raise ValueError(
                    "Numeric step function must increase monotonically for option "
                    f"'{option_name}', got {next_value} after {current_value}."
                )
            if next_value > max_value:
                break

            values.append(next_value)
            current_value = next_value

        value_map[option_name] = values

    missing_option_names = [
        option_name for option_name in numeric_option_names if option_name not in value_map
    ]
    if missing_option_names:
        missing = ", ".join(missing_option_names)
        raise ValueError(f"Missing numeric domains for: {missing}")

    return value_map


def _extract_postgresql_step_multiplier(expression: str, option_name: str) -> float:
    normalized_expression = expression.replace(" ", "")
    prefix = f"{option_name}*"
    if not normalized_expression.startswith(prefix):
        raise ValueError(
            f"Unsupported step function for '{option_name}': {expression}"
        )

    multiplier_text = normalized_expression.removeprefix(prefix)
    try:
        return float(multiplier_text)
    except ValueError as error:
        raise ValueError(
            f"Unsupported step multiplier for '{option_name}': {expression}"
        ) from error


def _build_numeric_tuples(
    numeric_option_names: list[str],
    numeric_value_map: Mapping[str, Sequence[float]],
) -> list[dict[str, float]]:
    if not numeric_option_names:
        return [{}]

    value_lists = [list(numeric_value_map[option_name]) for option_name in numeric_option_names]
    return [
        {
            option_name: float(option_value)
            for option_name, option_value in zip(numeric_option_names, option_values)
        }
        for option_values in itertools.product(*value_lists)
    ]


def _build_canonical_row(
    binary_option_names: list[str],
    numeric_option_names: list[str],
    binary_values: Mapping[str, int],
    numeric_values: Mapping[str, float],
) -> dict[str, int | float]:
    row: dict[str, int | float] = {}

    for option_name in binary_option_names:
        row[option_name] = int(binary_values[option_name])

    for option_name in numeric_option_names:
        row[option_name] = float(numeric_values[option_name])

    return row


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


def _require_child_text(node: ET.Element, child_name: str) -> str:
    child = node.find(child_name)
    if child is None or child.text is None or not child.text.strip():
        raise ValueError(f"Missing required XML field '{child_name}'.")
    return child.text.strip()


def _validate_int(value: object, key: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{key} must be an integer, got {type(value).__name__}")
    return value


def _normalize_binary_value(value: object, option_name: str, sample_index: int) -> int:
    if isinstance(value, bool):
        return int(value)

    if isinstance(value, int):
        if value in (0, 1):
            return value
        raise ValueError(
            f"Binary option '{option_name}' in row {sample_index} must be 0 or 1, got {value}."
        )

    if isinstance(value, float):
        if value in (0.0, 1.0):
            return int(value)
        raise ValueError(
            f"Binary option '{option_name}' in row {sample_index} must be 0 or 1, got {value}."
        )

    raise TypeError(
        f"Binary option '{option_name}' in row {sample_index} has unsupported type "
        f"{type(value).__name__}."
    )


def _normalize_numeric_value(value: object, option_name: str, sample_index: int) -> float:
    if isinstance(value, bool):
        raise TypeError(
            f"Numeric option '{option_name}' in row {sample_index} must not be boolean."
        )

    if isinstance(value, (int, float)):
        return float(value)

    raise TypeError(
        f"Numeric option '{option_name}' in row {sample_index} has unsupported type "
        f"{type(value).__name__}."
    )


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


def _preview_rows(
    samples: Sequence[Mapping[str, object]],
) -> list[Mapping[str, object]]:
    if not samples:
        return []
    return list(samples[:5])


def _print_preview_rows(rows: Sequence[Mapping[str, object]]) -> None:
    if not rows:
        print("    <empty>")
        return

    for row_index, row in enumerate(rows, start=1):
        print(f"    row {row_index}: {dict(row)}")



# C:/Users/ericz/Desktop/Bachelorarbeit/Coding/.venv/Scripts/python.exe BachelorarbeitEZ/postgresql-messungen/Sampling/generate_postgresql_configs.py
def main() -> None:
    # Step 1: Load and validate configuration
    config = load_config()
    ensure_output_directories(config)
    print_config_summary(config)
    print()

    # Step 2: Check Docker backend and image availability
    check_docker_backend(config)
    print()

    # Step 3: Load the feature model and summarize its structure for debugging
    feature_model_context = load_feature_model_context(config)
    print_feature_model_summary(feature_model_context)

    # Step 4: Execute distribution-aware sampling via splc2py
    splc_sampling_results = run_splc_sampling(config, feature_model_context)
    print_splc_sampling_summary(splc_sampling_results)
    print()

    # Step 5: Normalize the distribution-aware SPLC output into a canonical table
    canonical_distribution_aware_table = normalize_distribution_aware_samples(
        splc_sampling_results,
        feature_model_context,
    )
    print_canonical_table_summary(
        canonical_distribution_aware_table,
        "Canonical distribution-aware table",
    )
    print()

    # Step 6: Generate full random configurations without SPLConqueror
    random_table, numeric_value_map, configuration_space_size, binary_configuration_count, numeric_tuple_count = run_random_sampling(
        config,
        feature_model_context,
    )
    print_random_sampling_summary(
        random_table,
        numeric_value_map,
        configuration_space_size,
        binary_configuration_count,
        numeric_tuple_count,
    )
    print()
    print("Step 6 complete: random-based samples were generated as full canonical configurations.")


if __name__ == "__main__":
    main()