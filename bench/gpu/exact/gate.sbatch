#!/bin/bash
#SBATCH -J g5-astra-gate
#SBATCH -A m4958_g
#SBATCH -q regular
#SBATCH -C gpu
#SBATCH -N 1
#SBATCH --gpus=4
#SBATCH -t 00:40:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/gate-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
O=$A/gate-$SLURM_JOB_ID
mkdir "$O"
cd "$O"
test -s "$A/cpu-$1/identity.json"
cp "$A/build-$2/replay" .
sha256sum replay
export CUDA_CACHE_PATH=$O/cache
nvidia-smi -L
srun -N1 -n4 -c16 --gpus-per-task=1 --gpu-bind=single:1 bash -c '
  exec ./replay "$1" "$SLURM_LOCALID" gate > "device-$SLURM_LOCALID.log" 2>&1
' _ "$A/cpu-$1"
cat device-*.log
