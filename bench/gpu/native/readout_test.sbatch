#!/bin/bash
#SBATCH -J g5-p3-readout
#SBATCH -N 1
#SBATCH -C gpu
#SBATCH -A m4958_g
#SBATCH -q debug
#SBATCH --gpus=4
#SBATCH -t 00:30:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/pool-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
python3 bench/gpu/native/require_angle.py "$A" "${2:?angle check job}"
export G5_ATOMIC_JOB=63102599 G5_FIRST_RUN=1008 G5_NEV=32
for mode in smoke screen; do
  srun -N1 -n1 -c128 --gpus=4 --cpu-bind=none bash bench/gpu/shower/pool.sh "$mode" "$1"
  O=$A/pool-$SLURM_JOB_ID
  cp "$O/gpu.csv" "$O/$mode-gpu.csv"
  for f in "$O"/"$mode"/w*/log.txt; do
    grep -q '^G5_MATCHED event=0 hits=[1-9]' "$f"
  done
done
