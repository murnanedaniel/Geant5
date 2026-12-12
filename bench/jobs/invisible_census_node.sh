#!/usr/bin/env bash
# One node: the oracle census of invisible subtrees (docs/benchmarks/invisible_subtrees.md), with the official build and options.
#   invisible_census_node.sh <result dir>
# Two pools of the same S_EVENTS events with a seed per event: official, and official with --invisible-census. The census must not
# change the events: the two are compared bit for bit. The plugin is kept in <result dir>/plugin. Event files stay on the node.
set -uo pipefail
res="${1:?result dir}"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; [ ! -e "$res/code.txt" ] || { echo "$res is used"; exit 2; }
mkdir -p "$res" "${G5_SCRATCH:?}"; res="$(cd "$res" && pwd)"
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS; export G5_REPO_DIR="$here"; source "$here/bench/jobs/node_setup.sh"; [ -z "${S_G4DATA:-}" ] || export G5_G4DATA="$S_G4DATA"
I="${S_INSTALL:-/tmp/g5install}"; mkdir -p "$I"; scr="$(mktemp -d "$G5_SCRATCH/invis.XXXXXX")"; trap 'rm -rf "${scr:?}"' EXIT
procs="${S_PROCS:-16}" thr="${S_THREADS:-16}"; stop() { stamp "STOPPED: $*"; exit 1; }
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
official=(--slab-walk both --steering-arg=--electron-manager --steering-arg=lean --steering-arg=--zero-field --steering-arg=on
          --late-limit 25.5 --readout-window 25 --steering-arg=--late-finish --steering-arg=hit
          --steering-arg=--constant-field --steering-arg=on --steering-arg=--ui "--steering-arg=/run/eventModulo~1"
          --steering-arg=--em-settings --steering-arg=deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3)
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; hostname; } > "$res/code.txt"

name() { tar -tf "$1" | cut -d/ -f1 | sort -u | sed -n 's/-g4$//p'; }
pool() { # pool <tag> <events per process> <options>
    local t="$1" n="$2" pre; shift 2
    pre="$(ls "$I/$b-g4"/lib/libG4*.so | paste -sd:):$tbb"; stamp "pool $t: $procs x $thr, $n events per process, $*"
    ( export G5_G4_PREFIX="$I/$b-g4" G5_DD4HEP_PREFIX="$I/$b-dd4hepmt" G5_PLUGIN_PATH="$res/plugin" G5_PRELOAD="$pre"
      inimage python3 "$here/bench/bench.py" throughput --result "$res/pool_$t.json" --out-dir "$scr/$t" --procs "$procs" --threads "$thr" \
          --events-per-proc "$n" --pin compact "$@" --label "invisible census $t" ) > "$res/pool_$t.log" 2>&1
    (cd "$scr/$t" && grep -HE "G5_(WINDOW|READOUT|SLAB_WALK [gn].*tracks|ELECTRON_MANAGER|ZERO_FIELD|CONSTANT_FIELD|LIBS|DDSIM_DONE|EM_DROP)" w*/log.txt) | cut -c1-400 > "$res/logs_$t.txt"
    python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["pool"]["all_ok"] is not True)' "$res/pool_$t.json" || { tail -qn 3 "$scr/$t"/w*/log.txt | head -20; tail -n 300 "$scr/$t"/w000/log.txt > "$res/fail_$t.log"; stop "pool $t failed"; }
    [ "$(grep -c "G5_LIBS geant4=$I/$b-g4/lib dd4hep=$I/$b-dd4hepmt/lib" "$res/logs_$t.txt")" = "$procs" ] || stop "pool $t: other libraries"
    [ "$(grep -c "G5_DDSIM_DONE" "$res/logs_$t.txt")" = "$procs" ] || stop "pool $t: a worker did not finish"
    stamp "$t $(python3 -c 'import json,sys
p=json.load(open(sys.argv[1]))["pool"]
print("node_ms=%.2f loop=%.2f cpu_s=%.3f events=%s" % (3.6e6/p["events_per_node_hour_outer"], p["node_ms_per_event_steady"], p["cpu_s_per_event_loop"], p["total_events"]))' "$res/pool_$t.json")"
}
fingerprint() {
    inimage bash -c 'set -o pipefail; ls "$0"/*/edm4hep.root | xargs -P 16 -I{} sh -c "python3 $1/bitwise.py fingerprint {} -o {}.fp.json > /dev/null" \
        && python3 $1/bitwise.py merge "$0"/*/edm4hep.root.fp.json -o "$2"' "$scr/$1" "$here/bench/gate" "$scr/fp_$1.json" && [ -s "$scr/fp_$1.json" ] || stop "no fingerprint of $1"
    gzip -c "$scr/fp_$1.json" > "$res/fp_$1.json.gz"; rm -f "${scr:?}/$1"/w*/edm4hep.root
}
same() { # same <tag> <tag> <events>
    inimage python3 "$here/bench/gate/bitwise.py" compare "$scr/fp_$1.json" "$scr/fp_$2.json" --json "$res/bitwise_$1_$2.json" > "$res/bitwise_$1_$2.txt" 2>&1
    stamp "$1 against $2: $(tail -1 "$res/bitwise_$1_$2.txt")"
    python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); sys.exit(not (d["identical"] is True and d["events_compared"] == int(sys.argv[2]) and d["duplicate_entries"] == [0, 0] and not d["events_differing"] and not d["events_only_in_reference"] and not d["events_only_in_candidate"]))' \
        "$res/bitwise_$1_$2.json" "$3" || { stamp "$1 and $2 are NOT identical"; bad=1; }
}

