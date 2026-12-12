#!/bin/bash
#SBATCH -J g5-astra-build
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:10:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/build-%j.out
set -eo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/wt"
srun -N1 -n1 -c32 bash bench/gpu/exact/build.sh "$A"
