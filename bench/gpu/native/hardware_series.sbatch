#!/bin/bash
#SBATCH -J g5-p3-batch
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q regular
#SBATCH --gpus=4
#SBATCH -N 1
#SBATCH -t 01:40:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-series-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-series-$SLURM_JOB_ID
mkdir "$O"
printf '%s\n' "$@" > "$O/roster"
nvidia-smi -L
test "$#" -ge 3 && test "$#" -le 6
rc=0
for option in "$@"; do
  IFS=: read -r build mode <<< "$option"
  [[ $build =~ ^[0-9]+$ && $mode =~ ^(grid[012]|photon[012]|indexed|occupancy|tune|burst|bands|columns)$ ]] || exit 2
  export G5_BATCH_TAG=$mode
  trial=$A/p3-scale-$SLURM_JOB_ID-$mode
  status=0
  bash bench/gpu/native/delivery512.sbatch "$build" "$mode" > "$O/$mode.out" 2>&1 || status=$?
  if ((!status)); then
    python3 -B bench/gpu/native/fresh_report.py "$trial" > "$O/$mode.report" || status=$?
  fi
  echo "$status" > "$O/$mode.status"
  echo "case $build $mode status $status"
  if ((status)); then rc=1; fi
done
exit "$rc"
