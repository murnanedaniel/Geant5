#!/usr/bin/env bash
# One node: private and shared memory of the simulation processes for different numbers of threads, with the official options and build
# (docs/benchmarks/sequential_build.md).
#   memory_node.sh <result dir> <pool> [<pool> ...]     pool: <processes>x<threads>:<events per process>[:fork]
# fork: every process forks once after the physics tables are built, and the child runs the events (--fork-test). What the child still shares with its
# parent at the end is what a fork would save.
# The build is the one of T_NEW_TAR with the plugin in T_PLUGINS/profile. Worker w reads its own part of the golden events (--rotate-events 1024).
res="${1:?result dir}"; shift; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res" "${G5_SCRATCH:?}"
source "$here/bench/jobs/node_setup.sh"
: "${T_NEW_TAR:?}" "${T_PLUGINS:?}" "${G5_INPUT:?}"
I=/tmp/g5install; mkdir -p $I
scr="$(mktemp -d "$G5_SCRATCH/memory.XXXXXX")"; trap 'rm -rf "${scr:?}"' EXIT
stop() { stamp "STOPPED: $*"; exit 1; }
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; free -g; } > "$res/code_$(hostname).txt"
for d in $(tar -tf "$T_NEW_TAR" | cut -d/ -f1 | sort -u); do [ -d "$I/$d" ] || tar -xf "$T_NEW_TAR" -C $I "$d" || stop "unpacking"; done
export G5_G4_PREFIX=$I/bo-pgo2-g4 G5_DD4HEP_PREFIX=$I/bo-pgo2-dd4hep G5_PLUGIN_PATH="$T_PLUGINS/profile"
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
official=(--slab-walk both --steering-arg=--electron-manager --steering-arg=lean --steering-arg=--zero-field --steering-arg=on
          --steering-arg=--constant-field --steering-arg=on --late-limit 25.5 --readout-window 25 --steering-arg=--late-finish --steering-arg=hit)
sha256sum "$T_NEW_TAR" "$G5_PLUGIN_PATH/libGeant5Bench.so" "$G5_INPUT" > "$res/inputs.sha256"
k=0
for x in "$@"; do
    IFS=: read -r layout n mode <<< "$x"; p="${layout%x*}" th="${layout#*x}"; k=$((k + 1)); t="${k}_${layout}_$n${mode:+_$mode}"; more=()
    case "${mode:-}" in "") ;; fork) more+=(--steering-arg=--fork-test) ;; *) stop "unknown mode $mode" ;; esac
    [ "$th" = 1 ] || more+=(--steering-arg=--ui "--steering-arg=/run/eventModulo~1")   # without threads Geant4 ignores it
    # 1.3 GiB per process and 0.25 per thread were measured or estimated before; a fork keeps the parent too.
    need=$(awk -v p="$p" -v t="$th" -v n="$n" -v f="${mode:+1}" 'BEGIN { print int(25 + p * (1.5 + 0.25 * t + 0.5 * f) + p * n * 0.0049) }')
    [ "$need" -le 420 ] || stop "pool $t would need about $need GiB"
    G5_PRELOAD="$(ls "$G5_G4_PREFIX"/lib/libG4*.so | paste -sd:):$tbb" inimage bash -c 'G5_PRELOAD= LD_PRELOAD= python3 "$0" "$1" --period 15 & m=$!; shift; python3 "$@"; rc=$?; kill $m; wait $m; exit $rc' \
        "$here/bench/memory_map.py" "$res/memory_$t.json" "$here/bench/bench.py" throughput --input "$G5_INPUT" --result "$res/pool_$t.json" --out-dir "$scr/$t" \
        --procs "$p" --threads "$th" --events-per-proc "$n" --same-events --rotate-events 1024 --pin compact --seed 3001 "${official[@]}" "${more[@]}" --label "memory $t" > "$res/pool_$t.log" 2>&1
    python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["pool"]["all_ok"] is not True)' "$res/pool_$t.json" || { tail -qn 3 "$scr/$t"/w*/log.txt | head -40; stop "pool $t failed"; }
    [ "${mode:-}" != fork ] || [ "$(grep -l "^G5_FORK child=.* threads=1$" "$scr/$t"/w*/log.txt | wc -l)" = "$p" ] || stop "pool $t: not every process forked"
    (cd "$scr/$t" && grep -HE "G5_(WINDOW|READOUT|NULLFIELD|SLAB_WALK [gn].*tracks|ELECTRON_MANAGER|ZERO_FIELD|CONSTANT_FIELD|LIBS|DDSIM_DONE|FORK)" w*/log.txt) | cut -c1-300 > "$res/logs_$t.txt"
    python3 "$here/bench/gate/window_arms.py" arm "$res/logs_$t.txt" --exact yes --window yes --rule hit --constant yes --workers "$p" > "$res/arm_$t.txt" 2>&1 || stop "pool $t: $(tail -1 "$res/arm_$t.txt")"
    mkdir -p "$res/workers_$t"; for d in "$scr/$t"/w*/; do cp "$d/bench.json" "$res/workers_$t/$(basename "$d").json" || stop "pool $t: no bench.json"; done
    stamp "$t $(tail -1 "$res/pool_$t.log")"; rm -rf "${scr:?}/${t:?}"
done
stamp "node done"
