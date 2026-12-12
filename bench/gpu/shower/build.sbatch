#!/bin/bash
#SBATCH -J g5-p2-build
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:10:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/build-%j.out
set -euo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/deliver"
export G5_CUDA_SOURCE=$PWD/bench/gpu/shower/${1:?source basename}.cu
srun -N1 -n1 -c32 bash bench/gpu/exact/build.sh "$A"
