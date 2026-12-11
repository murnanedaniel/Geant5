#!/usr/bin/env bash
# One node: the official configuration with the same golden events in every process against distinct events in every process
# (docs/benchmarks/independent_inputs.md).
#   independent_inputs_node.sh <result dir> <arm> <arm>      arms: same, indep; the order is that of the arguments
# same    --same-events on G5_INPUT (ttbar_pu0_1024.hepmc3): all 16 processes simulate the same 1,024 events, seeds 3001 to 3016
# indep   no --same-events on I_INPUT: process w simulates events w x 1024 to w x 1024 + 1023, seeds 3001 to 3016
# Both use the build in T_TAR, the plugin in T_PLUGIN and the options of the official command in docs/hill_climb.md.
set -uo pipefail
res="${1:?result dir}"; shift; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res" "${G5_SCRATCH:?}"; res="$(cd "$res" && pwd)"
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS; export G5_REPO_DIR="$here"; source "$here/bench/jobs/node_setup.sh"
: "${T_TAR:?}" "${T_PLUGIN:?}" "${G5_INPUT:?}" "${I_INPUT:?}"
I=/tmp/g5install; mkdir -p "$I"; scr="$(mktemp -d "$G5_SCRATCH/indep.XXXXXX")"; trap 'rm -rf "${scr:?}"' EXIT
stop() { stamp "STOPPED: $*"; exit 1; }
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
opts=(--slab-walk both --steering-arg=--electron-manager --steering-arg=lean --steering-arg=--zero-field --steering-arg=on
      --steering-arg=--constant-field --steering-arg=on --steering-arg=--ui "--steering-arg=/run/eventModulo~1"
      --late-limit 25.5 --readout-window 25 --steering-arg=--late-finish --steering-arg=hit
      --steering-arg=--em-settings --steering-arg=deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3)
for d in $(tar -tf "$T_TAR" | cut -d/ -f1 | sort -u); do [ -d "$I/$d" ] || tar -xf "$T_TAR" -C "$I" "$d" || stop "unpacking"; done
b="$(tar -tf "$T_TAR" | cut -d/ -f1 | sort -u | sed -n 's/-g4$//p')"
export G5_G4_PREFIX="$I/$b-g4" G5_DD4HEP_PREFIX="$I/$b-dd4hep" G5_PLUGIN_PATH="$T_PLUGIN"
preload="$(ls "$G5_G4_PREFIX"/lib/libG4*.so | paste -sd:):$tbb"
[ "$(python3 -c 'import sys; print(sum(1 for l in open(sys.argv[1], "rb") if l.startswith(b"E ")))' "$I_INPUT")" = 16384 ] || stop "I_INPUT needs 16384 events"
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; hostname; sha256sum "$T_TAR" "$T_PLUGIN/libGeant5Bench.so" "$G5_INPUT" "$I_INPUT"; } > "$res/code_$(hostname).txt"
k=0
for arm in "$@"; do
    k=$((k + 1)); t="${k}_${arm}_1024"
    case "$arm" in same) inp=("$G5_INPUT" --same-events) ;; indep) inp=("$I_INPUT") ;; *) stop "unknown arm $arm" ;; esac
    stamp "pool $t: ${inp[*]}"
    G5_PRELOAD="$preload" bench throughput --input "${inp[@]}" --result "$res/pool_$t.json" --out-dir "$scr/$t" --procs 16 --threads 16 \
        --events-per-proc 1024 --seed 3001 --pin compact "${opts[@]}" --label "independent inputs $t" > "$res/pool_$t.log" 2>&1
    (cd "$scr/$t" && grep -HE "G5_(WINDOW|READOUT|SLAB_WALK [gn].*tracks|ELECTRON_MANAGER|ZERO_FIELD|CONSTANT_FIELD|LIBS|DDSIM_DONE|EM_DROP|EM_SETTINGS stopped)" w*/log.txt) | cut -c1-300 > "$res/logs_$t.txt"
    python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["pool"]["all_ok"] is not True)' "$res/pool_$t.json" || { tail -qn 3 "$scr/$t"/w*/log.txt | head -20; stop "pool $t failed"; }
    [ "$(grep -c "G5_LIBS geant4=$G5_G4_PREFIX/lib dd4hep=$G5_DD4HEP_PREFIX/lib" "$res/logs_$t.txt")" = 16 ] || stop "pool $t: other libraries"
    python3 "$here/bench/gate/window_arms.py" arm "$res/logs_$t.txt" --exact yes --window yes --rule hit --constant yes --workers 16 > "$res/arm_$t.txt" 2>&1 || stop "pool $t: $(tail -1 "$res/arm_$t.txt")"
    [ "$(grep -lE "G5_EM_SETTINGS stopped_when_made=[1-9]" "$scr/$t"/w*/log.txt | wc -l)" = 16 ] || stop "pool $t: the drop did not act in every process"
    mkdir -p "$res/workers_$t"; for d in "$scr/$t"/w*/; do cp "$d/bench.json" "$res/workers_$t/$(basename "$d").json" || stop "pool $t: no bench.json"; done
    python3 "$here/bench/gate/event_batches.py" 1 "$res/workers_$t"/*.json > "$res/batches_$t.txt" 2>&1 || stop "pool $t: $(tail -1 "$res/batches_$t.txt")"
    python3 "$here/bench/jobs/independent_inputs.py" check "$res/pool_$t.json" "$arm" > "$res/inputs_$t.txt" 2>&1 || stop "pool $t: $(tail -1 "$res/inputs_$t.txt")"
    rm -rf "${scr:?}/$t"
    stamp "$t $(python3 -c 'import json,sys; p=json.load(open(sys.argv[1]))["pool"]; print("node_ms=%.1f cpu_s=%.3f rss_gb=%.1f" % (3.6e6/p["events_per_node_hour_outer"], p["cpu_s_per_event_loop"], p["peak_sum_worker_rss_gb"]))' "$res/pool_$t.json")"
done
stamp "node done"
