#!/usr/bin/env bash
# One node: how often do the threads of some processes wait at 16 x 16, and does pinning stop it?
#   thread_waits_node.sh <result dir>
# Pools of the build in T_REF_TAR with the options T_REF, the same events in all. T_ORDER has the arms, one pool each: none (the kernel places
# the threads), compact (each process on 8 cores with both hardware threads), compact-mem (and its memory in the NUMA domain of these
# cores). bench/telemetry/thread_waits.py samples every pool from the host. bench.py removes the event files after each pool.
res="${1:?result dir}"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res" "${G5_SCRATCH:?}"
source "$here/bench/jobs/node_setup.sh"
: "${G5_PLUGIN_PATH:?}" "${T_REF_TAR:?}" "${T_REF?}" "${T_ORDER:?}"
scr="$(mktemp -d "$G5_SCRATCH/waits.XXXXXX")"; trap 'rm -rf "$scr"' EXIT; mkdir -p /tmp/g5install
procs="${T_PROCS:-16}" thr="${T_THREADS:-16}"
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
for d in $(tar -tf "$T_REF_TAR" | cut -d/ -f1 | sort -u); do [ -d "/tmp/g5install/$d" ] || tar -xf "$T_REF_TAR" -C /tmp/g5install "$d" || exit 1; done
b="$(tar -tf "$T_REF_TAR" | cut -d/ -f1 | sort -u | sed -n 's/-g4$//p')"
export G5_G4_PREFIX="/tmp/g5install/$b-g4" G5_DD4HEP_PREFIX="/tmp/g5install/$b-dd4hep"
preload="$(ls "$G5_G4_PREFIX"/lib/libG4*.so | paste -sd:):$tbb"
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; sha256sum "$G5_PLUGIN_PATH"/*.so "$T_REF_TAR"; echo "options: $T_REF"; echo "order: $T_ORDER"
  lscpu | grep -i "numa\|model name"; echo "numa_balancing $(cat /proc/sys/kernel/numa_balancing)"; } > "$res/code_$(hostname).txt"
i=0
for arm in $T_ORDER; do
    i=$((i + 1)); t="$(printf %02d $i)_$arm"
    python3 "$here/bench/telemetry/thread_waits.py" sample "$res/waits_$t.json.gz" --procs "$procs" --threads "$thr" --full-every 60 > "$res/waits_$t.log" 2>&1 & s=$!
    G5_PRELOAD="$preload" bench throughput --input "${G5_INPUT:?}" --result "$res/pool_$t.json" --out-dir "$scr/$t" --procs "$procs" --threads "$thr" \
        --events-per-proc "${T_POOL_EVENTS:-64}" --same-events --seed 3001 --pin "$arm" $T_REF --label "thread waits $t" > "$res/pool_$t.log" 2>&1
    python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["pool"]["all_ok"] is not True)' "$res/pool_$t.json" \
        || { kill $s 2>/dev/null; tail -qn 3 "$scr/$t"/w*/log.txt | head -20; stamp "pool $t failed"; exit 1; }
    wait $s || { bad=1; stamp "pool $t: the sampler failed: $(tail -1 "$res/waits_$t.log")"; }
    mkdir -p "$res/workers_$t"; for d in "$scr/$t"/w*/; do cp "$d/bench.json" "$res/workers_$t/$(basename "$d").json"; done
    python3 "$here/bench/telemetry/thread_waits.py" report "$res/waits_$t.json.gz" "$res/pool_$t.json" "$res/workers_$t" > "$res/report_$t.txt" 2>&1 || { bad=1; stamp "pool $t: no report"; }
    (cd "$scr/$t" && grep -HE "G5_(WINDOW|NULLFIELD|SLAB_WALK [gn].*tracks|ELECTRON_MANAGER|ZERO_FIELD|CONSTANT_FIELD mode|LIBS|DDSIM_DONE)" w*/log.txt) | cut -c1-300 > "$res/logs_$t.txt"
    if [ -n "${first:-}" ]; then   # every pool has to run with the options of the first
        python3 "$here/bench/gate/same_options.py" "$res/logs_$first.txt" "$res/logs_$t.txt" --tested nothing > "$res/options_$t.txt" 2>&1 \
            || { tail -1 "$res/options_$t.txt"; stamp "pools $first and $t do not have the same options"; exit 1; }
    else first="$t"; fi
    rm -rf "${scr:?}/$t"
    stamp "$t $(python3 -c 'import json,sys; p=json.load(open(sys.argv[1]))["pool"]; print("node_ms=%.1f loop=%.1f cpu_s=%.2f" % (3.6e6/p["events_per_node_hour_outer"], p["node_ms_per_event_steady"], p["cpu_s_per_event_total"]))' "$res/pool_$t.json") $(grep "^mean" "$res/report_$t.txt")"
done
stamp "node done"; [ -z "${bad:-}" ]   # a pool without telemetry fails the job after all pools have run
