#!/bin/bash
#SBATCH -J g5-p3-packpair
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -C cpu
#SBATCH -N 1
#SBATCH -t 00:10:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/link-%j.out
set -euo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
export G5_SERVICE_SOURCE=$PWD/bench/gpu/native/passive.cu G5_RETAIN_REASON=1 G5_STACK_TRACE=1
export G5_HOST_FLAGS="-DG5_GRAPH -DG5_INDEX -DG5_EMPTY -DG5_STREAM -DG5_FAST_HOST -DG5_STREAM_PLAY -DG5_PASSIVE -DG5_STACK_TRACE"
srun -N1 -n1 -c96 --cpu-bind=none bash bench/gpu/shower/live_build.sh "$A"
