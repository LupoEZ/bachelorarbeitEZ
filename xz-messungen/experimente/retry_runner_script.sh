#!/bin/bash
#SBATCH --job-name=xz-retry
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=00:10:00
#SBATCH --exclusive
#SBATCH --partition=edison5b

set -euo pipefail

RUN_ID="${1:-}"
RESULTS_DIRNAME="${2:-retry_results}"

if [[ -z "$RUN_ID" ]]; then
    echo "Usage: $0 <run_id> [results_dirname]" >&2
    exit 2
fi
if [[ "$RUN_ID" != *"__"* ]]; then
    echo "ERROR: Invalid run_id (expected <config_id>__<workload_id>): $RUN_ID" >&2
    exit 2
fi
if [[ -z "$RESULTS_DIRNAME" ]]; then
    echo "ERROR: results_dirname must not be empty" >&2
    exit 2
fi
if [[ "$RESULTS_DIRNAME" == *"/"* || "$RESULTS_DIRNAME" == *"\\"* ]]; then
    echo "ERROR: results_dirname must be a single directory name without path separators: $RESULTS_DIRNAME" >&2
    exit 2
fi

CONFIG_ID="${RUN_ID%%__*}"
WORKLOAD_ID="${RUN_ID#*__}"

# ──────────────────────────────────────────────────────────────────────────────
# Retry runner for one explicit XZ rerun.
# Contract:
# - Called as: bash retry_runner_script.sh <run_id> [results_dirname]
# - Expects per-run metadata under:
#     /home/ez12kyso/testing/xz-measurements/<results_dirname>/<run_id>/util-generated/
# - Writes results/logs back into:
#     /home/ez12kyso/testing/xz-measurements/<results_dirname>/<run_id>/{results,logs}
#
# Fixed root layout on VM (intentionally hardcoded)
# Campaign folder under ROOT is selected via results_dirname (2nd CLI arg).
# ──────────────────────────────────────────────────────────────────────────────
ROOT="/home/ez12kyso/testing/xz-measurements"
RUN_DIR="$ROOT/$RESULTS_DIRNAME/$RUN_ID"
UTIL_DIR="$RUN_DIR/util-generated"
RESULTS_HOME="$RUN_DIR/results"
LOGS_HOME="$RUN_DIR/logs"

RUN_SPEC_SRC="$UTIL_DIR/run-spec.json"
WORKLOAD_SPEC_SRC="$UTIL_DIR/workload-spec.json"
XZ_COMMAND_PREVIEW_SRC="$UTIL_DIR/xz-command.txt"

mkdir -p "$RESULTS_HOME" "$LOGS_HOME"

exec > >(tee -a "$LOGS_HOME/stdout.log") \
     2> >(tee -a "$LOGS_HOME/stderr.log" >&2)

# ──────────────────────────────────────────────────────────────────────────────
# Paths – tools live in a testrun/ directory on shared home filesystem
# ──────────────────────────────────────────────────────────────────────────────
HOME_DIR="$HOME"
TESTRUN_DIR="${TESTRUN_DIR:-$HOME_DIR/testrun}"
XZ_SRC_DIR="$HOME_DIR/tools/xz-5.8.3"
XZ_BIN_SRC_PATH="$XZ_SRC_DIR/bin/xz"
WORKLOADS_SRC_DIR="$ROOT/workloads"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENERGY_WRAPPER="exec_bash.py"
ENERGY_WRAPPER_SRC_PATH="$TESTRUN_DIR/$ENERGY_WRAPPER"
RESOLVE_INPUT_HELPER_SRC="$SCRIPT_DIR/resolve_input_src_path.py"
EXTRACT_ARGS_HELPER_SRC="$SCRIPT_DIR/extract_xz_args.py"
RUN_XZ_HELPER_SRC="$SCRIPT_DIR/run_xz_with_gnu_time.py"
WRITE_MEASUREMENT_HELPER_SRC="$SCRIPT_DIR/write_measurement_json.py"

# ──────────────────────────────────────────────────────────────────────────────
# 0) Sanity checks and fixed inputs
# ──────────────────────────────────────────────────────────────────────────────
if [[ ! -d "$RUN_DIR" ]]; then
    echo "ERROR: Missing run directory: $RUN_DIR" >&2
    exit 2
fi
if [[ ! -f "$RUN_SPEC_SRC" ]]; then
    echo "ERROR: Missing per-run run-spec.json: $RUN_SPEC_SRC" >&2
    exit 2
