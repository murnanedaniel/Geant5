#!/bin/bash
#SBATCH -J g5-p2-report
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:20:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/collect-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/deliver"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
python=/global/common/software/nersc/pe/conda-envs/26.11.0/python-3.13/nersc-python/bin/python
export O=$A/report-$SLURM_JOB_ID
"$python" bench/gpu/shower/collect.py "$A" "$O" "$@"
sha256sum "$O"/manifest.sha256
