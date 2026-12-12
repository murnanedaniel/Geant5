#!/bin/bash
#SBATCH -J g5-astra-align
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:45:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/align-%j.out
set -euo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/wt"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
srun -N1 -n1 -c64 python3 bench/gpu/exact/align.py "$A" "$A/cpu-$SLURM_JOB_ID" "$@"
