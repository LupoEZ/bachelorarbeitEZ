#!/bin/bash
#SBATCH --job-name=xz-smoke
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=1G
#SBATCH --time=00:05:00
#SBATCH --partition=edison5b

set -euo pipefail

HOME_DIR="${HOME}"
XZ_BIN="${XZ_BIN:-$HOME_DIR/tools/xz-5.8.3/bin/xz}"
SCRATCH_DIR="/tmp/$USER/xz_smoke_${SLURM_JOB_ID:-$$}"
TEST_FILE="$SCRATCH_DIR/test.txt"
OUTPUT_FILE="$TEST_FILE.xz"

cleanup() {
    rm -rf "$SCRATCH_DIR"
}
trap cleanup EXIT

echo "=== xz smoke test start ==="
echo "date: $(date -u +"%Y-%m-%dT%H:%M:%SZ")"
echo "node: $(hostname)"
echo "job_id: ${SLURM_JOB_ID:-none}"
echo "pwd: $(pwd)"
echo "scratch: $SCRATCH_DIR"
echo "xz_bin: $XZ_BIN"

if [[ ! -x "$XZ_BIN" ]]; then
    echo "ERROR: xz binary not found or not executable: $XZ_BIN" >&2
    exit 2
fi

echo "=== xz version ==="
"$XZ_BIN" --version

echo "=== time availability ==="
echo "command -v time: $(command -v time || true)"
echo "which time: $(which time 2>/dev/null || true)"
if [[ -e /bin/time ]]; then
    echo "/bin/time exists"
else
    echo "/bin/time missing"
fi
if [[ -e /usr/bin/time ]]; then
    echo "/usr/bin/time exists"
else
    echo "/usr/bin/time missing"
fi

mkdir -p "$SCRATCH_DIR"
printf 'hello xz smoke test\n%.0s' {1..10000} > "$TEST_FILE"

echo "=== input stats ==="
stat -c 'input_size_bytes=%s path=%n' "$TEST_FILE"

echo "=== builtin time smoke run ==="
time "$XZ_BIN" -k -f "$TEST_FILE"

if [[ ! -f "$OUTPUT_FILE" ]]; then
    echo "ERROR: Expected compressed file missing: $OUTPUT_FILE" >&2
    exit 3
fi

echo "=== output stats ==="
stat -c 'output_size_bytes=%s path=%n' "$OUTPUT_FILE"

echo "=== decompression preview ==="
"$XZ_BIN" -dc "$OUTPUT_FILE" | head -n 3

echo "=== xz smoke test done ==="
