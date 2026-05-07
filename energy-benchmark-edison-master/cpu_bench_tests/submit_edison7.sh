#!/bin/bash

NTASKS=16
PARTITION='edison7'
JOB_NAME='bm-edison7'

sbatch --exclusive --array=1-$NTASKS --partition=$PARTITION --job-name="${JOB_NAME}" slurm_bench_edison.sh
