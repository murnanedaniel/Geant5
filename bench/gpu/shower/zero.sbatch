#!/bin/bash
#SBATCH -J g5-p2-zero
#SBATCH -N 1
#SBATCH -C gpu
#SBATCH -A m4958_g
#SBATCH -q debug
#SBATCH --gpus=4
#SBATCH -t 00:10:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/zero-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A"
O=$A/zero-${1:?CPU build}
export CUDA_CACHE_PATH="$A/zero-cache-$SLURM_JOB_ID"
srun -N1 -n4 -c16 --gpus-per-task=1 --gpu-bind=single:1 bash -c '
  exec "$2/check" "$1" "$SLURM_LOCALID" "$2"
' _ "$A" "$O"
