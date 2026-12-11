#!/usr/bin/env bash
# One node: the drop of docs/decisions/0012-dropped-electrons.md with the official build, before it is switched on.
#   drop_switch_node.sh <result dir> identity
# identity: three runs of the same S_EVENTS events with the drop and a seed per event, then two comparisons event by event.
#   gate    the code (S_GATE_REPO), plugin (S_GATE_PLUGIN) and build (S_GATE_TAR, S_GATE_MT_TAR) of the final gate, with its options
#   new     this code, the official build (S_TAR, S_MT_TAR), the plugin built here with the stored profile (S_PROFILE), and the constant field
#   single  the same, with events handed out one at a time (/run/eventModulo 1)
# The plugin is kept in <result dir>/plugin. Event files stay on the node.
set -uo pipefail
res="${1:?result dir}" step="${2:?identity}"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res" "${G5_SCRATCH:?}"; res="$(cd "$res" && pwd)"
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS; export G5_REPO_DIR="$here"; source "$here/bench/jobs/node_setup.sh"; [ -z "${S_G4DATA:-}" ] || export G5_G4DATA="$S_G4DATA"
I="${S_INSTALL:-/tmp/g5install}"; mkdir -p "$I"; scr="$(mktemp -d "$G5_SCRATCH/switch.XXXXXX")"; trap 'rm -rf "${scr:?}"' EXIT
procs="${S_PROCS:-16}" thr="${S_THREADS:-16}"; stop() { stamp "STOPPED: $*"; exit 1; }
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
official=(--slab-walk both --steering-arg=--electron-manager --steering-arg=lean --steering-arg=--zero-field --steering-arg=on
          --late-limit 25.5 --readout-window 25 --steering-arg=--late-finish --steering-arg=hit)
constant=(--steering-arg=--constant-field --steering-arg=on) single=(--steering-arg=--ui "--steering-arg=/run/eventModulo~1")
drop=(--steering-arg=--em-settings --steering-arg=deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3)
limits='G5_EM_DROP any_MeV=0,0,0,0 deep_MeV=0.3,0.3,0.3,0.3 factor=1 on=1'
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; hostname; } > "$res/code.txt"

