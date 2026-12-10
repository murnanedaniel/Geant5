#!/usr/bin/env bash
# One node: time of the production stack with and without --electron-manager lean (docs/ideas.md, X25).
#   electron_timing_node.sh <result dir>
# Pools of 16 x 16 one after the other, the same events in all, order ref lean lean ref and again (E_ORDER). Same build as
# electron_identity_node.sh.
res="${1:?result dir}"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res"
source "$here/bench/jobs/node_setup.sh"
: "${G5_PLUGIN_PATH:?}"
scr="$(mktemp -d "$G5_SCRATCH/etime.XXXXXX")"; mkdir -p /tmp/g5install; b=bo-pgo-tls-name
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
[ -d /tmp/g5install/$b-g4 ] || tar -xf "${G5_PROD_TAR:?}" -C /tmp/g5install || exit 1
export G5_G4_PREFIX=/tmp/g5install/$b-g4 G5_DD4HEP_PREFIX=/tmp/g5install/$b-dd4hep
export G5_PRELOAD="$(ls $G5_G4_PREFIX/lib/libG4*.so | paste -sd:):$tbb"
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; sha256sum "$G5_PLUGIN_PATH"/*.so "$G5_PROD_TAR"; } | tee "$res/code.txt"
opts="${E_OPTIONS:---slab-walk both}"; echo "options of both sides: $opts"; first=""
k=0
for a in ${E_ORDER:-ref lean lean ref ref lean lean ref}; do
    k=$((k + 1)); t="${k}_$a"; x=(); [ "$a" = ref ] || x=(--steering-arg=--electron-manager --steering-arg="$a")
    bench throughput --input "$G5_INPUT" --result "$res/pool_$t.json" --out-dir "$scr/$t" --procs "${E_PROCS:-16}" --threads "${E_THREADS:-16}" --events-per-proc "${E_POOL_EVENTS:-64}" \
        --same-events --seed 3001 $opts "${x[@]}" > "$res/pool_$t.log" 2>&1
    grep -h "G5_WINDOW\|G5_NULLFIELD\|G5_SLAB_WALK [gn].*tracks\|G5_ELECTRON_MANAGER\|G5_ALLOCATOR\|G5_DDSIM_DONE" "$scr/$t"/w*/log.txt | cut -c1-300 > "$res/logs_$t.txt"
    # The lean pools differ from the first reference pool in the electron manager alone.
    if [ "$a" = ref ]; then first="${first:-$res/logs_$t.txt}"
    else python3 "$here/bench/gate/same_options.py" "$first" "$res/logs_$t.txt" --tested electron_manager | tail -1 || true; fi
    stamp "$t $(python3 -c 'import json,sys; p=json.load(open(sys.argv[1]))["pool"]; print("ok=%s node_ms=%.2f cpu_s=%.3f" % (p["all_ok"], p["node_ms_per_event_steady"], p["cpu_s_per_event_loop"]))' "$res/pool_$t.json") lean_workers=$(grep -c "e- mode=lean" "$res/logs_$t.txt")"
done
stamp "job done"
