#!/bin/bash
#SBATCH --job-name=pg-testrun-full-copy-config1
#SBATCH --partition=edison5a
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=00:20:00
#SBATCH --exclusive
#SBATCH --output=/home/ez12kyso/logs/testrun_%j.out
#SBATCH --error=/home/ez12kyso/logs/testrun_%j.err

set -euo pipefail

# Timing helpers for script comparison (seconds precision).
now_s() { date +%s; }

TOTAL_START_TS=$(now_s)
COPY_DURATION_SEC=0
BENCH_DURATION_SEC=0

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

cd "$TESTRUN_DIR"

JAR="oltpbench-1.0-jar-with-dependencies.jar"
LOG4J="log4j.properties"
WORKLOAD_XML="tpcc_minimal_postgres.xml"
PLUGIN_XML="config/plugin.xml"
JAR_SRC_PATH="$TESTRUN_DIR/$JAR"
LOG4J_SRC_PATH="$TESTRUN_DIR/$LOG4J"
WORKLOAD_SRC_PATH="$TESTRUN_DIR/$WORKLOAD_XML"
PLUGIN_SRC_PATH="$TESTRUN_DIR/$PLUGIN_XML"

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
RESULT_VARIANT="with_full_copy"

# Persistent result dir (must be defined early so cleanup can always copy artifacts)
RESULTS_HOME=$HOME_DIR/results/testrun/$RESULT_VARIANT/$RUN_PREFIX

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

mkdir -p "$SCRATCH/pgdata"
mkdir -p "$OLTPB_CONFIG_DIR"
mkdir -p "$OLTPB_RESULTS_DIR"
mkdir -p "$TOOL_STAGING_DIR"

COPY_START_TS=$(now_s)
cp -a "$JAVA_SRC_DIR" "$JAVA_DST_DIR"
cp -a "$PG_SRC_DIR" "$PG_DST_DIR"
cp -f "$JAR_SRC_PATH" "$JAR_DST_PATH"
cp -f "$LOG4J_SRC_PATH" "$LOG4J_DST_PATH"
cp -f "$WORKLOAD_SRC_PATH" "$WORKLOAD_DST_PATH"
cp -f "$PLUGIN_SRC_PATH" "$PLUGIN_DST_PATH"
COPY_END_TS=$(now_s)
COPY_DURATION_SEC=$((COPY_END_TS - COPY_START_TS))

export JAVA_HOME=$JAVA_DST_DIR
export PATH=$JAVA_HOME/bin:$PG_DST_DIR/bin:$PATH

for cmd in java initdb pg_ctl createdb psql; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        echo "ERROR: Required command not found in PATH: $cmd" >&2
        exit 2
    fi
done

echo "=== job start:  $(date) ==="
echo "=== node:       $(hostname) ==="
echo "=== scratch:    $SCRATCH ==="
echo "=== copy duration (sec): $COPY_DURATION_SEC ==="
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
    rm -rf "$SCRATCH"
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
echo "=== oltpbench start: $(date) ==="

cd "$OLTPB_DIR"

echo "=== oltpbench cwd:   $(pwd) ==="
ls -la "$LOG4J" || true
ls -la "config/plugin.xml" || true

LOG4J_CONFIG="$LOG4J_DST_PATH"
echo "=== log4j config:    $LOG4J_CONFIG ==="

BENCH_START_TS=$(now_s)
set +e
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
BENCH_END_TS=$(now_s)
BENCH_DURATION_SEC=$((BENCH_END_TS - BENCH_START_TS))

echo "=== oltpbench end:   $(date) ==="
echo "=== oltpbench rc:    $JAVA_RC ==="
echo "=== benchmark duration (sec): $BENCH_DURATION_SEC ==="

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

TOTAL_END_TS=$(now_s)
TOTAL_DURATION_SEC=$((TOTAL_END_TS - TOTAL_START_TS))

cat > "$RESULTS_HOME/timing_summary.json" << EOF
{
    "script_variant": "with_full_copy",
    "copy_duration_sec": $COPY_DURATION_SEC,
    "benchmark_duration_sec": $BENCH_DURATION_SEC,
    "total_duration_sec": $TOTAL_DURATION_SEC,
    "java_rc": $JAVA_RC,
    "pgstop_rc": $PGSTOP_RC
}
EOF

echo "=== results saved to: $RESULTS_HOME ==="
ls -lh "$RESULTS_HOME/results/"
echo "=== total duration (sec): $TOTAL_DURATION_SEC ==="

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
