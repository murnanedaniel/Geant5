#!/bin/bash
#SBATCH -J g5-p3-influence
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:05:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/influence-%j.out
set -euo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/influence-$SLURM_JOB_ID
mkdir "$O"
export OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
python=/global/common/software/nersc/pe/conda-envs/26.11.0/python-3.13/nersc-python/bin/python
srun -N1 -n1 -c16 "$python" bench/gpu/native/influence.py "$A/p3-gate-$1/gate.json" "$O/diagnostic.json"
cat "$O/diagnostic.json"
