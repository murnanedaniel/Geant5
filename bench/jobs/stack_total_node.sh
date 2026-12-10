#!/usr/bin/env bash
# One node: several accepted changes together against the official configuration, for the next total of the hill climb.
#   stack_total_node.sh <result dir> identity <events> <seed> <hepmc file> [...]
#   stack_total_node.sh <result dir> timing
# Two sides at 16 processes x 16 threads:
#   ref  the build in T_REF_TAR / T_REF_MT_TAR with the options T_REF
#   all  the build in T_ALL_TAR / T_ALL_MT_TAR with the options T_REF and T_ALL
# identity: every file with <events> events on both sides, on the DD4hep with a seed per event, and the fingerprints of all
#   collections compared (bench/gate/bitwise.py). A seed of 0 takes the number in the file name x 100 + 1.
# timing: pools of T_POOL_EVENTS events per process (default 1,024) in the order T_ORDER (default "ref all"), the same events in all.
# After every pool: all workers ended well, the libraries are those of the side, and against the last pool of the other side the options that
# differ are exactly T_TESTED (bench/gate/same_options.py). The job ends at the first pool that fails a check.
# Event files are written to G5_SCRATCH, which should be in /tmp, and removed after each pool.
res="${1:?result dir}"; mode="${2:?identity or timing}"; shift 2; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res" "${G5_SCRATCH:?}"
source "$here/bench/jobs/node_setup.sh"
: "${G5_PLUGIN_PATH:?}" "${T_REF_TAR:?}" "${T_ALL_TAR:?}" "${T_REF?}" "${T_ALL:?}" "${T_TESTED:?}"
scr="$(mktemp -d "$G5_SCRATCH/total.XXXXXX")"; trap 'rm -rf "$scr"' EXIT; mkdir -p /tmp/g5install
procs="${T_PROCS:-16}" thr="${T_THREADS:-16}"
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
tars=("$T_REF_TAR" "$T_ALL_TAR"); [ "$mode" = identity ] && tars+=("${T_REF_MT_TAR:?}" "${T_ALL_MT_TAR:?}")
for t in "${tars[@]}"; do
    for d in $(tar -tf "$t" | cut -d/ -f1 | sort -u); do [ -d "/tmp/g5install/$d" ] || tar -xf "$t" -C /tmp/g5install "$d" || exit 1; done
