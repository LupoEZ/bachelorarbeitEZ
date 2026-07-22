#!/bin/bash
#SBATCH --job-name=pg-run
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=00:10:00
#SBATCH --exclusive
#SBATCH --partition=edison5a

set -euo pipefail

# Runner script for one retry run.
# Contract:
# - Called as: bash retry_runner_script.sh <run_id> [results_dir_name]
# - Uses fixed VM root layout:
#     /home/ez12kyso/testing/postgresql-measurements/<results_dir_name>/<run_id>/util-generated/postgresql.conf
#     /home/ez12kyso/testing/postgresql-measurements/<results_dir_name>/<run_id>/util-generated/oltpbench.xml
# - Writes results/logs back into:
#     /home/ez12kyso/testing/postgresql-measurements/<results_dir_name>/<run_id>/{results,logs}

RUN_ID="${1:-}"
if [[ -z "$RUN_ID" ]]; then
    echo "Usage: $0 <run_id>" >&2
    exit 2
fi
if [[ "$RUN_ID" != *"__"* ]]; then
    echo "ERROR: Invalid run_id (expected <config_id>__<workload_id>): $RUN_ID" >&2
    exit 2
fi

CONFIG_ID="${RUN_ID%%__*}"
WORKLOAD_ID="${RUN_ID#*__}"
WORKLOAD="${WORKLOAD_ID%%_*}"  # benchmark name (tpcc/ycsb/smallbank/voter)

# ──────────────────────────────────────────────────────────────────────────────
# Fixed root layout on VM (intentionally hardcoded)
# ──────────────────────────────────────────────────────────────────────────────
ROOT="/home/ez12kyso/testing/postgresql-measurements"
RESULTS_DIR_NAME="${2:-retry_results}"
RUN_DIR="$ROOT/$RESULTS_DIR_NAME/$RUN_ID"
UTIL_DIR="$RUN_DIR/util-generated"
RESULTS_HOME="$RUN_DIR/results"
LOGS_HOME="$RUN_DIR/logs"

PG_CONF_SRC="$UTIL_DIR/postgresql.conf"
WORKLOAD_XML_SRC="$UTIL_DIR/oltpbench.xml"

mkdir -p "$RESULTS_HOME" "$LOGS_HOME"

# Mirror stdout/stderr into per-run logs (Slurm stdout/stderr remains a fallback)
exec > >(tee -a "$LOGS_HOME/stdout.log") \
     2> >(tee -a "$LOGS_HOME/stderr.log" >&2)

# ──────────────────────────────────────────────────────────────────────────────
# Paths – tools live in a testrun/ directory on shared home filesystem
# ──────────────────────────────────────────────────────────────────────────────
HOME_DIR="$HOME"
TESTRUN_DIR="${TESTRUN_DIR:-$HOME_DIR/testrun}"

JAVA_SRC_DIR="$TESTRUN_DIR/jdk-11.0.30+7"
PG_SRC_DIR="$HOME_DIR/tools/postgresql-15"

JAR="oltpbench-1.0-jar-with-dependencies.jar"
LOG4J="log4j.properties"
PLUGIN_XML="config/plugin.xml"
ENERGY_WRAPPER="exec_bash.py"

JAR_SRC_PATH="$TESTRUN_DIR/$JAR"
LOG4J_SRC_PATH="$TESTRUN_DIR/$LOG4J"
PLUGIN_SRC_PATH="$TESTRUN_DIR/$PLUGIN_XML"
ENERGY_WRAPPER_SRC_PATH="$TESTRUN_DIR/$ENERGY_WRAPPER"

# ──────────────────────────────────────────────────────────────────────────────
# Sanity checks
# ──────────────────────────────────────────────────────────────────────────────
if [[ ! -d "$RUN_DIR" ]]; then
    echo "ERROR: Missing run directory: $RUN_DIR" >&2
    exit 2
fi
if [[ ! -f "$PG_CONF_SRC" ]]; then
    echo "ERROR: Missing per-run PostgreSQL config: $PG_CONF_SRC" >&2
    exit 2
fi
if [[ ! -f "$WORKLOAD_XML_SRC" ]]; then
    echo "ERROR: Missing per-run workload XML: $WORKLOAD_XML_SRC" >&2
    exit 2
