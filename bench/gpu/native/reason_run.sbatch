#!/bin/bash
#SBATCH -J g5-p3-reasonrun
#SBATCH -N 1
#SBATCH -C gpu
#SBATCH -A m4958_g
#SBATCH -q debug
#SBATCH --gpus=4
#SBATCH -t 00:13:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/pool-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
export G5_ATOMIC_JOB=63102599 G5_RETAIN_REASON=1
cmp "$A/link-63109475/lib/libG5Transport.so" "$A/link-$1/lib/libG5Transport.so"
srun -N1 -n1 -c128 --gpus=4 --cpu-bind=none bash bench/gpu/shower/pool.sh screen "$1"
for f in "$A/pool-$SLURM_JOB_ID"/screen/w*/log.txt; do
  grep -q 'G5_RESUME_TRUTH recovered=' "$f"
done
