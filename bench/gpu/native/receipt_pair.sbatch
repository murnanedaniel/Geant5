#!/bin/bash
#SBATCH -J g5-p3-receipts
#SBATCH -A m4958_g
#SBATCH -q debug
#SBATCH -C gpu
#SBATCH --gpus=4
#SBATCH -N 1
#SBATCH -t 00:22:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-receipts-%j.out
set -euo pipefail
ulimit -c 0
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
build=63124653-receipts
cmp "$A/link-$build/lib/libG5Transport.so" "$A/link-63113742-pathasync/lib/libG5Transport.so"
for label in keep digest; do
  export G5_SETUP_LABEL=$label
  order=first
  if [[ $label == digest ]]; then order=second; fi
  srun -N1 -n1 -c128 --gpus=4 --cpu-bind=none bash bench/gpu/native/whole.sh "$order" 32 128 "$build" normal shared early receipts shared
  trial=$A/p3-whole-$SLURM_JOB_ID-$label
  for i in 0 1 2 3; do
    test "$(grep -c '^G5_RAW key=' "$trial/native/w$i.log")" = 128
  done
done