fi

if [[ ! -f "$JAR_SRC_PATH" ]]; then
    echo "ERROR: Missing OLTPBench jar: $JAR_SRC_PATH" >&2
    exit 2
fi
if [[ ! -f "$LOG4J_SRC_PATH" ]]; then
    echo "ERROR: Missing log4j.properties: $LOG4J_SRC_PATH" >&2
    exit 2
fi
if [[ ! -f "$PLUGIN_SRC_PATH" ]]; then
    echo "ERROR: Missing plugin registry: $PLUGIN_SRC_PATH" >&2
    exit 2
fi
if [[ ! -f "$ENERGY_WRAPPER_SRC_PATH" ]]; then
    echo "ERROR: Missing energy wrapper: $ENERGY_WRAPPER_SRC_PATH" >&2
    exit 2
fi
if [[ ! -d "$JAVA_SRC_DIR" ]]; then
    echo "ERROR: Missing JDK directory: $JAVA_SRC_DIR" >&2
    exit 2
fi
if [[ ! -d "$PG_SRC_DIR" ]]; then
    echo "ERROR: Missing PostgreSQL directory: $PG_SRC_DIR" >&2
    exit 2
fi

# ──────────────────────────────────────────────────────────────────────────────
# Scratch setup (node-local, fast I/O)
# ──────────────────────────────────────────────────────────────────────────────
SCRATCH=/tmp/$USER/pg_run_${SLURM_JOB_ID:-$$}_${RUN_ID}
PGDATA=$SCRATCH/pgdata
PGPORT=5432
PGHOST=$PGDATA

OLTPB_DIR=$SCRATCH/oltpbench_run
OLTPB_CONFIG_DIR=$OLTPB_DIR/config
OLTPB_RESULTS_DIR=$OLTPB_DIR/results
TOOL_STAGING_DIR=$SCRATCH/tools
JAVA_DST_DIR=$TOOL_STAGING_DIR/jdk-11.0.30+7
PG_DST_DIR=$TOOL_STAGING_DIR/postgresql-15
JAR_DST_PATH=$OLTPB_DIR/$JAR
LOG4J_DST_PATH=$OLTPB_DIR/$LOG4J
WORKLOAD_DST_PATH=$OLTPB_DIR/oltpbench.xml
PLUGIN_DST_PATH=$OLTPB_CONFIG_DIR/plugin.xml
ENERGY_WRAPPER_DST_PATH=$OLTPB_DIR/$ENERGY_WRAPPER

# Energy metering
ENERGY_TMP=/tmp/$USER/energy
ENERGY_REPO_DIR="$TESTRUN_DIR/energy-metering-master"
ENERGY_REPO_SCRATCH_DIR="$TOOL_STAGING_DIR/energy-metering-master"
ENERGY_CONFIG="$HOME_DIR/configs/config.yaml"
ENERGY_RESULTS_HOME="$RESULTS_HOME/energy"
ENERGY_VENV_DIR="$SCRATCH/environments/energy_env"
RESULTS_PERSISTED=0
JAVA_RC=999
PGSTOP_RC=999
FINAL_RC=999

mkdir -p "$SCRATCH/pgdata"
mkdir -p "$OLTPB_CONFIG_DIR"
mkdir -p "$OLTPB_RESULTS_DIR"
mkdir -p "$TOOL_STAGING_DIR"
mkdir -p "$SCRATCH/environments"
rm -rf "$ENERGY_TMP"
mkdir -p "$ENERGY_TMP"

# ──────────────────────────────────────────────────────────────────────────────
# Copy tools/assets to scratch
# ──────────────────────────────────────────────────────────────────────────────
cp -a "$JAVA_SRC_DIR" "$JAVA_DST_DIR"
cp -a "$PG_SRC_DIR" "$PG_DST_DIR"
cp -f "$JAR_SRC_PATH" "$JAR_DST_PATH"
cp -f "$LOG4J_SRC_PATH" "$LOG4J_DST_PATH"
cp -f "$WORKLOAD_XML_SRC" "$WORKLOAD_DST_PATH"
cp -f "$PLUGIN_SRC_PATH" "$PLUGIN_DST_PATH"
cp -f "$ENERGY_WRAPPER_SRC_PATH" "$ENERGY_WRAPPER_DST_PATH"

