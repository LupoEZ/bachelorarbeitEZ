#!/bin/bash

NTASKS=4
PARTITION='edison5b'
JOB_NAME='bm-edison5b'

sbatch --exclusive --array=1-$NTASKS --exclude=edison[37-44,49-56] --partition=$PARTITION --job-name="${JOB_NAME}" slurm_bench_edison.sh
