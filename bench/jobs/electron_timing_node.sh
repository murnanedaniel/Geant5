#!/usr/bin/env bash
# One node: time of the production stack with and without an option that is being tested (docs/ideas.md, X25 and X34).
#   electron_timing_node.sh <result dir>
# Pools of 16 x 16 one after the other, the same events in all, order ref lean lean ref and again (E_ORDER). Same build as
# electron_identity_node.sh.
res="${1:?result dir}"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res"
source "$here/bench/jobs/node_setup.sh"
: "${G5_PLUGIN_PATH:?}"
scr="$(mktemp -d "$G5_SCRATCH/etime.XXXXXX")"; mkdir -p /tmp/g5install
b="$(tar -tf "${G5_PROD_TAR:?}" | cut -d/ -f1 | sort -u | sed -n 's/-g4$//p')"; [ -n "$b" ] || { echo "no Geant4 in $G5_PROD_TAR"; exit 2; }   # the build in the tar file
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
[ -d /tmp/g5install/$b-g4 ] || tar -xf "${G5_PROD_TAR:?}" -C /tmp/g5install || exit 1
export G5_G4_PREFIX=/tmp/g5install/$b-g4 G5_DD4HEP_PREFIX=/tmp/g5install/$b-dd4hep
export G5_PRELOAD="$(ls $G5_G4_PREFIX/lib/libG4*.so | paste -sd:):$tbb"
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; sha256sum "$G5_PLUGIN_PATH"/*.so "$G5_PROD_TAR"; } | tee "$res/code.txt"
opts="${E_OPTIONS:---slab-walk both}"; echo "options of all arms: $opts"
# An arm <name> of E_ORDER adds the options E_ARM_<name>, which change what E_TESTED_<name> says (names of same_options.py).
E_ARM_lean="--steering-arg=--electron-manager --steering-arg=lean" E_TESTED_lean=electron_manager
E_ARM_direct="--steering-arg=--electron-manager --steering-arg=direct" E_TESTED_direct=electron_manager
E_ARM_zero="--steering-arg=--zero-field --steering-arg=on" E_TESTED_zero=zero_field
E_ARM_constant="--steering-arg=--constant-field --steering-arg=on" E_TESTED_constant=constant_field
E_ARM_null="--steering-arg=--null-field --steering-arg=${E_NULL:-ECalBarrel,ECalEndcap,HCalBarrel,HCalEndcap,MuonSpectrometer}" E_TESTED_null=null_field
E_ARM_both="$E_ARM_zero $E_ARM_null" E_TESTED_both="zero_field null_field"
# What every worker of the arm has to print, and no worker of the first pool (patterns, one per line).
E_MARK_lean="G5_ELECTRON_MANAGER e- mode=lean" E_MARK_direct="G5_ELECTRON_MANAGER e- direct calls on" E_MARK_zero="G5_ZERO_FIELD mode=on .*shortened=[1-9]" E_MARK_null="G5_NULLFIELD set "
E_MARK_constant="G5_CONSTANT_FIELD mode=on .*shortened=[1-9]"
E_MARK_both="$E_MARK_zero"$'\n'"$E_MARK_null"
workers_with() { grep -- "$1" "$2" | cut -d: -f1 | sort -u | wc -l; }   # pattern, logs of a pool
order="${E_ORDER:-ref lean lean ref ref lean lean ref}"; [ "${order%% *}" = ref ] || { echo "E_ORDER has to start with ref"; exit 2; }
k=0
for a in $order; do
    k=$((k + 1)); t="${k}_$a"; x=(); [ "$a" = ref ] || { o="E_ARM_$a"; read -r -a x <<< "${!o:?}"; }
    bench throughput --input "$G5_INPUT" --result "$res/pool_$t.json" --out-dir "$scr/$t" --procs "${E_PROCS:-16}" --threads "${E_THREADS:-16}" --events-per-proc "${E_POOL_EVENTS:-64}" \
        --same-events --seed 3001 $opts "${x[@]}" > "$res/pool_$t.log" 2>&1
    (cd "$scr/$t" && grep -H "G5_WINDOW\|G5_NULLFIELD\|G5_SLAB_WALK [gn].*tracks\|G5_ELECTRON_MANAGER\|G5_ZERO_FIELD\|G5_CONSTANT_FIELD mode\|G5_ALLOCATOR\|G5_DDSIM_DONE" w*/log.txt) | cut -c1-300 > "$res/logs_$t.txt"
    # Every pool is complete and has the same options as the first one, but for what its arm adds. Else the job ends here: its time
    # would not be comparable.
    python3 -c 'import json,sys; sys.exit(not json.load(open(sys.argv[1]))["pool"]["all_ok"])' "$res/pool_$t.json" || { stamp "pool $t failed"; exit 1; }
    tested="E_TESTED_$a"; [ "$a" = ref ] && tested=nothing || tested="${!tested}"
    python3 "$here/bench/gate/same_options.py" "$res/logs_1_ref.txt" "$res/logs_$t.txt" --tested $tested > "$res/options_$t.txt" 2>&1 \
        || { tail -1 "$res/options_$t.txt"; stamp "pool $t: NOT COMPARABLE"; exit 1; }
    tail -1 "$res/options_$t.txt"
    [ "$a" = ref ] || { m="E_MARK_$a"; while read -r mark; do
        on="$(workers_with "$mark" "$res/logs_$t.txt")" off="$(workers_with "$mark" "$res/logs_1_ref.txt")"
        [ "$on $off" = "${E_PROCS:-16} 0" ] || { stamp "pool $t: '$mark' in $on workers, in $off of the first pool"; exit 1; }
    done <<< "${!m:?}"; }
    stamp "$t $(python3 -c 'import json,sys; p=json.load(open(sys.argv[1]))["pool"]; print("ok=%s node_ms=%.2f cpu_s=%.3f" % (p["all_ok"], p["node_ms_per_event_steady"], p["cpu_s_per_event_loop"]))' "$res/pool_$t.json")"
done
stamp "job done"
