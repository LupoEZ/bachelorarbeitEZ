#!/bin/bash
#SBATCH --job-name=pg-testrun-config1
#SBATCH --partition=edison5a
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=00:10:00
#SBATCH --exclusive
#SBATCH --output=/home/ez12kyso/logs/testrun_%j.out
#SBATCH --error=/home/ez12kyso/logs/testrun_%j.err

set -euo pipefail

# ──────────────────────────────────────────────────────────────────────────────
# Paths – all tools live in the testrun/ directory on the shared home filesystem
# ──────────────────────────────────────────────────────────────────────────────
HOME_DIR="$HOME"
TESTRUN_DIR="${TESTRUN_DIR:-$HOME_DIR/testrun}"

JAVA_SRC_DIR="$TESTRUN_DIR/jdk-11.0.30+7"
PG_SRC_DIR="$HOME_DIR/tools/postgresql-15"

echo "=== submit dir: ${SLURM_SUBMIT_DIR:-<unset>} ==="
echo "=== home:       $HOME_DIR ==="
echo "=== testrun:    $TESTRUN_DIR ==="

JAR="oltpbench-1.0-jar-with-dependencies.jar"
LOG4J="log4j.properties"
WORKLOAD_XML="tpcc_minimal_postgres.xml"
PLUGIN_XML="config/plugin.xml"
ENERGY_WRAPPER="exec_bash.py"

JAR_SRC_PATH="$TESTRUN_DIR/$JAR"
LOG4J_SRC_PATH="$TESTRUN_DIR/$LOG4J"
WORKLOAD_SRC_PATH="$TESTRUN_DIR/$WORKLOAD_XML"
PLUGIN_SRC_PATH="$TESTRUN_DIR/$PLUGIN_XML"
ENERGY_WRAPPER_SRC_PATH="$TESTRUN_DIR/$ENERGY_WRAPPER"

if [[ ! -f "$JAR_SRC_PATH" ]]; then
    echo "ERROR: Missing OLTPBench jar: $JAR_SRC_PATH" >&2
    exit 2
fi
if [[ ! -f "$LOG4J_SRC_PATH" ]]; then
    echo "ERROR: Missing log4j.properties: $LOG4J_SRC_PATH" >&2
    exit 2
fi
if [[ ! -f "$WORKLOAD_SRC_PATH" ]]; then
    echo "ERROR: Missing workload XML: $WORKLOAD_SRC_PATH" >&2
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
# Test identity (config_id=1 from configs.csv)
# fsync=off, synchronous_commit=off, full_page_writes=off,
# track_activities=off, track_counts=off,
# shared_buffers=64MB, temp_buffers=2MB, work_mem=256MB
# ──────────────────────────────────────────────────────────────────────────────
CONFIG_ID=1
WORKLOAD="tpcc"
REP=1
RUN_PREFIX="${WORKLOAD}_config-${CONFIG_ID}_rep-${REP}"

# Persistent result dir (must be defined early so cleanup can always copy artifacts)
RESULTS_HOME=$HOME_DIR/results/testrun/$RUN_PREFIX
ENERGY_RESULTS_HOME="$RESULTS_HOME/energy"

# ──────────────────────────────────────────────────────────────────────────────
# Scratch setup (node-local, fast I/O)
# ──────────────────────────────────────────────────────────────────────────────
SCRATCH=/tmp/$USER/pg_testrun_${SLURM_JOB_ID:-$$}
PGDATA=$SCRATCH/pgdata
PGPORT=5432
# Used for bootstrap commands (createdb/psql) so they find the custom unix socket dir
PGHOST=$PGDATA

