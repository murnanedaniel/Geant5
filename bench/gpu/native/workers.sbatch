#!/bin/bash
#SBATCH -J g5-p3-workers
#SBATCH -N 1
#SBATCH -C gpu
#SBATCH -A m4958_g
#SBATCH -q debug
#SBATCH --gpus=4
#SBATCH -t 00:29:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-workers-%j.out
set -euo pipefail
ulimit -c 0
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
for threads in 24 16 32; do
  order=first
  if [[ $threads == 16 ]]; then order=second; fi
  export G5_SETUP_LABEL=w$threads
  echo "workers $threads order $order"
  srun -N1 -n1 -c128 --gpus=4 --cpu-bind=none bash bench/gpu/native/whole.sh "$order" "$threads" 128 63113742-pathasync normal shared early
  test -s "$A/p3-whole-$SLURM_JOB_ID-w$threads/external/times.json"
done
