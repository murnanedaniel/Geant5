#!/bin/bash
#SBATCH -J g5-astra-ref
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 01:30:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/ref-%j.out
set -eo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/wt"
export CPU_SEED=3001 FIRST_EVENT=16 RECORD_EVENTS=112 TABLE_JOB=${1:?calibration job}
srun -N1 -n1 -c256 --cpu-bind=none bash bench/gpu/exact/record.sh "$A"
