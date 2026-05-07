#!/bin/bash
#
#SBATCH --output=/home/mweber/logs/slurm_log_%x-%j.out
#SBATCH --error=/home/mweber/logs/slurm_log_%x-%j.err

hostname

# prepare filesystem
rm -rf /tmp/$USER/*
mkdir -p /tmp/$USER/energy
mkdir -p /tmp/$USER/environments
mkdir -p /tmp/$USER/performance
mkdir -p /tmp/$USER/experiment

#creating virtualenv
python3 -m virtualenv /tmp/$USER/environments/enery_env
source /tmp/$USER/environments/enery_env/bin/activate

# install energy measurement scripts
#  TODO: should be replaced wit public git repository
python3 -m pip install /home/mweber/code/git/energy-metering/ --no-cache-dir

# copy experiment data from network storage to local storage
cp -rv /home/mweber/code/scripts /tmp/$USER/experiment/
cp -rv /home/mweber/code/git/cluster-bench/cpu_bench_tests/exec_bash.py /tmp/$USER/experiment/exec_bash.py

step_run_time=100
#python3 /home/mweber/code/git/cluster-bench/cpu_bench_tests/exec_bash.py hostname
for run in {01..10}; do python3 /tmp/$USER/experiment/exec_bash.py /tmp/$USER/experiment/scripts/time /tmp/$USER/experiment/scripts/stress -c 20 -t $step_run_time --backoff 5000; sleep $(shuf -i 20-40 -n 1); done
for run in {01..10}; do python3 /tmp/$USER/experiment/exec_bash.py /tmp/$USER/experiment/scripts/time /tmp/$USER/experiment/scripts/stress -m 20 -t $step_run_time --backoff 5000; sleep $(shuf -i 20-40 -n 1); done
for run in {01..10}; do python3 /tmp/$USER/experiment/exec_bash.py /tmp/$USER/experiment/scripts/time /tmp/$USER/experiment/scripts/stress -c 10 -m 10 -t $step_run_time --backoff 5000; sleep $(shuf -i 20-40 -n 1); done
for run in {01..10}; do python3 /tmp/$USER/experiment/exec_bash.py /tmp/$USER/experiment/scripts/time /tmp/$USER/experiment/scripts/stress -c 20 -m 20 -t $step_run_time --backoff 5000; sleep $(shuf -i 20-40 -n 1); done

./run_benchmark.sh

echo 'copy results'
ls /tmp/$USER/energy
ls /tmp/$USER/performance
# copy results from tmp directory to home
mkdir -p /home/$USER/measurements/$HOSTNAME
cp -r /tmp/$USER/energy /home/$USER/measurements/$HOSTNAME
cp -r /tmp/$USER/performance /home/$USER/measurements/$HOSTNAME

# deactivate virtualenv
deactivate
rm -rf /tmp/$USER/*
