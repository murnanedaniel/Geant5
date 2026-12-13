#!/bin/bash
#SBATCH -J g5-p2-select
#SBATCH -A m4958
#SBATCH -C cpu
#SBATCH -q regular
#SBATCH -N 1
#SBATCH -t 00:30:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/select-%j.out
set -euo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/deliver"
mkdir "$A/select-$SLURM_JOB_ID"
export OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
srun -N1 -n1 -c64 python3 bench/gpu/shower/select_probes.py "$A" "$A/select-$SLURM_JOB_ID"
