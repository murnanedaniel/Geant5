#!/bin/bash
#SBATCH -J g5-p2-audit
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:30:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/review-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/deliver"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
python=/global/common/software/nersc/pe/conda-envs/26.11.0/python-3.13/nersc-python/bin/python
D=bench/gpu/shower
O=$A/review-$SLURM_JOB_ID
mkdir "$O"
pids=()
for arm in screen production; do
  case "$arm" in
    screen) pool=$1; chain=$2; ref=(--reference "$3" "$4") ;;
    production) pool=$5; chain=$6; ref=() ;;
  esac
  "$python" "$D/check_files.py" "$A" "$O/$arm" "$pool" "$chain" "${ref[@]}" > "$O/$arm.log" 2>&1 &
  pids+=($!)
  "$python" "$D/check_pairs.py" "$A/chain-$chain/gate.json" "$O/$arm-pairs.csv" > "$O/$arm-pairs.log" 2>&1 &
  pids+=($!)
  "$python" "$D/verify_gate.py" "$A/chain-$chain/gate.json" "$O/$arm-verdicts.csv" > "$O/$arm-verdicts.log" 2>&1 &
  pids+=($!)
done
rc=0
bash "$D/check_production.sh" "$5" "$6" || rc=1
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
cat "$O"/*.log
exit "$rc"
