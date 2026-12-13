#!/bin/bash
#SBATCH -J g5-p3-seriescheck
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:45:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-seriescheck-%j.out
set -euo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
[[ $1 =~ ^[0-9]+$ ]]
case "$2" in
  pools) labels=(g2 g4 g3) ;;
  receipts) labels=(keep digest) ;;
  more) labels=(t32 t40 t48) ;;
  workers) labels=(w24 w16 w32) ;;
  forest) labels=(normal proof tree concurrent) ;;
  launch) labels=(original single warm staged) ;;
  *) exit 1 ;;
esac
O=$A/p3-seriescheck-$SLURM_JOB_ID
mkdir "$O"
pids=()
for label in "${labels[@]}"; do
  (
    rc=0
    for engine in native external; do
      if [[ ! -s $A/p3-whole-$1-$label/$engine/times.json ]]; then rc=2; fi
    done
    if ((rc==0)); then
      export G5_CHECK_LABEL=$label
      bash bench/gpu/native/whole_audit.sbatch "$1-$label" 63117650 63119977 > "$O/$label.log" 2>&1 || rc=$?
    fi
    echo "$rc" > "$O/$label.status"
    exit "$rc"
  ) &
  pids+=($!)
done
failed=0
for pid in "${pids[@]}"; do wait "$pid" || failed=1; done
exit "$failed"