# OLTPBench run directory on scratch (keeps results off NFS and avoids path quirks)
OLTPB_DIR=$SCRATCH/oltpbench_run
OLTPB_CONFIG_DIR=$OLTPB_DIR/config
OLTPB_RESULTS_DIR=$OLTPB_DIR/results
TOOL_STAGING_DIR=$SCRATCH/tools
JAVA_DST_DIR=$TOOL_STAGING_DIR/jdk-11.0.30+7
PG_DST_DIR=$TOOL_STAGING_DIR/postgresql-15
JAR_DST_PATH=$OLTPB_DIR/$JAR
LOG4J_DST_PATH=$OLTPB_DIR/$LOG4J
WORKLOAD_DST_PATH=$OLTPB_DIR/$WORKLOAD_XML
PLUGIN_DST_PATH=$OLTPB_CONFIG_DIR/plugin.xml
ENERGY_WRAPPER_DST_PATH=$OLTPB_DIR/$ENERGY_WRAPPER
ENERGY_TMP=/tmp/$USER/energy
ENERGY_REPO_DIR="$TESTRUN_DIR/energy-metering-master"
ENERGY_CONFIG="$HOME_DIR/configs/config.yaml"
ENERGY_VENV_DIR="$SCRATCH/environments/energy_env"

mkdir -p "$SCRATCH/pgdata"
mkdir -p "$OLTPB_CONFIG_DIR"
mkdir -p "$OLTPB_RESULTS_DIR"
mkdir -p "$TOOL_STAGING_DIR"
rm -rf "$ENERGY_TMP"
mkdir -p "$ENERGY_TMP"

cp -a "$JAVA_SRC_DIR" "$JAVA_DST_DIR"
cp -a "$PG_SRC_DIR" "$PG_DST_DIR"
cp -f "$JAR_SRC_PATH" "$JAR_DST_PATH"
cp -f "$LOG4J_SRC_PATH" "$LOG4J_DST_PATH"
cp -f "$WORKLOAD_SRC_PATH" "$WORKLOAD_DST_PATH"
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

mkdir -p "$SCRATCH/environments"
python3 -m venv "$ENERGY_VENV_DIR"
source "$ENERGY_VENV_DIR/bin/activate"

# Keep pip below 24.1 because omegaconf 2.0.6 metadata is rejected by newer pip.
python3 -m pip install --no-cache-dir --upgrade "pip<24.1" setuptools wheel
python3 -m pip --version

# Install package code only, then install a Python 3.11-compatible dependency set.
python3 -m pip install --no-cache-dir --no-deps "$ENERGY_REPO_DIR"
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
echo "=== node:       $(hostname) ==="
echo "=== scratch:    $SCRATCH ==="
java -version 2>&1

