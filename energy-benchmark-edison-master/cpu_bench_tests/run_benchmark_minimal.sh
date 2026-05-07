#!/bin/bash

mkdir -p /tmp/$USER/performance
pushd /tmp/$USER/performance
mkdir -p current_run_data
pushd current_run_data

pwd

mkdir -p slurm_data_low_10
pushd slurm_data_low_10
for run in {01..2}; do python3 /tmp/$USER/experiment/exec_bash.py /tmp/$USER/experiment/scripts/sysbench_64 --test=cpu --num-threads=10 --cpu-max-prime=20000 run > $(hostname)-$run.yaml; sleep $(shuf -i 10-20 -n 1); done
popd
