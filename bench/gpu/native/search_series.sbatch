#!/bin/bash
#SBATCH -J g5-p3-evolve
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q regular
#SBATCH --gpus=4
#SBATCH -N 1
#SBATCH -t 01:08:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-series-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-series-$SLURM_JOB_ID
mkdir "$O"
nvidia-smi -L
rc=0
for tag in evolve tune; do
  export G5_BATCH_TAG=$tag
  args=(63119213 evolve 512 72 520 65 9 513 521 576)
  if [[ $tag == tune ]]; then args=(63119218 tune); fi
  echo "${args[*]}" >> "$O/roster"
  status=0
  bash bench/gpu/native/delivery512.sbatch "${args[@]}" > "$O/$tag.out" 2>&1 || status=$?
  if ((!status)); then
    python3 -B bench/gpu/native/fresh_report.py "$A/p3-scale-$SLURM_JOB_ID-$tag" > "$O/$tag.report" || status=1
  fi
  echo "$status" > "$O/$tag.status"
  echo "case $tag status $status"
  if ((status)); then rc=1; fi
done
exit "$rc"