# Ensure PostgreSQL is stopped and partial results are saved even on early exit
cleanup() {
    pg_ctl -D "$PGDATA" stop -m fast 2>/dev/null || true

    # Best-effort artifact copy (also on early exit)
    mkdir -p "$RESULTS_HOME" 2>/dev/null || true
    if [[ -d "$OLTPB_RESULTS_DIR" ]]; then
        cp -r "$OLTPB_RESULTS_DIR" "$RESULTS_HOME/" 2>/dev/null || true
    fi
    if [[ -f "$SCRATCH/pg.log" ]]; then
        cp "$SCRATCH/pg.log" "$RESULTS_HOME/pg.log" 2>/dev/null || true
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
initdb -D $PGDATA --no-locale --encoding=UTF8 --auth-local=peer --auth-host=md5

# ──────────────────────────────────────────────────────────────────────────────
# 2) Apply config_id=1 settings + listener/socket config
# ──────────────────────────────────────────────────────────────────────────────
cat >> $PGDATA/postgresql.conf << EOF

# --- config_id=$CONFIG_ID ---
fsync                = off
synchronous_commit   = off
full_page_writes     = off
track_activities     = off
track_counts         = off
shared_buffers       = 64MB
temp_buffers         = 2MB
work_mem             = 256MB

# --- Infrastructure (testrun) ---
port                 = $PGPORT
listen_addresses     = 'localhost'
unix_socket_directories = '$PGDATA'

# Force password hashes compatible with older JDBC drivers
password_encryption  = md5
EOF

# Enforce credential-based host auth for OLTPBench connections
cat > $PGDATA/pg_hba.conf << EOF
local   all         all                         peer
host    tpcc        ez12kyso    127.0.0.1/32    md5
host    tpcc        ez12kyso    ::1/128         md5
EOF

# ──────────────────────────────────────────────────────────────────────────────
# 3) Start PostgreSQL
# ──────────────────────────────────────────────────────────────────────────────
pg_ctl -D $PGDATA -l $SCRATCH/pg.log start -w
echo "=== PostgreSQL is ready ==="

# ──────────────────────────────────────────────────────────────────────────────
# 4) Create database and user for OLTPBench
# ──────────────────────────────────────────────────────────────────────────────
# ez12kyso is already the superuser created by initdb (matches OS user).
# Bootstrap via unix socket (peer auth), then set password for TCP/JDBC access.
PGHOST=$PGDATA createdb -p $PGPORT tpcc
PGHOST=$PGDATA psql -p $PGPORT -d postgres -c \
    "ALTER USER ez12kyso PASSWORD 'tofuwarrior';"

# ──────────────────────────────────────────────────────────────────────────────
# 5) Run OLTPBench: create + load + execute
# ──────────────────────────────────────────────────────────────────────────────
echo "=== run start (python energy wrapper): $(date) ==="

cd "$OLTPB_DIR"

echo "=== oltpbench cwd:   $(pwd) ==="
ls -la "$LOG4J" || true
ls -la "config/plugin.xml" || true

LOG4J_CONFIG="$LOG4J_DST_PATH"
echo "=== log4j config:    $LOG4J_CONFIG ==="

set +e
python3 "$ENERGY_WRAPPER_DST_PATH" \
    java \
    -Dlog4j.configuration=$LOG4J_CONFIG \
    -jar "$JAR_DST_PATH" \
    -b $WORKLOAD \
    -c "$WORKLOAD_DST_PATH" \
    --create=true \
    --load=true \
    --execute=true \
    -s 5 \
    -o "$RUN_PREFIX"
JAVA_RC=$?
set -e

echo "=== run end   (python energy wrapper): $(date) ==="
echo "=== run rc:    $JAVA_RC ==="

# ──────────────────────────────────────────────────────────────────────────────
# 6) Stop PostgreSQL (do not abort before copying artifacts)
# ──────────────────────────────────────────────────────────────────────────────
set +e
pg_ctl -D $PGDATA stop
PGSTOP_RC=$?
set -e
if [[ $PGSTOP_RC -ne 0 ]]; then
    echo "WARNING: pg_ctl stop failed with rc=$PGSTOP_RC" >&2
fi

# ──────────────────────────────────────────────────────────────────────────────
# 7) Copy results + pg log back to home (persistent storage)
# ──────────────────────────────────────────────────────────────────────────────
mkdir -p $RESULTS_HOME || true

if [[ ! -d "$OLTPB_RESULTS_DIR" ]]; then
    echo "ERROR: Missing OLTPBench results dir: $OLTPB_RESULTS_DIR" >&2
    exit 3
fi
if [[ ! -f "$SCRATCH/pg.log" ]]; then
    echo "ERROR: Missing PostgreSQL log: $SCRATCH/pg.log" >&2
    exit 3
fi

cp -r "$OLTPB_RESULTS_DIR" "$RESULTS_HOME/"
cp $SCRATCH/pg.log     $RESULTS_HOME/pg.log
if [[ -d "$ENERGY_TMP" ]]; then
    mkdir -p "$ENERGY_RESULTS_HOME"
    cp -r "$ENERGY_TMP/." "$ENERGY_RESULTS_HOME/"
fi

echo "=== results saved to: $RESULTS_HOME ==="
ls -lh "$RESULTS_HOME/results/"
if [[ -d "$ENERGY_RESULTS_HOME" ]]; then
    echo "=== energy results saved to: $ENERGY_RESULTS_HOME ==="
    ls -lah "$ENERGY_RESULTS_HOME" || true
fi

# ──────────────────────────────────────────────────────────────────────────────
# 8) Cleanup scratch (only this job's directory)
# ──────────────────────────────────────────────────────────────────────────────
rm -rf $SCRATCH

echo "=== job done: $(date) ==="

FINAL_RC=$JAVA_RC
if [[ $FINAL_RC -eq 0 && $PGSTOP_RC -ne 0 ]]; then
    FINAL_RC=$PGSTOP_RC
fi
exit $FINAL_RC