fi
if [[ ! -f "$WORKLOAD_SPEC_SRC" ]]; then
    echo "ERROR: Missing per-run workload-spec.json: $WORKLOAD_SPEC_SRC" >&2
    exit 2
fi
if [[ ! -f "$XZ_COMMAND_PREVIEW_SRC" ]]; then
    echo "ERROR: Missing per-run xz-command.txt: $XZ_COMMAND_PREVIEW_SRC" >&2
    exit 2
fi
if [[ ! -x "$XZ_BIN_SRC_PATH" ]]; then
    echo "ERROR: Missing xz binary: $XZ_BIN_SRC_PATH" >&2
    exit 2
fi
if [[ ! -d "$WORKLOADS_SRC_DIR" ]]; then
    echo "ERROR: Missing workloads directory: $WORKLOADS_SRC_DIR" >&2
    exit 2
fi
if [[ ! -f "$ENERGY_WRAPPER_SRC_PATH" ]]; then
    echo "ERROR: Missing energy wrapper: $ENERGY_WRAPPER_SRC_PATH" >&2
    exit 2
fi
for helper in \
    "$RESOLVE_INPUT_HELPER_SRC" \
    "$EXTRACT_ARGS_HELPER_SRC" \
    "$RUN_XZ_HELPER_SRC" \
    "$WRITE_MEASUREMENT_HELPER_SRC"; do
    if [[ ! -f "$helper" ]]; then
        echo "ERROR: Missing helper script: $helper" >&2
        exit 2
    fi
done
if ! command -v python3 >/dev/null 2>&1; then
    echo "ERROR: Required command not found in PATH: python3" >&2
    exit 2
fi
if [[ ! -x /usr/bin/time ]]; then
    echo "ERROR: GNU time expected at /usr/bin/time but was not found on this node" >&2
    exit 2
fi

# ──────────────────────────────────────────────────────────────────────────────
# 1) Scratch setup (node-local, fast I/O)
# ──────────────────────────────────────────────────────────────────────────────
SCRATCH="/tmp/$USER/xz_run_${SLURM_JOB_ID:-$$}_${RUN_ID}"
TOOL_STAGING_DIR="$SCRATCH/tools"
WORK_DIR="$SCRATCH/workdir"
XZ_DST_DIR="$TOOL_STAGING_DIR/xz-5.8.3"
XZ_BIN_DST_PATH="$XZ_DST_DIR/bin/xz"
ENERGY_WRAPPER_DST_PATH="$WORK_DIR/$ENERGY_WRAPPER"
RESOLVE_INPUT_HELPER_DST="$WORK_DIR/resolve_input_src_path.py"
EXTRACT_ARGS_HELPER_DST="$WORK_DIR/extract_xz_args.py"
RUN_XZ_HELPER_DST="$WORK_DIR/run_xz_with_gnu_time.py"
WRITE_MEASUREMENT_HELPER_DST="$WORK_DIR/write_measurement_json.py"
RUN_SPEC_DST_PATH="$WORK_DIR/run-spec.json"
WORKLOAD_SPEC_DST_PATH="$WORK_DIR/workload-spec.json"
MEASUREMENT_PATH="$RESULTS_HOME/measurement.json"

# Energy metering
ENERGY_TMP="/tmp/$USER/energy"
ENERGY_REPO_DIR="$TESTRUN_DIR/energy-metering-master"
ENERGY_REPO_SCRATCH_DIR="$TOOL_STAGING_DIR/energy-metering-master"
ENERGY_CONFIG="$HOME_DIR/configs/config.yaml"
ENERGY_RESULTS_HOME="$RESULTS_HOME/energy"
ENERGY_VENV_DIR="$SCRATCH/environments/energy_env"
RESULTS_PERSISTED=0
RUN_RC=999

mkdir -p "$TOOL_STAGING_DIR"
mkdir -p "$WORK_DIR"
mkdir -p "$SCRATCH/environments"
rm -rf "$ENERGY_TMP"
mkdir -p "$ENERGY_TMP"

if [[ ! -d "$ENERGY_REPO_DIR" ]]; then
    echo "ERROR: Missing energy-metering repo: $ENERGY_REPO_DIR" >&2
    exit 2
fi
if [[ ! -f "$ENERGY_CONFIG" ]]; then
    echo "ERROR: Missing energy config: $ENERGY_CONFIG" >&2
    exit 2
fi