b="$(name "${S_TAR:?}")"; sha256sum "$S_TAR" "${S_MT_TAR:?}" "${S_PROFILE:?}" "${G5_INPUT:?}" > "$res/inputs.sha256"; bad=0
events="${S_EVENTS:-256}" n=$((${S_EVENTS:-256} / procs))
B="${S_BUILD:-/tmp/g5build}"; [ ! -e "$B/bo-pgo2-plugin" ] || stop "$B/bo-pgo2-plugin is left from an earlier run"
mkdir -p "$B" && tar -xf "$S_PROFILE" -C "$B" --wildcards 'bo-pgo2-plugin/*' || stop "profile"
( export G5_CXX_FLAGS="-march=x86-64 -mtune=generic -fno-semantic-interposition -fvisibility-inlines-hidden -fno-plt -fprofile-use -fprofile-correction -Wmissing-profile -Wno-error=coverage-mismatch" \
      G5_LD_FLAGS="-Wl,-Bsymbolic-functions" G5_CMAKE_EXTRA="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON" G5_PLUGIN_BUILD_DIR="$B/bo-pgo2-plugin"
  inimage "$here/bench/plugin/build.sh" "$res/plugin" ) > "$res/build_plugin.log" 2>&1 || stop "plugin"
stamp "plugin built, mismatch warnings: $(grep -c "coverage-mismatch\]" "$res/build_plugin.log")"
tar -xf "$S_TAR" -C "$I" && tar -xf "$S_MT_TAR" -C "$I" || stop "unpacking"
common=(--input "$G5_INPUT" --seed 118701 --keep-output)
dump=(); [ -z "${S_DUMP:-}" ] || dump=(--steering-arg=--invisible-census-dump)
pool official "$n" "${common[@]}" "${official[@]}"; fingerprint official
pool census "$n" "${common[@]}" "${official[@]}" "--steering-arg=--invisible-census" "--steering-arg=$scr/census_out" "${dump[@]}"; fingerprint census; same official census "$events"
mkdir -p "$res/census" && cp "$scr/census_out"/invisible_*.json "$res/census/" || stop "no census files"
grep -h "G5_SENSITIVE_DISTANCE" "$scr/census"/w*/log.txt | sort | uniq -c > "$res/sensitive_distance.txt"
python3 "$here/bench/gate/invisible_bound.py" "$res" --json "$res/bound.json" > "$res/bound.txt" 2>&1 || stop "bound: $(tail -1 "$res/bound.txt")"
cat "$res/bound.txt"
py="${S_PYTHON:-/global/common/software/nersc/pe/conda-envs/26.11.0/python-3.13/nersc-python/bin/python}"
"$py" "$here/bench/gate/invisible_cells.py" "$res" --json "$res/cells.json" > "$res/cells.txt" 2>&1 || stop "cells: $(tail -1 "$res/cells.txt")"
cat "$res/cells.txt"
if [ -n "${S_DUMP:-}" ]; then
    other=(); if [ -n "${S_OTHER_INPUT:-}" ]; then
        pool other "${S_OTHER_EVENTS:-2}" --input "$S_OTHER_INPUT" --seed "${S_OTHER_SEED:-118601}" "${official[@]}" "--steering-arg=--invisible-census" \
            "--steering-arg=$scr/other_out" "${dump[@]}"
        other=(--test-other "$scr/other_out")
    fi
    du -sh "$scr/census_out" "$scr"/other_out 2>/dev/null
    if [ -n "${S_FREEZE:-}" ]; then
        "$py" -u "$here/bench/gate/invisible_freeze.py" --records "$scr/census_out" --out "$res/freeze" --limits "${S_FREEZE_LIMITS:-1e-4,3e-4}" > "$res/freeze.txt" 2>&1 || { tail -20 "$res/freeze.txt"; stop "freeze"; }
        cat "$res/freeze.txt"
    else
    "$py" -u "$here/bench/gate/invisible_model.py" --train "$scr/census_out" "${other[@]}" --out "$res/model" > "$res/model.txt" 2>&1 || { tail -20 "$res/model.txt"; stop "model"; }
    cat "$res/model.txt"
    fi
fi
stamp "done, $([ $bad = 0 ] && echo "nothing differs" || echo "NOT IDENTICAL")"; exit $bad
