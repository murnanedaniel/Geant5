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
opts="${E_OPTIONS:---slab-walk both}"; echo "options of both sides: $opts";
k=0
for a in ${E_ORDER:-ref lean lean ref ref lean lean ref}; do
    k=$((k + 1)); t="${k}_$a"; x=(); [ "$a" = ref ] || x=(--steering-arg=--electron-manager --steering-arg="$a")
    bench throughput --input "$G5_INPUT" --result "$res/pool_$t.json" --out-dir "$scr/$t" --procs "${E_PROCS:-16}" --threads "${E_THREADS:-16}" --events-per-proc "${E_POOL_EVENTS:-64}" \
        --same-events --seed 3001 $opts "${x[@]}" > "$res/pool_$t.log" 2>&1
    (cd "$scr/$t" && grep -H "G5_WINDOW\|G5_NULLFIELD\|G5_SLAB_WALK [gn].*tracks\|G5_ELECTRON_MANAGER\|G5_ALLOCATOR\|G5_DDSIM_DONE" w*/log.txt) | cut -c1-300 > "$res/logs_$t.txt"
    # Every pool is complete, the lean loop is on in all its workers or in none, and each pair of neighbours in the order that
    # differs in the mode differs in nothing else. A pool that fails ends the job: its time would not be comparable.
    python3 -c 'import json,sys; sys.exit(not json.load(open(sys.argv[1]))["pool"]["all_ok"])' "$res/pool_$t.json" || { stamp "pool $t failed"; exit 1; }
    on="$(grep -c "e- mode=lean" "$res/logs_$t.txt")"
    [ "$on" = "$([ "$a" = ref ] && echo 0 || echo "${E_PROCS:-16}")" ] || { stamp "pool $t: lean loop in $on workers"; exit 1; }
    for o in ${done_pools:-}; do   # against one pool of the other mode
        [ "${o#*_}" = "$a" ] && continue
        python3 "$here/bench/gate/same_options.py" "$res/logs_$o.txt" "$res/logs_$t.txt" --tested electron_manager > "$res/options_$t.txt" 2>&1 \
            || { tail -1 "$res/options_$t.txt"; stamp "pool $t: NOT COMPARABLE"; exit 1; }
        tail -1 "$res/options_$t.txt"; break
    done
    done_pools="${done_pools:-} $t"
    stamp "$t $(python3 -c 'import json,sys; p=json.load(open(sys.argv[1]))["pool"]; print("ok=%s node_ms=%.2f cpu_s=%.3f" % (p["all_ok"], p["node_ms_per_event_steady"], p["cpu_s_per_event_loop"]))' "$res/pool_$t.json") lean_workers=$(grep -c "e- mode=lean" "$res/logs_$t.txt")"
done
stamp "job done"
