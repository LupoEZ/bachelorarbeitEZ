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

# TODO: set the actual path to the PostgreSQL binaries on the cluster.
# Option A – if PostgreSQL is installed system-wide, this block can be removed.
# Option B – if a module is available, replace with: module load postgresql/15
# Option C – if you placed a portable PostgreSQL in home:
#   export PG_BIN=$HOME_DIR/tools/postgresql/bin
#   export PATH=$PG_BIN:$PATH
export PATH=/usr/lib/postgresql/15/bin:$PATH   # adjust version as needed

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
PGPORT=5433          # non-default port to avoid conflicts with any resident PG

mkdir -p $SCRATCH/pgdata
mkdir -p $SCRATCH/results
mkdir -p $HOME_DIR/logs

echo "=== job start:  $(date) ==="
echo "=== node:       $(hostname) ==="
echo "=== scratch:    $SCRATCH ==="
java -version 2>&1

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

# Allow password-free local connections for the tpcc user (smoke test only)
cat >> $PGDATA/pg_hba.conf << EOF
host    tpcc        tpcc        127.0.0.1/32    trust
host    tpcc        tpcc        ::1/128         trust
EOF

# ──────────────────────────────────────────────────────────────────────────────
# 3) Start PostgreSQL
# ──────────────────────────────────────────────────────────────────────────────
pg_ctl -D $PGDATA -l $SCRATCH/pg.log start
echo "=== waiting for PostgreSQL to become ready... ==="
sleep 5

# Verify connectivity before handing off to OLTPBench
pg_isready -h localhost -p $PGPORT

# ──────────────────────────────────────────────────────────────────────────────
# 4) Create database and user for OLTPBench
# ──────────────────────────────────────────────────────────────────────────────
createdb -h localhost -p $PGPORT tpcc
psql -h localhost -p $PGPORT -d tpcc -c \
    "CREATE USER tpcc WITH PASSWORD 'tpcc'; GRANT ALL PRIVILEGES ON DATABASE tpcc TO tpcc;"

# ──────────────────────────────────────────────────────────────────────────────
# 5) Patch workload XML to use the correct port ($PGPORT instead of 5432)
# ──────────────────────────────────────────────────────────────────────────────
PATCHED_XML=$SCRATCH/tpcc_config.xml
sed "s|localhost:5432|localhost:$PGPORT|g" $WORKLOAD_XML > $PATCHED_XML

# ──────────────────────────────────────────────────────────────────────────────
# 6) Run OLTPBench: create + load + execute
# ──────────────────────────────────────────────────────────────────────────────
echo "=== oltpbench start: $(date) ==="

java \
    -Dlog4j.configuration=file:$LOG4J \
    -jar $JAR \
    -b $WORKLOAD \
    -c $PATCHED_XML \
    --create=true \
    --load=true \
    --execute=true \
    -s 5 \
    -o $SCRATCH/results/$RUN_PREFIX

echo "=== oltpbench end:   $(date) ==="

# ──────────────────────────────────────────────────────────────────────────────
# 7) Stop PostgreSQL
# ──────────────────────────────────────────────────────────────────────────────
pg_ctl -D $PGDATA stop

# ──────────────────────────────────────────────────────────────────────────────
# 8) Copy results + pg log back to home (persistent storage)
# ──────────────────────────────────────────────────────────────────────────────
RESULTS_HOME=$HOME_DIR/results/testrun/$RUN_PREFIX
mkdir -p $RESULTS_HOME

cp -r $SCRATCH/results/ $RESULTS_HOME/
cp $SCRATCH/pg.log      $RESULTS_HOME/pg.log

echo "=== results saved to: $RESULTS_HOME ==="
ls -lh $RESULTS_HOME/results/

# ──────────────────────────────────────────────────────────────────────────────
# 9) Cleanup scratch (only this job's directory)
# ──────────────────────────────────────────────────────────────────────────────
rm -rf $SCRATCH

echo "=== job done: $(date) ==="
