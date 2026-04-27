from __future__ import annotations

from final_result_builder import FinalResultBuilder
from preprocess import Preprocessor
from random_sampling import PostgresqlRandomSampler
from splc_sampling import SplcSampler

'''
mkdir -p "$HOME/.cache/splc2py_tmp" && \
TMPDIR="$HOME/.cache/splc2py_tmp" \
DOCKER_HOST=unix:///home/ericz/.docker/desktop/docker.sock \
/home/ericz/Documents/Bachelorarbeit/Coding/.venv/bin/python \
BachelorarbeitEZ/postgresql-messungen/Sampling/generator-code/generate_postgresql_configs.py
'''
def main() -> None:
    # Step 1: Load and validate configuration
    config = Preprocessor.load_config()
    Preprocessor.ensure_output_directories(config)
    Preprocessor.print_config_summary(config)
    print()

    # Step 2: Check Docker backend and image availability
    Preprocessor.check_docker_backend(config)
    print()

    # Step 3: Load the feature model and summarize its structure for debugging
    feature_model_context = Preprocessor.load_feature_model_context(config)
    Preprocessor.print_feature_model_summary(feature_model_context)

    # Step 4: Execute distribution-aware sampling via splc2py
    splc_sampling_results = SplcSampler.run(config, feature_model_context)
    SplcSampler.print_sampling_summary(splc_sampling_results)
    print()

    # Step 5: Normalize the distribution-aware SPLC output into a canonical table
    canonical_distribution_aware_table = SplcSampler.normalize_distribution_aware_samples(
        splc_sampling_results,
        feature_model_context,
    )
    SplcSampler.print_canonical_table_summary(
        canonical_distribution_aware_table,
        "Canonical distribution-aware table",
    )
    print()

    # Step 6: Generate full random configurations without SPLConqueror
    random_table, numeric_value_map, configuration_space_size, binary_configuration_count, numeric_tuple_count = PostgresqlRandomSampler.run(
        config,
        feature_model_context,
    )
    PostgresqlRandomSampler.print_summary(
        random_table,
        numeric_value_map,
        configuration_space_size,
        binary_configuration_count,
        numeric_tuple_count,
    )
    print()

    # Step 7: Build hybrid union and deduplicate across full option vectors
    hybrid_sampling_result = FinalResultBuilder.build_hybrid_sampling_result(
        config,
        canonical_distribution_aware_table,
        random_table,
    )
    FinalResultBuilder.print_hybrid_result_summary(hybrid_sampling_result)
    print()

    # Steps 8+9: Assign config_ids (1..n in sorted order) and write configs.csv
    csv_export_result = FinalResultBuilder.export_csv_with_config_ids(
        config,
        hybrid_sampling_result,
    )
    FinalResultBuilder.print_csv_export_summary(csv_export_result)
    print()

    # Step 10: Write reproducibility metadata next to the CSV artifact
    metadata_export_result = FinalResultBuilder.export_metadata(
        config,
        hybrid_sampling_result,
        csv_export_result,
    )
    FinalResultBuilder.print_metadata_export_summary(metadata_export_result)


if __name__ == "__main__":
    main()