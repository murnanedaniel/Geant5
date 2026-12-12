#!/bin/bash
#SBATCH -J g5-astra-rec
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:25:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/rec-%j.out
set -eo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/wt"
srun -N1 -n1 -c256 --cpu-bind=none bash bench/gpu/exact/record.sh "$A" "$@"