unpack() { tar -xf "$1" -C "$I" || stop "unpacking $1"; }
name() { tar -tf "$1" | cut -d/ -f1 | sort -u | sed -n 's/-g4$//p'; }
pool() { # pool <tag> <repository> <build> <DD4hep suffix> <plugin> <constant yes|no> <drop yes|no> <events per process> <options>
    local t="$1" repo="$2" b="$3" dd="$4" plug="$5" con="$6" dropped="$7" n="$8" pre; shift 8
    pre="$(ls "$I/$b-g4"/lib/libG4*.so | paste -sd:):$tbb"; stamp "pool $t: $procs x $thr, $n events per process, $*"
    ( export G5_G4_PREFIX="$I/$b-g4" G5_DD4HEP_PREFIX="$I/$b-dd4hep$dd" G5_PLUGIN_PATH="$plug" G5_PRELOAD="$pre" G5_REPO_DIR="$repo"
      "$repo/stack/run_in_image.sh" python3 "$repo/bench/bench.py" throughput --result "$res/pool_$t.json" --out-dir "$scr/$t" --procs "$procs" --threads "$thr" \
          --events-per-proc "$n" --pin compact "$@" --label "drop switch $t" ) > "$res/pool_$t.log" 2>&1
    (cd "$scr/$t" && grep -HE "G5_(WINDOW|READOUT|NULLFIELD|SLAB_WALK [gn].*tracks|ELECTRON_MANAGER|ZERO_FIELD|CONSTANT_FIELD|LIBS|DDSIM_DONE|EM_DROP|EM_SETTINGS stopped)" w*/log.txt) | cut -c1-300 > "$res/logs_$t.txt"
    python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["pool"]["all_ok"] is not True)' "$res/pool_$t.json" || { tail -qn 3 "$scr/$t"/w*/log.txt | head -20; stop "pool $t failed"; }
    [ "$(grep -c "G5_LIBS geant4=$I/$b-g4/lib dd4hep=$I/$b-dd4hep$dd/lib" "$res/logs_$t.txt")" = "$procs" ] || stop "pool $t: other libraries"
    python3 "$here/bench/gate/window_arms.py" arm "$res/logs_$t.txt" --exact yes --window yes --rule hit --constant "$con" --workers "$procs" > "$res/arm_$t.txt" 2>&1 || stop "pool $t: $(tail -1 "$res/arm_$t.txt")"
    local on; on="$(grep -cE "G5_EM_SETTINGS stopped_when_made=[1-9]" "$res/logs_$t.txt")"
    if [ "$dropped" = yes ]; then [ "$on" = "$procs" ] && [ "$(grep -cF "$limits" "$res/logs_$t.txt")" = "$procs" ] || stop "pool $t: the drop was not on with its limits in every process"
    else [ "$on" = 0 ] && ! grep -q "G5_EM_" "$res/logs_$t.txt" || stop "pool $t: the drop was on"; fi
    mkdir -p "$res/workers_$t"; for d in "$scr/$t"/w*/; do cp "$d/bench.json" "$res/workers_$t/$(basename "$d").json" || stop "pool $t: no bench.json"; done
    local batch=default; [[ " $* " == *eventModulo* ]] && batch=1
    [ -n "${S_DRY:-}" ] || python3 "${S_BATCHES:-$here/bench/gate/event_batches.py}" $batch "$res/workers_$t"/*.json > "$res/batches_$t.txt" 2>&1 || stop "pool $t: $(tail -1 "$res/batches_$t.txt")"
    stamp "$t $(python3 -c 'import json,sys
d=json.load(open(sys.argv[1])); p=d["pool"]
print("node_ms=%.2f loop=%.2f cpu_s=%.3f rss_gb=%.1f" % (3.6e6/p["events_per_node_hour_outer"], p["node_ms_per_event_steady"], p["cpu_s_per_event_loop"], p["peak_sum_worker_rss_gb"]))' "$res/pool_$t.json") dropped=$(grep -oE "stopped_when_made=[0-9]+" "$res/logs_$t.txt" | cut -d= -f2 | paste -sd+ | bc)"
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

new="$(name "${S_TAR:?}")"; sha256sum "$S_TAR" "${G5_INPUT:?}" > "$res/inputs.sha256"; bad=0
case "$step" in
identity)
    events="${S_EVENTS:-1024}" n=$((${S_EVENTS:-1024} / procs)); gate="$(name "${S_GATE_TAR:?}")"
    sha256sum "$S_GATE_TAR" "${S_GATE_MT_TAR:?}" "${S_MT_TAR:?}" "${S_PROFILE:?}" "${S_GATE_PLUGIN:?}/libGeant5Bench.so" >> "$res/inputs.sha256"
    git -C "${S_GATE_REPO:?}" rev-parse HEAD > "$res/gate_code.txt"; [ -z "$(git -C "$S_GATE_REPO" status --porcelain)" ] || stop "the gate code is not clean"
    # The plugin with the flags and the profile of the official one (bench/jobs/retrain_node.sh).
    B="${S_BUILD:-/tmp/g5build}"; [ ! -e "$B/bo-pgo2-plugin" ] || stop "$B/bo-pgo2-plugin is left from an earlier run"
    mkdir -p "$B" && tar -xf "$S_PROFILE" -C "$B" --wildcards 'bo-pgo2-plugin/*' || stop "profile"
    ( export G5_CXX_FLAGS="-march=x86-64 -mtune=generic -fno-semantic-interposition -fvisibility-inlines-hidden -fno-plt -fprofile-use -fprofile-correction -Wmissing-profile -Wno-error=coverage-mismatch" \
          G5_LD_FLAGS="-Wl,-Bsymbolic-functions" G5_CMAKE_EXTRA="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON" G5_PLUGIN_BUILD_DIR="$B/bo-pgo2-plugin"
      inimage "$here/bench/plugin/build.sh" "$res/plugin" ) > "$res/build_plugin.log" 2>&1 || stop "plugin"
    stamp "plugin built, files without a profile: $(grep -o "[^/ ]*\.gcda[^ ]* profile count data file not found" "$res/build_plugin.log" | sort -u | wc -l), mismatch warnings: $(grep -c "coverage-mismatch\]" "$res/build_plugin.log")"
    unpack "$S_GATE_TAR"; unpack "$S_GATE_MT_TAR"; unpack "$S_TAR"; unpack "$S_MT_TAR"
    common=(--input "$G5_INPUT" --seed 118701 --keep-output)
    pool gate "$S_GATE_REPO" "$gate" mt "$S_GATE_PLUGIN" no yes "$n" "${common[@]}" "${official[@]}" "${drop[@]}"; fingerprint gate
    pool new "$here" "$new" mt "$res/plugin" yes yes "$n" "${common[@]}" "${official[@]}" "${constant[@]}" "${drop[@]}"; fingerprint new; same gate new "$events"
    pool single "$here" "$new" mt "$res/plugin" yes yes "$n" "${common[@]}" "${official[@]}" "${constant[@]}" "${single[@]}" "${drop[@]}"; fingerprint single; same gate single "$events"
    ;;
*) stop "unknown step $step" ;;
esac
stamp "$step done, $([ $bad = 0 ] && echo "nothing differs" || echo "NOT IDENTICAL")"; exit $bad
