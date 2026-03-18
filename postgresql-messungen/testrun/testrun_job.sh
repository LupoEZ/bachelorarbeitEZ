#!/bin/bash
#SBATCH --job-name=pg-testrun-config1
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

# ──────────────────────────────────────────────────────────────────────────────
# Paths – all tools live in the testrun/ directory on the shared home filesystem
# ──────────────────────────────────────────────────────────────────────────────
HOME_DIR=/home/ez12kyso
TESTRUN_DIR=$HOME_DIR/testrun

export JAVA_HOME=$TESTRUN_DIR/jdk-11.0.30.7-hotspot
export PATH=$JAVA_HOME/bin:$PATH

JAR=$TESTRUN_DIR/oltpbench-1.0-jar-with-dependencies.jar
LOG4J=$TESTRUN_DIR/log4j.properties
WORKLOAD_XML=$TESTRUN_DIR/tpcc_minimal_postgres.xml

# PostgreSQL binaries: compiled once into $HOME_DIR/tools/postgresql-15
# TODO: adjust path to match the actual install prefix used when compiling
export PATH=$HOME_DIR/tools/postgresql-15/bin:$PATH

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

# ──────────────────────────────────────────────────────────────────────────────
# Scratch setup (node-local, fast I/O)
# ──────────────────────────────────────────────────────────────────────────────
SCRATCH=$SLURM_TMPDIR/pg_testrun
PGDATA=$SCRATCH/pgdata
PGPORT=5432
# Used for bootstrap commands (createdb/psql) so they find the custom unix socket dir
PGHOST=$PGDATA

mkdir -p $SCRATCH/pgdata
mkdir -p $SCRATCH/results

echo "=== job start:  $(date) ==="
echo "=== node:       $(hostname) ==="
echo "=== scratch:    $SCRATCH ==="
java -version 2>&1

# Ensure PostgreSQL is stopped and partial results are saved even on early exit
cleanup() {
    pg_ctl -D "$PGDATA" stop -m fast 2>/dev/null || true
    if [[ -n "${RESULTS_HOME:-}" ]]; then
        mkdir -p "$RESULTS_HOME"
        cp -r "$SCRATCH/results" "$RESULTS_HOME/" 2>/dev/null || true
        cp "$SCRATCH/pg.log"    "$RESULTS_HOME/pg.log" 2>/dev/null || true
    fi
    rm -rf "$SCRATCH"
}
trap cleanup EXIT

# ──────────────────────────────────────────────────────────────────────────────
# 1) Init a fresh PostgreSQL instance in scratch
# ──────────────────────────────────────────────────────────────────────────────
initdb -D $PGDATA --no-locale --encoding=UTF8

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
EOF

# Enforce credential-based host auth for OLTPBench connections
cat > $PGDATA/pg_hba.conf << EOF
local   all         all                         peer
host    tpcc        ez12kyso    127.0.0.1/32    scram-sha-256
host    tpcc        ez12kyso    ::1/128         scram-sha-256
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

java \
    -Dlog4j.configuration=file:$LOG4J \
    -jar $JAR \
    -b $WORKLOAD \
    -c $WORKLOAD_XML \
    --create=true \
    --load=true \
    --execute=true \
    -s 5 \
    -o $SCRATCH/results/$RUN_PREFIX

echo "=== oltpbench end:   $(date) ==="

# ──────────────────────────────────────────────────────────────────────────────
# 6) Stop PostgreSQL
# ──────────────────────────────────────────────────────────────────────────────
pg_ctl -D $PGDATA stop

# ──────────────────────────────────────────────────────────────────────────────
# 7) Copy results + pg log back to home (persistent storage)
# ──────────────────────────────────────────────────────────────────────────────
RESULTS_HOME=$HOME_DIR/results/testrun/$RUN_PREFIX
mkdir -p $RESULTS_HOME

cp -r $SCRATCH/results $RESULTS_HOME/
cp $SCRATCH/pg.log     $RESULTS_HOME/pg.log

echo "=== results saved to: $RESULTS_HOME ==="
ls -lh $RESULTS_HOME/results/

# ──────────────────────────────────────────────────────────────────────────────
# 8) Cleanup scratch (only this job's directory)
# ──────────────────────────────────────────────────────────────────────────────
rm -rf $SCRATCH

echo "=== job done: $(date) ==="
