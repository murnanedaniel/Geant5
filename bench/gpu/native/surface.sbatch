#!/bin/bash
#SBATCH -J g5-p3-surface
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:10:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-surface-%j.out
set -euo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
pids=()
for layout in bank team; do
  (
    export G5_LINK_LABEL=$layout G5_HOST_FLAGS="-DG5_GRAPH -DG5_INDEX -DG5_EMPTY -DG5_STREAM"
    if [[ $layout == team ]]; then
      export G5_DEVICE_JOB=63107739
      export G5_HOST_FLAGS="$G5_HOST_FLAGS -DG5_AUDIT -DG5_READBACK -DG5_TEAM"
    else
      export G5_DEVICE_JOB=63107599
    fi
    srun --exclusive -N1 -n1 -c48 bash bench/gpu/shower/live_build.sh "$A"
    cmp "$A/link-$G5_DEVICE_JOB/lib/libG5Transport.so" "$A/link-$SLURM_JOB_ID-$layout/lib/libG5Transport.so"
  ) > "$A/p3-surface-$SLURM_JOB_ID-$layout.log" 2>&1 &
  pids+=($!)
done
for pid in "${pids[@]}"; do wait "$pid"; done
