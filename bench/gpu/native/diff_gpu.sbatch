#!/bin/bash
#SBATCH -J g5-p3-hit
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH --gpus=4
#SBATCH -N 1
#SBATCH -t 00:06:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-hit-%j.out
set -euo pipefail
ulimit -c 0
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
O=$A/p3-hit-$SLURM_JOB_ID
mkdir "$O"
cd "$O"
export CUDA_CACHE_PATH=$O/cache
srun -N1 -n4 -c16 --gpus-per-task=1 --gpu-bind=single:1 bash -ec '
  j=$SLURM_LOCALID
  mkdir "$j"
  cd "$j"
  exec "$1/build-$2-$j/replay" "$1" "$1/p3-input-63103922/roots.bin" "$1/geo-63102599/geometry.bin.active" 0 > log 2>&1
' _ "$A" "$1"
grep dump_hash */log
