#!/bin/bash
#SBATCH -J g5-p3-pool
#SBATCH -N 1
#SBATCH -C gpu
#SBATCH -A m4958_g
#SBATCH -q debug
#SBATCH --gpus=4
#SBATCH -t 00:30:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-paired-%j.out
set -euo pipefail
ulimit -c 0
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
mkdir "$A/p3-paired-$SLURM_JOB_ID"
srun -N1 -n1 -c128 --gpus=4 --cpu-bind=none bash bench/gpu/native/corrected.sh "$@"
