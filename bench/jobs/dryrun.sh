#!/usr/bin/env bash
# Pre-submission check for a job script, run on the login node. Usage:
#
#   source bench/jobs/env_perlmutter.sh; export G5_REPO_DIR=... G5_PLUGIN_PATH=...
#   bench/jobs/dryrun.sh [steering options for ddsim_golden.py ...]
#
# Checks what a job needs before it reaches srun or the container: the repo and node set-up
# script, the input, the Geant4 data source, the plugin library and the actions it declares,
# the stock reference fingerprint, and that the steering accepts the options. Then one
# container run of ddsim_golden.py with those options on one 10 GeV mu- (charged, so the
# field is used), with a limit of G5_DRY_TIMEOUT (90) s, reading the Geant4 data from G5_G4DATA_DRY (a directory;
# default $G5_WORK/cache/g4data) so nothing is staged on the login node.
# Exit code 0 only if everything passed.
set -uo pipefail
fail=0
ok() { echo "ok   $*"; }
bad() { echo "FAIL $*"; fail=1; }
: "${G5_WORK:?source bench/jobs/env_perlmutter.sh first}"
repo="${G5_REPO_DIR:-}"
[ -n "$repo" ] && [ -f "$repo/bench/jobs/node_setup.sh" ] && ok "G5_REPO_DIR $repo" || bad "G5_REPO_DIR unset or without bench/jobs/node_setup.sh"
[ -f "${G5_INPUT:-/nonexistent}" ] && ok "input $G5_INPUT" || bad "input ${G5_INPUT:-unset} missing"
[ -e "${G5_G4DATA_SRC:-/nonexistent}" ] && ok "Geant4 data source $G5_G4DATA_SRC" || bad "G5_G4DATA_SRC ${G5_G4DATA_SRC:-unset} missing"
lib="${G5_PLUGIN_PATH:-}/libGeant5Bench.so"
if [ -f "$lib" ]; then
    ok "plugin $lib"
    comp="${G5_PLUGIN_PATH}/libGeant5Bench.components"
    for a in ${G5_DRY_ACTIONS:-}; do
        grep -q "$a" "$comp" && ok "plugin declares $a" || bad "plugin does not declare $a"
    done
else
    bad "plugin ${lib} missing"
fi
ref="$repo/results/baseline-2026-12-08/62875347/fingerprint_stock_T1_first16.json"
[ -f "$ref" ] && ok "stock reference fingerprint" || bad "reference $ref missing"
mkdir -p "${G5_SCRATCH:-/nonexistent}" 2>/dev/null && ok "scratch $G5_SCRATCH" || bad "scratch ${G5_SCRATCH:-unset} not writable"
[ "$fail" = 0 ] || { echo "dry run FAILED before the container run"; exit 1; }

d="$(mktemp -d "$G5_SCRATCH/dryrun.XXXXXX")"
t0=$(date +%s)
G5_G4DATA="${G5_G4DATA_DRY:-$G5_WORK/cache/g4data}" G5_MOUNTS="$G5_WORK:$G5_SCRATCH${G5_EXTRA_MOUNTS:+:$G5_EXTRA_MOUNTS}" \
    timeout "${G5_DRY_TIMEOUT:-90}" "$repo/stack/run_in_image.sh" python3 "$repo/stack/ddsim_golden.py" --gun mu- --gun-energy 10 \
    --output "$d/edm4hep.root" --events 1 --threads 1 --seed 1001 "$@" > "$d/run.log" 2>&1
rc=$?
dt=$(( $(date +%s) - t0 ))
if [ "$rc" = 0 ] && grep -q "G5_DDSIM_DONE rc=" "$d/run.log"; then
    ok "one-event container run in ${dt} s with: $*"
    grep -h "G5_NULLFIELD\|G5_UNIFORM\|G5_DDSIM_DONE" "$d/run.log" | sed 's/^/     /'
else
    bad "one-event container run rc=$rc after ${dt} s; log $d/run.log"
    tail -15 "$d/run.log" | sed 's/^/     /'
fi
for f in "$d"/*.json; do [ -f "$f" ] && python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$f" && ok "valid JSON $(basename "$f")"; done
[ "$fail" = 0 ] && { echo "dry run passed, output kept in $d"; exit 0; } || { echo "dry run FAILED"; exit 1; }
