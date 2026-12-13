#!/bin/bash
#SBATCH -J g5-p3-feedback
#SBATCH -N 1
#SBATCH -C gpu
#SBATCH -A m4958_g
#SBATCH -q debug
#SBATCH --gpus=4
#SBATCH -t 00:29:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-feedback-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
for arm in release feedback early; do
  export G5_SETUP_LABEL=$arm
  build=63121466
  startup=normal
  policy=pgo
  order=first
  case "$arm" in
    release) build=63113742-pathasync; policy=fixed ;;
    feedback) order=second ;;
    early) startup=overlap ;;
  esac
  echo "arm $arm order $order startup $startup build $build"
  srun -N1 -n1 -c128 --gpus=4 --cpu-bind=none bash bench/gpu/native/whole.sh "$order" 32 128 "$build" "$startup" shared early "$policy"
  test -s "$A/p3-whole-$SLURM_JOB_ID-$arm/native/times.json"
done