# ──────────────────────────────────────────────────────────────────────────────
# 2) Stage tools and per-run metadata into scratch
# ──────────────────────────────────────────────────────────────────────────────
# The xz binary, energy wrapper, and run metadata are copied into scratch so
# that the actual benchmark run is isolated from concurrent jobs.
#
# Important:
# - Workloads are expected to already exist as prepared `.tar` files under the
#   shared workloads/ directory.
# - The selected `.tar` file is NOT used in-place during the benchmark.
# - It is copied into scratch before the measurement starts.

cp -a "$XZ_SRC_DIR" "$XZ_DST_DIR"
cp -f "$ENERGY_WRAPPER_SRC_PATH" "$ENERGY_WRAPPER_DST_PATH"
cp -f "$RESOLVE_INPUT_HELPER_SRC" "$RESOLVE_INPUT_HELPER_DST"
cp -f "$EXTRACT_ARGS_HELPER_SRC" "$EXTRACT_ARGS_HELPER_DST"
cp -f "$RUN_XZ_HELPER_SRC" "$RUN_XZ_HELPER_DST"
cp -f "$WRITE_MEASUREMENT_HELPER_SRC" "$WRITE_MEASUREMENT_HELPER_DST"
cp -f "$RUN_SPEC_SRC" "$RUN_SPEC_DST_PATH"
cp -f "$WORKLOAD_SPEC_SRC" "$WORKLOAD_SPEC_DST_PATH"
rm -rf "$ENERGY_REPO_SCRATCH_DIR"
cp -a "$ENERGY_REPO_DIR" "$ENERGY_REPO_SCRATCH_DIR"

# ──────────────────────────────────────────────────────────────────────────────
# 3) Setup energy venv (kept as close as possible to the PostgreSQL runner)
# ──────────────────────────────────────────────────────────────────────────────
python3 -m venv "$ENERGY_VENV_DIR"
# shellcheck disable=SC1090
source "$ENERGY_VENV_DIR/bin/activate"

python3 -m pip install --no-cache-dir --upgrade "pip<24.1" setuptools wheel
python3 -m pip install --no-cache-dir --no-deps "$ENERGY_REPO_SCRATCH_DIR"
python3 -m pip install --no-cache-dir \
    "hydra-core==1.3.2" \
    "omegaconf==2.3.0" \
    "paho-mqtt==1.6.1" \
    "pandas==2.2.2" \
    "requests==2.31.0" \
    "psutil==5.9.8" \
    "joblib==1.4.2"

python3 -c "import swsEnergyMetering.mqttEnergy; print('=== energy package import: OK ===')"

# ──────────────────────────────────────────────────────────────────────────────
# Cleanup
# ──────────────────────────────────────────────────────────────────────────────
# Cleanup removes the whole scratch directory, which also deletes:
# - the scratch-local input corpus copy
# - the scratch-local compressed output file
# - all staged tool copies
cleanup() {
    mkdir -p "$RESULTS_HOME" 2>/dev/null || true
    mkdir -p "$LOGS_HOME" 2>/dev/null || true

    if [[ -d "$ENERGY_TMP" ]]; then
        mkdir -p "$ENERGY_RESULTS_HOME" 2>/dev/null || true
        cp -r "$ENERGY_TMP/." "$ENERGY_RESULTS_HOME/" 2>/dev/null || true
    fi

    deactivate 2>/dev/null || true
    rm -rf "$SCRATCH"
    rm -rf "$ENERGY_TMP"
}
trap cleanup EXIT

# ──────────────────────────────────────────────────────────────────────────────
# 4) Resolve the concrete workload file for this run
# ──────────────────────────────────────────────────────────────────────────────
echo "=== job start:  $(date) ==="
echo "=== run_id:     $RUN_ID ==="
echo "=== results_dir:$RESULTS_DIRNAME ==="
echo "=== config_id:  $CONFIG_ID ==="
echo "=== workload_id:$WORKLOAD_ID ==="
echo "=== node:       $(hostname) ==="
echo "=== scratch:    $SCRATCH ==="
echo "=== xz binary:  $XZ_BIN_DST_PATH ==="

export RUN_SPEC_PATH="$RUN_SPEC_DST_PATH"
export WORKLOADS_SRC_DIR
export WORK_DIR
export XZ_BIN="$XZ_BIN_DST_PATH"

INPUT_SRC_PATH="$(python3 "$RESOLVE_INPUT_HELPER_DST" --run-spec "$RUN_SPEC_DST_PATH" --workloads-dir "$WORKLOADS_SRC_DIR")"

if [[ ! -f "$INPUT_SRC_PATH" ]]; then
    echo "ERROR: Input workload file missing: $INPUT_SRC_PATH" >&2
    exit 2
