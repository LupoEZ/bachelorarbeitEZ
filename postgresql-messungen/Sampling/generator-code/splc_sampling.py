"""SPLC-based sampling (via `splc2py` + Docker) and normalization."""

from __future__ import annotations

import importlib
import tempfile
import uuid
from pathlib import Path

from models import CanonicalSampleTable, FeatureModelContext, SPLCSamplingResults, SamplingConfig
from preview_utils import PreviewUtils
from splc2py_util import import_splc2py_module


class SplcSampler:
    @staticmethod
    def run(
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

    @staticmethod
    def print_sampling_summary(splc_results: SPLCSamplingResults) -> None:
        print("SPLC sampling summary:")
        print(
            "  distribution_aware_sample_count: "
            f"{len(splc_results.distribution_aware_samples)}"
        )
        print("  distribution_aware_preview_head:")
        PreviewUtils.print_preview_rows(
            PreviewUtils.preview_rows(splc_results.distribution_aware_samples)
        )
        print()

    @staticmethod
    def normalize_distribution_aware_samples(
        splc_results: SPLCSamplingResults,
        feature_model_context: FeatureModelContext,
    ) -> CanonicalSampleTable:
        canonical_columns = (
            list(feature_model_context.binary_options)
            + list(feature_model_context.numeric_options)
        )
        normalized_rows: list[dict[str, int | float]] = []

        for sample_index, sample in enumerate(
            splc_results.distribution_aware_samples,
            start=1,
        ):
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

    @staticmethod
    def print_canonical_table_summary(
        canonical_table: CanonicalSampleTable,
        label: str,
    ) -> None:
        print(f"{label} summary:")
        print(f"  row_count: {len(canonical_table.rows)}")
        print(f"  columns: {canonical_table.columns}")
        print("  preview_head:")
        PreviewUtils.print_preview_rows(PreviewUtils.preview_rows(canonical_table.rows))
        print()


def _sample_with_splc2py_docker(
    config: SamplingConfig,
    feature_model_context: FeatureModelContext,
    binary: str | None = None,
    hybrid: str | None = None,
    params: dict[str, object] | None = None,
) -> list[dict[str, object]]:
    sampling_module = import_splc2py_module("splc2py.sampling")
    splc_module = import_splc2py_module("splc2py._splc")
    preprocess_module = import_splc2py_module("splc2py._preprocess")
    logs_module = import_splc2py_module("splc2py._logs")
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