done
ref_build="$(tar -tf "$T_REF_TAR" | cut -d/ -f1 | sort -u | sed -n 's/-g4$//p')"; all_build="$(tar -tf "$T_ALL_TAR" | cut -d/ -f1 | sort -u | sed -n 's/-g4$//p')"
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; sha256sum "$G5_PLUGIN_PATH"/*.so "${tars[@]}" "${G5_INPUT:?}"
  echo "ref: $ref_build $T_REF"; echo "all: $all_build $T_REF $T_ALL"; } > "$res/code_$(hostname).txt"
stop() { stamp "STOPPED: $*"; exit 1; }
last_ref="" last_all=""

pool() {  # pool <tag> <ref|all> <DD4hep suffix> <bench.py arguments>
    local tag="$1" side="$2" b opts preload; b="$ref_build"; [ "$side" = all ] && b="$all_build"; local dd="/tmp/g5install/$b-dd4hep$3"; shift 3
    read -r -a opts <<< "$T_REF$([ "$side" = all ] && echo " $T_ALL")"
    stamp "pool $tag: $side, $procs x $thr, options: ${opts[*]}"
    preload="$(ls /tmp/g5install/$b-g4/lib/libG4*.so | paste -sd:):$tbb"   # only for the simulation
    G5_G4_PREFIX="/tmp/g5install/$b-g4" G5_DD4HEP_PREFIX="$dd" G5_PRELOAD="$preload" bench throughput --result "$res/pool_$tag.json" \
        --out-dir "$scr/$tag" --procs "$procs" --threads "$thr" "${opts[@]}" "$@" --label "stacked run $tag" > "$res/pool_$tag.log" 2>&1
    mkdir -p "$res/workers_$tag"; for d in "$scr/$tag"/w*/; do cp "$d/bench.json" "$res/workers_$tag/$(basename "$d").json"; done   # times of every event
    (cd "$scr/$tag" && grep -HE "G5_(WINDOW|NULLFIELD|SLAB_WALK [gn].*tracks|ELECTRON_MANAGER|ZERO_FIELD|CONSTANT_FIELD mode|LIBS|DDSIM_DONE)" w*/log.txt) | cut -c1-300 > "$res/logs_$tag.txt"
    python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["pool"]["all_ok"] is not True)' "$res/pool_$tag.json" \
        || { tail -qn 3 "$scr/$tag"/w*/log.txt | head -40; stop "pool $tag failed"; }
    [ "$(grep -c "G5_LIBS geant4=/tmp/g5install/$b-g4/lib dd4hep=$dd/lib" "$res/logs_$tag.txt")" = "$procs" ] || stop "pool $tag: not the libraries of $b"
    local other="$last_ref"; [ "$side" = ref ] && other="$last_all"
    if [ -n "$other" ]; then
        python3 "$here/bench/gate/same_options.py" "$res/logs_$other.txt" "$res/logs_$tag.txt" --tested $T_TESTED > "$res/options_$tag.txt" 2>&1 \
            || { tail -1 "$res/options_$tag.txt"; stop "pools $other and $tag are not comparable"; }
        tail -1 "$res/options_$tag.txt"
    fi
    [ "$side" = ref ] && last_ref="$tag" || last_all="$tag"
}
digest() {  # digest <tag>
    inimage bash -c 'set -o pipefail; ls "$0"/*/edm4hep.root | xargs -P 16 -I{} sh -c "python3 $1/bitwise.py fingerprint {} -o {}.fp.json > /dev/null" \
        && python3 $1/bitwise.py merge "$0"/*/edm4hep.root.fp.json -o "$2"' "$scr/$1" "$here/bench/gate" "$scr/fp_$1.json" && [ -s "$scr/fp_$1.json" ] || stop "pool $1: no fingerprint"
    gzip -c "$scr/fp_$1.json" > "$res/fp_$1.json.gz"; rm -f "$scr/$1"/*/edm4hep.root
}

case "$mode" in
identity)
    n="${1:?events}" seed0="${2:?seed}"; shift 2; bad=0; [ $# -gt 0 ] && [ $((n % procs)) = 0 ] || { echo "no files, or events not a multiple of the processes"; exit 2; }
    for f in "$@"; do
        k="$(basename "$f")"; k="${k%%.*}"; ln -sf "$f" "$scr/$k.hepmc3"; seed="$seed0"; [ "$seed" != 0 ] || seed=$((k * 100 + 1)); last_ref="" last_all=""
        sha256sum "$f" >> "$res/code_$(hostname).txt"
        for side in ref all; do
            pool "${k}_$side" "$side" mt --input "$scr/$k.hepmc3" --events-per-proc $((n / procs)) --seed "$seed" --keep-output; digest "${k}_$side"
        done
        inimage python3 "$here/bench/gate/bitwise.py" compare "$scr/fp_${k}_ref.json" "$scr/fp_${k}_all.json" --json "$res/bitwise_$k.json" > "$res/bitwise_$k.txt" 2>&1 || bad=1
        python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print("events", d["events_compared"], "differing", d["events_differing"], "collections", d["collections_compared"]); sys.exit(d["events_compared"] != int(sys.argv[2]) or d["identical"] is not True)' \
            "$res/bitwise_$k.json" "$n" || bad=1
        stamp "$k: $(tail -1 "$res/bitwise_$k.txt")"
    done
    stamp "node done, $([ $bad = 0 ] && echo "all identical" || echo "NOT IDENTICAL OR INCOMPLETE")"; exit $bad ;;
timing)
    i=0
    for side in ${T_ORDER:-ref all}; do
        i=$((i + 1)); pool "${i}_$side" "$side" "" --input "$G5_INPUT" --events-per-proc "${T_POOL_EVENTS:-1024}" --same-events --seed 3001
        python3 "$here/bench/jobs/stack_total_summary.py" "$res/pool_${i}_$side.json"
    done
    stamp "node done" ;;
*) echo "unknown mode $mode"; exit 2 ;;
esac
