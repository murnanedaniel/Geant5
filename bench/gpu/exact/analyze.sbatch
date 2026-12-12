#!/bin/bash
#SBATCH -J g5-astra-compare
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 01:00:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/compare-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
D=$A/wt/bench/gpu/exact
O=$A/compare-$SLURM_JOB_ID
mkdir "$O"
cd "$O"
git -C "$A/wt" rev-parse HEAD > version
export TMPDIR=$O OPENBLAS_NUM_THREADS=8 OMP_NUM_THREADS=8 PYTHONDONTWRITEBYTECODE=1
srun -N1 -n1 -c16 g++ -std=c++17 -Wall -Wextra -pthread -O3 "$D/compare.cpp" -o compare
srun -N1 -n1 -c64 ./compare "$A/cpu-$1/record" "$A/cpu-$2/record" "$A/gate-$3" | tee join.txt
srun -N1 -n1 -c16 python3 "$D/gate.py" | tee summary.txt
