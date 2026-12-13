#!/bin/bash
#SBATCH -J g5-p3-full
#SBATCH -N 1
#SBATCH -C gpu
#SBATCH -A m4958_g
#SBATCH -q regular
#SBATCH --gpus=4
#SBATCH -t 01:20:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/pool-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
export G5_ATOMIC_JOB=63102599 G5_FIRST_RUN=1016 G5_NEV=256
srun -N1 -n1 -c128 --gpus=4 --cpu-bind=none bash bench/gpu/shower/pool.sh "$@"
