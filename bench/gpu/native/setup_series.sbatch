#!/bin/bash
#SBATCH -J g5-p3-shared
#SBATCH -N 1
#SBATCH -C gpu
#SBATCH -A m4958_g
#SBATCH -q debug
#SBATCH --gpus=4
#SBATCH -t 00:29:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-shared-%j.out
set -euo pipefail
ulimit -c 0
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
for item in "${@:2}"; do
  case "$item" in
    ordinary) mode=ordinary; writers=0 ;;
    shadow) mode=shadow; writers=0 ;;
    shared) mode=shared; writers=0 ;;
    output) mode=shared; writers=2 ;;
    writer) mode=ordinary; writers=2 ;;
    *) exit 2 ;;
  esac
  export G5_SETUP_LABEL=$item
  echo "setup $mode writers $writers"
  srun -N1 -n1 -c128 --gpus=4 --cpu-bind=none bash bench/gpu/native/whole.sh first 32 128 "$1" normal shared default fixed "$mode" "$writers"
  test -s "$A/p3-whole-$SLURM_JOB_ID-$item/native/times.json"
done