export JAVA_HOME=$JAVA_DST_DIR
export PATH=$JAVA_HOME/bin:$PG_DST_DIR/bin:$PATH

for cmd in java initdb pg_ctl createdb psql; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        echo "ERROR: Required command not found in PATH: $cmd" >&2
        exit 2
    fi
done

if ! command -v python3 >/dev/null 2>&1; then
    echo "ERROR: Required command not found in PATH: python3" >&2
    exit 2
fi

if [[ ! -d "$ENERGY_REPO_DIR" ]]; then
    echo "ERROR: Missing energy-metering repo: $ENERGY_REPO_DIR" >&2
    exit 2
fi
if [[ ! -f "$ENERGY_CONFIG" ]]; then
    echo "ERROR: Missing energy config: $ENERGY_CONFIG" >&2
    exit 2
fi

# Copy energy-metering repo to scratch to avoid concurrent wheel builds from a shared source directory.
rm -rf "$ENERGY_REPO_SCRATCH_DIR"
cp -a "$ENERGY_REPO_DIR" "$ENERGY_REPO_SCRATCH_DIR"

# ──────────────────────────────────────────────────────────────────────────────
# Setup energy venv (kept identical to the smoke-test runner)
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

echo "=== job start:  $(date) ==="
echo "=== run_id:     $RUN_ID ==="
echo "=== config_id:  $CONFIG_ID ==="
echo "=== results_dir: $RESULTS_DIR_NAME ==="
echo "=== node:       $(hostname) ==="
echo "=== scratch:    $SCRATCH ==="
java -version 2>&1

# Ensure PostgreSQL is stopped and relevant artifacts are saved even on early exit
cleanup() {
    pg_ctl -D "$PGDATA" stop -m fast 2>/dev/null || true

    mkdir -p "$RESULTS_HOME" 2>/dev/null || true
    mkdir -p "$LOGS_HOME" 2>/dev/null || true

    if [[ $RESULTS_PERSISTED -ne 1 ]]; then
        if [[ -d "$OLTPB_RESULTS_DIR" ]]; then
            mkdir -p "$RESULTS_HOME/results" 2>/dev/null || true
            cp -r "$OLTPB_RESULTS_DIR/." "$RESULTS_HOME/results/" 2>/dev/null || true
        fi
        if [[ -f "$SCRATCH/pg.log" ]]; then
            cp "$SCRATCH/pg.log" "$LOGS_HOME/pg.log" 2>/dev/null || true
        fi
    fi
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
# 1) Init a fresh PostgreSQL instance in scratch
# ──────────────────────────────────────────────────────────────────────────────
initdb -D "$PGDATA" --no-locale --encoding=UTF8 --auth-local=peer --auth-host=md5

# ──────────────────────────────────────────────────────────────────────────────
# 2) Apply per-run settings + infrastructure settings
# ──────────────────────────────────────────────────────────────────────────────
cat >> "$PGDATA/postgresql.conf" << EOF

# --- run_id=$RUN_ID ---
EOF

# Append run-specific settings produced by orchestrator
cat "$PG_CONF_SRC" >> "$PGDATA/postgresql.conf"

# Append infrastructure settings used by the runner
cat >> "$PGDATA/postgresql.conf" << EOF

# --- Infrastructure (runner) ---
port                 = $PGPORT
listen_addresses     = 'localhost'
unix_socket_directories = '$PGDATA'

# Force password hashes compatible with older JDBC drivers
password_encryption  = md5
EOF

# Allow localhost connections for OLTPBench.
# Note: OLTPBench may connect as different DB users (e.g., "postgres"); therefore
# we allow all users/databases but restrict access to local machine only.
cat > "$PGDATA/pg_hba.conf" << EOF
# TYPE  DATABASE  USER  ADDRESS         METHOD
local   all       all                   trust
host    all       all   127.0.0.1/32    trust
host    all       all   ::1/128         trust
EOF

# ──────────────────────────────────────────────────────────────────────────────
# 3) Start PostgreSQL
# ──────────────────────────────────────────────────────────────────────────────
pg_ctl -D "$PGDATA" -l "$SCRATCH/pg.log" start -w
echo "=== PostgreSQL is ready ==="

# ──────────────────────────────────────────────────────────────────────────────
# 4) Create database and set password for JDBC access
# ──────────────────────────────────────────────────────────────────────────────
# Bootstrap via unix socket (peer auth), then set password for TCP/JDBC access.
PGHOST="$PGDATA" createdb -p "$PGPORT" "$WORKLOAD"
PGHOST="$PGDATA" psql -p "$PGPORT" -d postgres -v ON_ERROR_STOP=1 <<'SQL'
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'postgres') THEN
        CREATE ROLE postgres WITH LOGIN SUPERUSER;
    END IF;