fi

# ──────────────────────────────────────────────────────────────────────────────
# 5) Copy the selected `.tar` workload into scratch
# ──────────────────────────────────────────────────────────────────────────────
# The benchmark uses only the scratch-local copy so that parallel jobs cannot
# interfere with each other through shared input/output paths.
INPUT_BASENAME="$(basename "$INPUT_SRC_PATH")"
INPUT_WORK_PATH="$WORK_DIR/$INPUT_BASENAME"
cp -f "$INPUT_SRC_PATH" "$INPUT_WORK_PATH"
OUTPUT_WORK_PATH="$INPUT_WORK_PATH.xz"
TIME_OUTPUT_PATH="$WORK_DIR/time_result.csv"

INPUT_SIZE_BYTES="$(stat -c %s "$INPUT_WORK_PATH")"

echo "=== input path:  $INPUT_WORK_PATH ==="
echo "=== input bytes: $INPUT_SIZE_BYTES ==="

# ──────────────────────────────────────────────────────────────────────────────
# 6) Resolve the concrete xz CLI arguments for this run
# ──────────────────────────────────────────────────────────────────────────────
XZ_ARGS_JSON="$(python3 "$EXTRACT_ARGS_HELPER_DST" --run-spec "$RUN_SPEC_DST_PATH")"

export XZ_ARGS_JSON INPUT_WORK_PATH TIME_OUTPUT_PATH

# ──────────────────────────────────────────────────────────────────────────────
# 7) Run the xz benchmark under GNU time and the energy wrapper
# ──────────────────────────────────────────────────────────────────────────────
# Contract for now:
# - GNU time must exist at /usr/bin/time on the Slurm node
# - xz runs on the scratch-local corpus copy
# - the compressed output is also created in scratch
set +e
python3 "$ENERGY_WRAPPER_DST_PATH" python3 "$RUN_XZ_HELPER_DST" \
    --time-bin /usr/bin/time \
    --time-output "$TIME_OUTPUT_PATH" \
    --xz-bin "$XZ_BIN_DST_PATH" \
    --input-path "$INPUT_WORK_PATH" \
    --xz-args-json "$XZ_ARGS_JSON"
RUN_RC=$?
set -e

if [[ $RUN_RC -ne 0 ]]; then
    echo "ERROR: xz command failed with rc=$RUN_RC" >&2
    exit "$RUN_RC"
fi

if [[ ! -f "$OUTPUT_WORK_PATH" ]]; then
    echo "ERROR: Expected compressed output missing: $OUTPUT_WORK_PATH" >&2
    exit 3
fi
if [[ ! -f "$TIME_OUTPUT_PATH" ]]; then
    echo "ERROR: Expected GNU time output missing: $TIME_OUTPUT_PATH" >&2
    exit 3
fi

# ──────────────────────────────────────────────────────────────────────────────
# 8) Collect raw measurement values and write measurement.json
# ──────────────────────────────────────────────────────────────────────────────
OUTPUT_SIZE_BYTES="$(stat -c %s "$OUTPUT_WORK_PATH")"

python3 "$WRITE_MEASUREMENT_HELPER_DST" \
    --run-id "$RUN_ID" \
    --config-id "$CONFIG_ID" \
    --workload-id "$WORKLOAD_ID" \
    --run-spec "$RUN_SPEC_DST_PATH" \
    --workload-spec "$WORKLOAD_SPEC_DST_PATH" \
    --time-csv "$TIME_OUTPUT_PATH" \
    --output-work-path "$OUTPUT_WORK_PATH" \
    --prepared-input-path "$INPUT_WORK_PATH" \
    --input-size-bytes "$INPUT_SIZE_BYTES" \
    --output-size-bytes "$OUTPUT_SIZE_BYTES" \
    --measurement-path "$MEASUREMENT_PATH"

RESULTS_PERSISTED=1

# ──────────────────────────────────────────────────────────────────────────────
# 9) Final reporting; cleanup happens automatically via trap
# ──────────────────────────────────────────────────────────────────────────────
echo "=== results saved to: $RESULTS_HOME ==="
ls -lh "$RESULTS_HOME" || true
if [[ -d "$ENERGY_RESULTS_HOME" ]]; then
    echo "=== energy results saved to: $ENERGY_RESULTS_HOME ==="
    ls -lah "$ENERGY_RESULTS_HOME" || true
fi

echo "=== job done: $(date) ==="
exit 0
