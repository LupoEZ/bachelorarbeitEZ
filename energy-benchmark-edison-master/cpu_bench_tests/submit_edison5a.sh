#!/bin/bash

NTASKS=19
PARTITION='edison5a'
JOB_NAME='bm-edison5a'

sbatch --exclusive --array=1-$NTASKS --partition=$PARTITION --job-name="${JOB_NAME}" slurm_bench_edison.sh
