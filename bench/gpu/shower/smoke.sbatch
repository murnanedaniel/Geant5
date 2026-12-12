#!/bin/bash
#SBATCH -J g5-astra-odd
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH --gpus=4
#SBATCH -N 1
#SBATCH -t 00:10:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/odd-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
O=$A/odd-$SLURM_JOB_ID
mkdir "$O"
cd "$O"
cp "$A/build-$1/replay" ./smoke
sha256sum smoke
export CUDA_CACHE_PATH=$O/cache
nvidia-smi -L
srun -N1 -n4 -c16 --gpus-per-task=1 --gpu-bind=single:1 bash -c '
  exec ./smoke "$1" "$2" "$3" "$SLURM_LOCALID" > "device-$SLURM_LOCALID.log" 2>&1
' _ "$A/cpu-63085096" "$A/geo-63089993/geometry.bin" "$A/align-63089643.out"
cat device-*.log
