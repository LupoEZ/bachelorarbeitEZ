#!/bin/bash

NTASKS=20
PARTITION='edison5b'
JOB_NAME='bm-edison5b'

sbatch --exclusive --array=1-$NTASKS --partition=$PARTITION --job-name="${JOB_NAME}" slurm_bench_edison.sh
