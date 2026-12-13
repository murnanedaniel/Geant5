#!/bin/bash
#SBATCH -J g5-p3-extended
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q regular
#SBATCH --gpus=4
#SBATCH -N 1
#SBATCH -t 01:55:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-series-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-series-$SLURM_JOB_ID
mkdir "$O"
options=(63120345:base 63121039:signed 63121001:words 63120954:photonqueue)
if [[ ${1:-} == layout ]]; then
  options=(63120345:base 63121743:packed 63121532:sparse 63121387:head)
fi
printf '%s\n' "${options[@]}" > "$O/roster"
for variant in "${options[@]}"; do
  build=${variant%:*}
  sha256sum "$A/build-$build/replay" >> "$O/programs.sha256"
done
nvidia-smi -L
rc=0
for variant in "${options[@]}"; do
  IFS=: read -r build mode <<< "$variant"
  export G5_BATCH_TAG=$mode
  src=$A/p3-scale-$SLURM_JOB_ID-$mode
  status=0
  clock=refill
  if [[ $mode == head ]]; then clock=merge; fi
  bash bench/gpu/native/extended.sbatch "$build" 63119700 "$clock" "$mode" > "$O/$mode.out" 2>&1 || status=$?
  if ((!status)); then
    cmp "$A/build-$build/replay" "$src/measure" || status=1
    python3 -B bench/gpu/native/fresh_report.py "$src" > "$O/$mode.report" || status=1
  fi
  if [[ $mode != base && $status == 0 ]]; then
    if [[ $mode != head ]]; then
      cmp "$A/p3-scale-$SLURM_JOB_ID-base/assignment.csv" "$src/assignment.csv" || status=1
    fi
    cmp "$A/p3-scale-$SLURM_JOB_ID-base/mapping.csv" "$src/mapping.csv" || status=1
  fi
  echo "$status" > "$O/$mode.status"
  echo "case $build $mode status $status"
  if ((status)); then rc=1; fi
  if [[ $mode == base && $status != 0 ]]; then exit 1; fi
done
sha256sum -c "$O/programs.sha256"
exit "$rc"
