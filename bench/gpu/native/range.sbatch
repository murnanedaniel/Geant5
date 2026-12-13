#!/bin/bash
#SBATCH -J g5-p3-range
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:20:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/geo-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
export G5_EXPORT_RANGE=1
srun -N1 -n1 -c64 --cpu-bind=none bash bench/gpu/shower/geometry.sh "$A"
cd "$A/geo-$SLURM_JOB_ID"
grep '^G5_RANGE' run/w000/log.txt
for file in geometry.bin{,.materials,.loss,.gamma}; do cmp "$file" "$A/geo-63090933/$file"; done
sha256sum geometry.bin* > range.sha256
cat range.sha256
