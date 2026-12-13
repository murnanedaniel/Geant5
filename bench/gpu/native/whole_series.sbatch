#!/bin/bash
#SBATCH -J g5-p3-outer
#SBATCH -N 1
#SBATCH -C gpu
#SBATCH -A m4958_g
#SBATCH -q regular
#SBATCH --gpus=4
#SBATCH -t 00:55:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-series-%j.out
set -euo pipefail
ulimit -c 0
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-series-$SLURM_JOB_ID
mkdir "$O"
nvidia-smi -L
id=63121300
seal=72b6869c1667752e308313d48803e3adce97a2a7abb735ed63d348ce3de08bc0
cmp "$A/p3-gangdata-$id/verified" <(echo "$seal")
status=0
bash bench/gpu/native/workers.sbatch > "$O/workers.log" 2>&1 || status=$?
echo "$status" > "$O/workers.status"
rc=$status
for arm in original single warm staged; do
  order=second
  if [[ $arm == single || $arm == staged ]]; then order=first; fi
  status=0
  bash bench/gpu/native/gang.sbatch "$id" "$seal" "$order" "$arm" > "$O/$arm.log" 2>&1 || status=$?
  echo "$status" > "$O/$arm.status"
  if ((status)); then rc=1; fi
done
exit "$rc"
