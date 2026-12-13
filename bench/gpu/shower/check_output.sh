#!/bin/bash
# Run inside a CPU allocation. The result directory is separate from the
# producer. Validate both the simulation file and the device contribution rows.
set -eo pipefail
A=$(realpath ..)
pool=$A/pool-$1/$2
O=$A/audit-$1
mkdir -p "$O"
source bench/jobs/env_perlmutter.sh
unset G5_PLUGIN_PATH G5_PRELOAD
export G5_NO_G4DATA=1 G5_SCRATCH=$O G5_EXTRA_MOUNTS=$A
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
rc=0
inimage python3 bench/window/production_check.py "$pool"/w* --json "$O/production.json" > "$O/production.log" 2>&1 || rc=1
if [[ $2 != reference ]]; then
  pids=()
  for path in "$pool"/w*/; do
    worker=$(basename "$path")
    inimage python3 bench/gpu/shower/readback.py "$path" "$O/$worker.json" > "$O/$worker.log" 2>&1 &
    pids+=($!)
  done
  for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
fi
exit "$rc"