END
$$;

ALTER USER ez12kyso PASSWORD 'tofuwarrior';
ALTER USER postgres  PASSWORD 'tofuwarrior';
SQL

# ──────────────────────────────────────────────────────────────────────────────
# 5) Run OLTPBench: create + load + execute
# ──────────────────────────────────────────────────────────────────────────────
echo "=== oltpbench start: $(date) ==="

cd "$OLTPB_DIR"

LOG4J_CONFIG="$LOG4J_DST_PATH"
echo "=== log4j config:    $LOG4J_CONFIG ==="

set +e
python3 "$ENERGY_WRAPPER_DST_PATH" \
    java \
    -Dlog4j.configuration=$LOG4J_CONFIG \
    -jar "$JAR_DST_PATH" \
    -b "$WORKLOAD" \
    -c "$WORKLOAD_DST_PATH" \
    --create=true \
    --load=true \
    --execute=true \
    -s 5 \
    -o "$RUN_ID"
JAVA_RC=$?
set -e

echo "=== oltpbench end:   $(date) ==="
echo "=== oltpbench rc:    $JAVA_RC ==="

# ──────────────────────────────────────────────────────────────────────────────
# 6) Stop PostgreSQL (do not abort before copying artifacts)
# ──────────────────────────────────────────────────────────────────────────────
set +e
pg_ctl -D "$PGDATA" stop
PGSTOP_RC=$?
set -e
if [[ $PGSTOP_RC -ne 0 ]]; then
    echo "WARNING: pg_ctl stop failed with rc=$PGSTOP_RC" >&2
fi

# ──────────────────────────────────────────────────────────────────────────────
# 7) Copy results + logs back to VM (persistent storage)
# ──────────────────────────────────────────────────────────────────────────────
if [[ ! -d "$OLTPB_RESULTS_DIR" ]]; then
    echo "ERROR: Missing OLTPBench results dir: $OLTPB_RESULTS_DIR" >&2
    exit 3
fi
mkdir -p "$RESULTS_HOME/results"

if [[ $JAVA_RC -eq 0 ]]; then
    # Successful runs only keep the compact OLTPBench artifacts needed for aggregation.
    for artifact in "$OLTPB_RESULTS_DIR"/*; do
        base_name="$(basename "$artifact")"
        if [[ "$base_name" == *.csv ]]; then
            continue
        fi
        cp -r "$artifact" "$RESULTS_HOME/results/"
    done
else
    cp -r "$OLTPB_RESULTS_DIR/." "$RESULTS_HOME/results/"
    if [[ ! -f "$SCRATCH/pg.log" ]]; then
        echo "ERROR: Missing PostgreSQL log: $SCRATCH/pg.log" >&2
        exit 3
    fi
    cp "$SCRATCH/pg.log" "$LOGS_HOME/pg.log"
fi
if [[ -d "$ENERGY_TMP" ]]; then
    mkdir -p "$ENERGY_RESULTS_HOME"
    cp -r "$ENERGY_TMP/." "$ENERGY_RESULTS_HOME/"
fi
RESULTS_PERSISTED=1

echo "=== results saved to: $RESULTS_HOME ==="
ls -lh "$RESULTS_HOME/results/" || true
if [[ -d "$ENERGY_RESULTS_HOME" ]]; then
    echo "=== energy results saved to: $ENERGY_RESULTS_HOME ==="
    ls -lah "$ENERGY_RESULTS_HOME" || true
fi

echo "=== job done: $(date) ==="

FINAL_RC=$JAVA_RC
if [[ $FINAL_RC -eq 0 && $PGSTOP_RC -ne 0 ]]; then
    FINAL_RC=$PGSTOP_RC
fi
exit $FINAL_RC
