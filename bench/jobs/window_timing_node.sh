#!/usr/bin/env bash
# One node: what the readout window costs and saves on top of all exact options, with pinned processes at 16 x 16.
#   window_timing_node.sh <result dir>
# T_ORDER has the arms, one pool each, all with the build in T_TAR, the plugin in G5_PLUGIN_PATH and the options in T_BASE:
#   plain   no more options
#   window  the time limit of 25.5 ns and the readout window of 25 ns inside the job
#   finish  the same, and --late-finish T_FINISH (visit or hit): a late track first completes its tracker and muon hits
# Every pool has to print the options of its arm. The size of the output per event is in pool_<arm>.json (output_mb_per_event).
res="${1:?result dir}"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res" "${G5_SCRATCH:?}"
source "$here/bench/jobs/node_setup.sh"
: "${G5_PLUGIN_PATH:?}" "${T_TAR:?}" "${T_BASE:?}" "${T_ORDER:?}"
case " $T_ORDER " in *" finish "*) : "${T_FINISH:?visit or hit}" ;; esac
scr="$(mktemp -d "$G5_SCRATCH/window.XXXXXX")"; trap 'rm -rf "$scr"' EXIT; mkdir -p /tmp/g5install
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
stop() { stamp "STOPPED: $*"; exit 1; }
for d in $(tar -tf "$T_TAR" | cut -d/ -f1 | sort -u); do [ -d "/tmp/g5install/$d" ] || tar -xf "$T_TAR" -C /tmp/g5install "$d" || exit 1; done
b="$(tar -tf "$T_TAR" | cut -d/ -f1 | sort -u | sed -n 's/-g4$//p')"
export G5_G4_PREFIX="/tmp/g5install/$b-g4" G5_DD4HEP_PREFIX="/tmp/g5install/$b-dd4hep"
preload="$(ls "$G5_G4_PREFIX"/lib/libG4*.so | paste -sd:):$tbb"
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; sha256sum "$G5_PLUGIN_PATH"/*.so "$T_TAR" "${G5_INPUT:?}"; echo "base: $T_BASE"; echo "order: $T_ORDER, finish rule: ${T_FINISH:-none}"; } > "$res/code_$(hostname).txt"
plain="" window="" finish="" i=0
for arm in $T_ORDER; do
    i=$((i + 1)); t="${i}_$arm"; opts=()
    case "$arm" in plain) ;; window | finish) opts=(--late-limit 25.5 --readout-window 25) ;; *) stop "unknown arm $arm" ;; esac
    [ "$arm" = finish ] && opts+=(--steering-arg=--late-finish "--steering-arg=$T_FINISH")
    stamp "pool $t: $T_BASE ${opts[*]}"
    G5_PRELOAD="$preload" bench throughput --input "$G5_INPUT" --result "$res/pool_$t.json" --out-dir "$scr/$t" --procs 16 --threads 16 --pin compact \
        --events-per-proc "${T_POOL_EVENTS:-1024}" --same-events --seed 3001 $T_BASE ${opts[@]+"${opts[@]}"} --label "window timing $t" > "$res/pool_$t.log" 2>&1
    mkdir -p "$res/workers_$t"; for d in "$scr/$t"/w*/; do cp "$d/bench.json" "$res/workers_$t/$(basename "$d").json"; done
    (cd "$scr/$t" && grep -HE "G5_(WINDOW|READOUT|NULLFIELD|SLAB_WALK [gn].*tracks|ELECTRON_MANAGER|ZERO_FIELD|LIBS|DDSIM_DONE)" w*/log.txt) | cut -c1-300 > "$res/logs_$t.txt"
    python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["pool"]["all_ok"] is not True)' "$res/pool_$t.json" \
        || { tail -qn 3 "$scr/$t"/w*/log.txt | head -40; stop "pool $t failed"; }
    [ "$(grep -c "G5_LIBS geant4=$G5_G4_PREFIX/lib dd4hep=$G5_DD4HEP_PREFIX/lib" "$res/logs_$t.txt")" = 16 ] || stop "pool $t: not the libraries of $b"
    n="$(grep -c "G5_WINDOW_FINISH " "$res/logs_$t.txt")"; r="$([ "${T_FINISH:-}" = hit ] && echo 2 || echo 1)"   # printed only with the rule on
    if [ "$arm" = finish ]; then [ "$(grep -c "G5_WINDOW_FINISH rule=$r " "$res/logs_$t.txt")" = 16 ] || stop "pool $t: not all workers report the finish rule"
    else [ "$n" = 0 ] || stop "pool $t: $n workers report a finish rule"; fi
    eval "$arm=$t"
    for pair in "plain window time_limit readout_window" "plain finish time_limit readout_window" "window finish nothing"; do
        read -r x y tested <<< "$pair"; { [ "$arm" = "$x" ] || [ "$arm" = "$y" ]; } && [ -n "${!x:-}" ] && [ -n "${!y:-}" ] || continue
        python3 "$here/bench/gate/same_options.py" "$res/logs_${!x}.txt" "$res/logs_${!y}.txt" --tested $tested > "$res/options_${x}_$y.txt" 2>&1 \
            || { tail -1 "$res/options_${x}_$y.txt"; stop "pools ${!x} and ${!y} are not comparable"; }
        stamp "$x and $y: $(tail -1 "$res/options_${x}_$y.txt")"
    done
    rm -rf "${scr:?}/$t"
    stamp "$t $(python3 -c 'import json,sys; p=json.load(open(sys.argv[1]))["pool"]; print("node_ms=%.1f loop=%.1f cpu_s=%.2f output_mb=%.3f rss_gb=%.1f" % (3.6e6/p["events_per_node_hour_outer"], p["node_ms_per_event_steady"], p["cpu_s_per_event_loop"], p["output_mb_per_event"], p["peak_sum_worker_rss_gb"]))' "$res/pool_$t.json")"
done
stamp "node done"
