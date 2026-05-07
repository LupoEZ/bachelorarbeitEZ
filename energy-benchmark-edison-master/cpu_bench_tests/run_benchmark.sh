#!/bin/bash

mkdir -p /tmp/$USER/performance
pushd /tmp/$USER/performance
mkdir -p current_run_data
pushd current_run_data

pwd

mkdir -p slurm_data_low_10
pushd slurm_data_low_10
for run in {01..40}; do python3 /tmp/$USER/experiment/exec_bash.py /tmp/$USER/experiment/scripts/sysbench_64 --test=cpu --num-threads=1 --cpu-max-prime=20000 run > $(hostname)-$run.yaml; sleep $(shuf -i 10-20 -n 1); done
popd

mkdir -p slurm_data_med_10
pushd slurm_data_med_10
for run in {01..40}; do python3 /tmp/$USER/experiment/exec_bash.py /tmp/$USER/experiment/scripts/sysbench_64 --test=cpu --num-threads=1 --cpu-max-prime=80000 run > $(hostname)-$run.yaml; sleep $(shuf -i 10-20 -n 1); done
popd

mkdir -p slurm_data_high_10
pushd slurm_data_high_10
for run in {01..40}; do python3 /tmp/$USER/experiment/exec_bash.py /tmp/$USER/experiment/scripts/sysbench_64 --test=cpu --num-threads=1 --cpu-max-prime=200000 run > $(hostname)-$run.yaml; sleep $(shuf -i 10-20 -n 1); done
popd

mkdir -p slurm_data_low_20
pushd slurm_data_low_20
for run in {01..40}; do python3 /tmp/$USER/experiment/exec_bash.py /tmp/$USER/experiment/scripts/sysbench_64 --test=cpu --num-threads=2 --cpu-max-prime=20000 run > $(hostname)-$run.yaml; sleep $(shuf -i 10-20 -n 1); done
popd

mkdir -p slurm_data_med_20
pushd slurm_data_med_20
for run in {01..40}; do python3 /tmp/$USER/experiment/exec_bash.py /tmp/$USER/experiment/scripts/sysbench_64 --test=cpu --num-threads=2 --cpu-max-prime=80000 run > $(hostname)-$run.yaml; sleep $(shuf -i 10-20 -n 1); done
popd

mkdir -p slurm_data_high_20
pushd slurm_data_high_20
for run in {01..40}; do python3 /tmp/$USER/experiment/exec_bash.py /tmp/$USER/experiment/scripts/sysbench_64 --test=cpu --num-threads=2 --cpu-max-prime=200000 run > $(hostname)-$run.yaml; sleep $(shuf -i 10-20 -n 1); done
popd

mkdir -p slurm_data_low_40
pushd slurm_data_low_40
for run in {01..40}; do python3 /tmp/$USER/experiment/exec_bash.py /tmp/$USER/experiment/scripts/sysbench_64 --test=cpu --num-threads=4 --cpu-max-prime=20000 run > $(hostname)-$run.yaml; sleep $(shuf -i 10-20 -n 1); done
popd

mkdir -p slurm_data_med_40
pushd slurm_data_med_40
for run in {01..40}; do python3 /tmp/$USER/experiment/exec_bash.py /tmp/$USER/experiment/scripts/sysbench_64 --test=cpu --num-threads=4 --cpu-max-prime=80000 run > $(hostname)-$run.yaml; sleep $(shuf -i 10-20 -n 1); done
popd

mkdir -p slurm_data_high_40
pushd slurm_data_high_40
for run in {01..40}; do python3 /tmp/$USER/experiment/exec_bash.py /tmp/$USER/experiment/scripts/sysbench_64 --test=cpu --num-threads=4 --cpu-max-prime=200000 run > $(hostname)-$run.yaml; sleep $(shuf -i 10-20 -n 1); done
popd
