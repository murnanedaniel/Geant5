#!/bin/bash
#SBATCH -J g5-p3-gaps
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:06:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-gaps-%j.out
set -eo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-gaps-$SLURM_JOB_ID
mkdir "$O"
python3 -B bench/gpu/native/capacity.py "$A" "$O/capacity.csv" "$@"
cat "$O/capacity.csv"
