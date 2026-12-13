#!/bin/bash
#SBATCH -J g5-p3-lanes
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q regular
#SBATCH --gpus=4
#SBATCH -N 1
#SBATCH -t 01:45:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-series-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-series-$SLURM_JOB_ID
mkdir "$O"
build=$1
shift
[[ $build =~ ^[0-9]+$ && $1 == 0 ]] && (( $# >= 2 && $# <= 7 )) || exit 2
declare -A seen
for code in "$@"; do
  [[ $code =~ ^[0-9]+$ && -z ${seen[$code]:-} ]] && ((code<64)) || exit 2
  seen[$code]=1
  echo "$build:lane$code" >> "$O/roster"
done
nvidia-smi -L
sha256sum "$A/build-$build/replay" > "$O/programs.sha256"
rc=0
for code in "$@"; do
  tag=lane$code
  export G5_BATCH_TAG=$tag G5_LANE_PROGRAM=$code
  D=$A/p3-scale-$SLURM_JOB_ID-$tag
  status=0
  bash bench/gpu/native/delivery512.sbatch "$build" photon2 > "$O/$tag.out" 2>&1 || status=$?
  if ((!status)); then
    test "$(grep -c "^lane_program code=$code " "$D/log")" = 8 || status=1
    cmp "$A/build-$build/replay" "$D/measure" || status=1
    if ((code)); then cmp "$A/p3-scale-$SLURM_JOB_ID-lane0/assignment.csv" "$D/assignment.csv" || status=1; fi
    python3 -B bench/gpu/native/fresh_report.py "$D" > "$O/$tag.report" || status=1
  fi
  echo "$status" > "$O/$tag.status"
  echo "case $build $tag status $status"
  if ((status)); then rc=1; fi
  if ((!code && status)); then exit 1; fi
done
sha256sum -c "$O/programs.sha256"
exit "$rc"
