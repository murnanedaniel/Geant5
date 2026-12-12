#!/bin/bash
# The chain verifies both copies against the retained single-copy file.
# Read that file to avoid counting any event twice.
set -eo pipefail
A=$(realpath ..)
pool=$A/pool-${1:?production job}
chain=$A/chain-${2:?production chain}
O=$A/audit-$1
mkdir -p "$O"
source bench/jobs/env_perlmutter.sh
unset G5_PLUGIN_PATH G5_PRELOAD
export G5_NO_G4DATA=1 G5_SCRATCH=$O G5_EXTRA_MOUNTS=$A
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
# Stage read-only inputs on the node once. Random access to individual
# columns on CFS can stall while reading large baskets repeatedly.
cache=$(mktemp -d /tmp/g5audit.XXXXXX)
pids=()
for run in 1000 1002 1004 1006; do
  path=$pool/run_$run/production/w000
  clean=$cache/$run.root
  test -s "$chain/g4/run_$run/edm4hep.json"
  cp "$chain/g4/run_$run/edm4hep.root" "$clean"
  mkdir "$O/$run"
  mkdir "$cache/$run"
  ln -s "$clean" "$cache/$run/edm4hep.root"
  ln -s "$path/log.txt" "$cache/$run/log.txt"
  inimage python3 bench/window/production_check.py "$cache/$run" --json "$O/$run/check.json" > "$O/$run/check.log" 2>&1 &
  pids+=($!)
  inimage python3 bench/gpu/shower/readback.py "$path" "$O/$run/hits.json" "$clean" > "$O/$run/hits.log" 2>&1 &
  pids+=($!)
done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
exit "$rc"
