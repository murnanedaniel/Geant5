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
export G5_SERVICE_SOURCE="$PWD/bench/gpu/native/graph_service.cu" G5_HOST_FLAGS=-DG5_GRAPH
G5_CUDA_SOURCE=$PWD/bench/gpu/native/loop.cu srun -N1 -n1 -c32 --exclusive bash bench/gpu/exact/build.sh "$A" >"$A/build-$SLURM_JOB_ID.out" 2>&1 &
pid=$!
rc=0
srun -N1 -n1 -c96 --exclusive --cpu-bind=none bash bench/gpu/shower/live_build.sh "$A" || rc=1
wait "$pid" || exit 2
exit "$rc"
