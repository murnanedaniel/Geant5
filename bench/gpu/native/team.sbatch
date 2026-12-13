#!/bin/bash
#SBATCH -J g5-p3-link
#SBATCH -A m4958
#SBATCH -C cpu
#SBATCH -q regular
#SBATCH -N 1
#SBATCH -t 00:09:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/link-%j.out
set -euo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
export G5_SERVICE_SOURCE="$PWD/bench/gpu/native/team.cu" G5_HOST_FLAGS="-DG5_GRAPH -DG5_INDEX -DG5_EMPTY -DG5_STREAM -DG5_AUDIT -DG5_READBACK -DG5_TEAM"
srun -N1 -n1 -c96 --cpu-bind=none bash bench/gpu/shower/live_build.sh "$A"
