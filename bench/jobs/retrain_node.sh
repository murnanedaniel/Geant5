#!/usr/bin/env bash
# One node: a compiler profile trained on the options of decision 0011, the constant field, and longer runs (docs/benchmarks/retrained_profile.md).
#   retrain_node.sh <result dir> <step> [<step> ...]     steps, in this order: build, identity, layouts, screen, killed, pools
# All arms have the exact options, the late limit and the readout window, and run as 16 processes x 16 threads, pinned:
#   base      the build in T_TAR, the plugin as it was built so far (image flags, no profile)
#   constant  the same, with --constant-field on
#   library   Geant4, DD4hep and the detector plugin with the new profile, the old plugin
#   profile   the same, and the benchmark plugin with the flags of Geant4 and its own profile
#   both      the same, with --constant-field on: the official configuration
#   single    the same, and Geant4 hands out one event at a time (/run/eventModulo 1) in place of batches (docs/benchmarks/single_events.md)
# T_EXTRA: more options (words) for the training run and all arms, such as a setting that became official after this script was written.
#   Every worker then has to print the pattern T_EXTRA_MARK.
# build: instrumented build, training run on B_INPUT, final build. Writes T_NEW_TAR, T_NEW_MT_TAR (DD4hep with a seed per event) and
#   T_PLUGINS (plain/ and profile/). It stops if one of them exists.
#   It needs a node without build directories of an earlier run.
# identity: I_ARMS on I_EVENTS events of I_INPUT (seed per event) at 16 x 16, and base against both in one-thread processes with the
#   libraries that are timed (not with I_ONE_THREAD=0). The first difference stops the job.
# screen: pools of S_EVENTS events per process in the order S_ORDER.
# killed: one process is killed in the middle of its run, to see what can be read from its file.
# layouts: the arm I_LAYOUT_ARM on I_EVENTS events of I_INPUT (seed per event) in each layout of I_LAYOUTS (<processes>x<threads>), against the first.
#   Every worker has the same seed. The event seed comes from the index of an event in the input of its process, so two layouts that cut the input
#   differently share the seed only for some events; bench/gate/by_event_number.py compares these (with 1,024 events: 256 for 64 x 4, 128 for 128 x 2).
# pools: the long pools. P_ORDER has <arm>:<events per process>[:<processes>x<threads>], 16x16 if no layout is given. P_INPUT has at least that
#   many events (bench/repeat_events.py). With fewer than 1,024 events per process the processes start at staggered points of the first 1,024
#   events (--rotate-events 1024), so that every layout runs each of them equally often.
# Event files stay in G5_SCRATCH on the node and are removed pool by pool. /tmp of a node is memory, so they count against its 503 GiB:
#   a long pool is refused if its files, its processes and 25 GiB for the system would need more than 400 GiB. A process of 16 threads needs P_RSS_GB,
#   one with fewer threads 1.5 GiB and 0.25 per thread (docs/benchmarks/sequential_build.md). P_OUT works only for 16 x 16.
#   P_OUT: a directory on a file system that is not memory. The job makes a new folder of its own there for the files of the long pools, and
#   writing there is part of the time. The files of a pool are removed in the same job, and only after the event counts, the summaries and the
#   read check (bench/gate/readable_events.py). If anything fails they stay, and P_OUT/left_behind.txt names the folder.
res="${1:?result dir}"; shift; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res" "${G5_SCRATCH:?}"
source "$here/bench/jobs/node_setup.sh"
: "${T_TAR:?}" "${T_MT_TAR:?}" "${T_NEW_TAR:?}" "${T_NEW_MT_TAR:?}" "${T_PLUGINS:?}" "${G5_INPUT:?}"
I=/tmp/g5install S=/tmp/g5src B=/tmp/g5build NEW="${T_NEW_NAME:-bo-pgo2}"; mkdir -p $I $S $B   # T_NEW_NAME: the folder names inside T_NEW_TAR
scr="$(mktemp -d "$G5_SCRATCH/retrain.XXXXXX")"; trap 'rm -rf "${scr:?}"' EXIT
evt="$scr"   # where the pools write; never removed as a whole, unlike $scr
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
stop() { stamp "STOPPED: $*"; exit 1; }
commit="$(git -C "$here" rev-parse HEAD)"
{ echo "$commit"; git -C "$here" status --short; df -h /tmp /dev/shm; free -g; } > "$res/code_$(hostname).txt"
today=(--slab-walk both --steering-arg=--electron-manager --steering-arg=lean --steering-arg=--zero-field --steering-arg=on
       --late-limit 25.5 --readout-window 25 --steering-arg=--late-finish --steering-arg=hit)
constant=(--steering-arg=--constant-field --steering-arg=on)
if [ -n "${T_EXTRA:-}" ]; then read -r -a extra <<< "$T_EXTRA"; today+=("${extra[@]}"); : "${T_EXTRA_MARK:?a pattern that every worker prints with T_EXTRA}"; fi
extra_on() { # extra_on <tag> <workers>
    [ -z "${T_EXTRA:-}" ] || [ "$(grep -lE -- "$T_EXTRA_MARK" "$evt/$1"/w*/log.txt | wc -l)" = "$2" ] || stop "pool $1: not every worker printed '$T_EXTRA_MARK'"
}
OLD="$(tar -tf "$T_TAR" | cut -d/ -f1 | sort -u | sed -n 's/-g4$//p')"

common="-march=x86-64 -mtune=generic -fno-semantic-interposition -fvisibility-inlines-hidden -fno-plt"   # as in buildopt_variants.sh
gen_flags="$common -fprofile-generate -fprofile-update=atomic"
use_flags="$common -fprofile-use -fprofile-correction -Wmissing-profile -Wno-error=coverage-mismatch"
lto="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON" ld="-Wl,-Bsymbolic-functions"
patches="$here/stack/patches"
dd_patches=("$patches"/dd4hep/{sd-collection-id-cache,truth-handler-path-compression,sd-construction-by-name,truth-handler-track-arrays}.patch)

plugin() { # plugin <install dir> [<flags>]: without flags as it was built so far; against the Geant4 and DD4hep of the image
    ( unset G5_G4_PREFIX G5_DD4HEP_PREFIX G5_PRELOAD G5_PLUGIN_PATH G5_CXX_FLAGS G5_LD_FLAGS G5_CMAKE_EXTRA G5_PLUGIN_BUILD_DIR
      [ -z "${2:-}" ] || export G5_CXX_FLAGS="$2" G5_LD_FLAGS="$ld" G5_CMAKE_EXTRA="$lto" G5_PLUGIN_BUILD_DIR=$B/$NEW-plugin
      mkdir -p "$1"; inimage "$here/bench/plugin/build.sh" "$1" ) && echo "$commit" > "$1/commit.txt"
}
dd4hep() { # dd4hep <Geant4 prefix> <install prefix> <patches>: always in the same source and build directories
    local g="$1" to="$2"; shift 2; rm -rf /tmp/g5src/bo-pgo2-dd4hep
    "$here/stack/patch_source.sh" "${G5_SOURCES:?}/DD4hep" $S/$NEW-dd4hep "$@" || return 1
    G5_G4_PREFIX="$g" G5_DD4HEP_PATCHES=0 inimage "$here/stack/build_dd4hep.sh" $S/$NEW-dd4hep $B/$NEW-dd4hep "$to" || return 1
    # The detector plugin once more, because build_dd4hep.sh gives it no flags. It builds the geometry and has no work in the event loop.
    G5_G4_PREFIX="$g" G5_DD4HEP_PREFIX="$to" inimage bash -c 'CMAKE_PREFIX_PATH="$0:${CMAKE_PREFIX_PATH:-}" cmake -S /opt/odd -B "$1/odd-flags" -G Ninja \
        -DCMAKE_INSTALL_PREFIX="$0/odd" -DCMAKE_BUILD_TYPE=Release "-DCMAKE_CXX_FLAGS=$G5_CXX_FLAGS" "-DCMAKE_SHARED_LINKER_FLAGS=$G5_LD_FLAGS" "-DCMAKE_MODULE_LINKER_FLAGS=$G5_LD_FLAGS" \
        && cmake --build "$1/odd-flags" -j 64 && cmake --install "$1/odd-flags" > /dev/null' "$to" $B/$NEW-dd4hep
}
step_build() {
    local t0=$SECONDS p store; store="$(dirname "$T_NEW_TAR")"; mkdir -p "$T_PLUGINS" "$store"
    # Never a stored build: nothing here could tell whether it comes from the sources, options and events of now.
    for p in "$T_NEW_TAR" "$T_NEW_MT_TAR" "$T_PLUGINS/plain" "$T_PLUGINS/profile"; do [ ! -e "$p" ] || stop "$p exists: a build needs new paths for T_NEW_TAR, T_NEW_MT_TAR and T_PLUGINS"; done
    plugin "$T_PLUGINS/plain" > "$res/build_plugin_plain.log" 2>&1 || stop "plugin"
    for p in $S/$NEW-g4 $B/$NEW-g4 $B/$NEW-dd4hep $B/$NEW-plugin $I/$NEW-g4 $I/${NEW}gen-g4; do [ ! -e "$p" ] || stop "$p is left from an earlier run"; done
    export G5_BUILD_JOBS=128 G5_LD_FLAGS="$ld" G5_CMAKE_EXTRA="$lto"; mkdir -p $S/$NEW-x
    tar -xzf "${G5_SOURCES:?}/geant4.tar.gz" -C $S/$NEW-x && "$here/stack/patch_source.sh" $S/$NEW-x/geant4-v11.3.2 $S/$NEW-g4 "$patches"/geant4/*.patch > "$res/patch.log" 2>&1 || stop "source"
    # 1. The instrumented build. Both builds use the same directories, because GCC finds the profile of an object by its path.
    export G5_CXX_FLAGS="$gen_flags"
    inimage "$here/stack/build_geant4.sh" $S/$NEW-g4 $B/$NEW-g4 $I/${NEW}gen-g4 > "$res/build_gen_g4.log" 2>&1 || stop "instrumented Geant4"
    dd4hep $I/${NEW}gen-g4 $I/${NEW}gen-dd4hep "${dd_patches[@]}" > "$res/build_gen_dd4hep.log" 2>&1 || stop "instrumented DD4hep"
    plugin $I/${NEW}gen-plugin "$gen_flags" > "$res/build_gen_plugin.log" 2>&1 || stop "instrumented plugin"
    stamp "instrumented build after $((SECONDS - t0)) s"
    (cd /tmp/g5build && find bo-pgo2-g4 bo-pgo2-dd4hep bo-pgo2-plugin -name '*.gcda' -delete) || stop "counts of the build itself"   # what the builds themselves ran
    # 2. The training run: the options of today with the constant field, two threads per process so that the code of threaded runs is
    #    covered, 512 events that are in no timing pool and no identity test of this job.
    ( unset G5_CXX_FLAGS G5_LD_FLAGS G5_CMAKE_EXTRA; export G5_G4_PREFIX=$I/${NEW}gen-g4 G5_DD4HEP_PREFIX=$I/${NEW}gen-dd4hep G5_PLUGIN_PATH=$I/${NEW}gen-plugin G5_PRELOAD="$tbb"
      bench throughput --input "${B_INPUT:?}" --result "$res/pool_train.json" --out-dir "$scr/train" --procs 128 --threads 2 --pin compact \
        --events-per-proc 4 --seed 5001 "${today[@]}" "${constant[@]}" --label "profile training" ) > "$res/pool_train.log" 2>&1
    keep_logs train; all_ok train || { tail -qn 3 "$scr"/train/w*/log.txt | head -40; stop "training run"; }
    [ "$(grep -c "G5_LIBS geant4=$I/${NEW}gen-g4/lib dd4hep=$I/${NEW}gen-dd4hep/lib" "$res/logs_train.txt")" = 128 ] || stop "the training run used other libraries"
    python3 "$here/bench/gate/window_arms.py" arm "$res/logs_train.txt" --exact yes --window yes --rule hit --constant yes --workers 128 || stop "options of the training run"
    extra_on train 128
    local pro="$store/profile-${SLURM_JOB_ID:-nojob}.tar"
    (cd /tmp/g5build && find . -name '*.gcda' | sed 's#^\./##' | grep "^$NEW-" | sort > "$res/profile_files.txt" && tar -cf "$pro" -T "$res/profile_files.txt") || stop "profile"
    sha256sum "$pro" > "$res/profile.sha256"
    stamp "trained after $((SECONDS - t0)) s, files with counts: $(for p in g4 dd4hep plugin; do echo -n "$p $(grep -c "^$NEW-$p/" "$res/profile_files.txt") "; done)"
    # 3. The final build in the same directories, empty but for the profile, with thread-local storage as in the official build.
    rm -rf /tmp/g5build/bo-pgo2-g4 /tmp/g5build/bo-pgo2-dd4hep /tmp/g5build/bo-pgo2-plugin && tar -xf "$pro" -C $B || stop "profile"
    export G5_CXX_FLAGS="$use_flags" G5_CMAKE_EXTRA="$lto -DGEANT4_BUILD_TLS_MODEL=initial-exec -DDD4HEP_IGNORE_GEANT4_TLS=True"
    inimage "$here/stack/build_geant4.sh" $S/$NEW-g4 $B/$NEW-g4 $I/$NEW-g4 > "$res/build_use_g4.log" 2>&1 || stop "Geant4"
    dd4hep $I/$NEW-g4 $I/$NEW-dd4hep "${dd_patches[@]}" > "$res/build_use_dd4hep.log" 2>&1 || stop "DD4hep"
    rm -rf /tmp/g5build/bo-pgo2-dd4hep && tar -xf "$pro" -C $B $NEW-dd4hep || stop "profile"
    dd4hep $I/$NEW-g4 $I/$NEW-dd4hepmt "$patches"/dd4hep/0001-event-seed-per-thread.patch "${dd_patches[@]}" > "$res/build_use_dd4hepmt.log" 2>&1 || stop "DD4hep with a seed per event"
    plugin "$scr/plugin" "$use_flags" > "$res/build_use_plugin.log" 2>&1 || stop "plugin with the profile"
    for p in g4 dd4hep dd4hepmt plugin; do
        stamp "$p: $(grep -o "[^ ]*\.gcda[^ ]* profile count data file not found" "$res/build_use_$p.log" | sort -u | wc -l) objects without a profile, $(grep -c "coverage-mismatch" "$res/build_use_$p.log") mismatch warnings"
    done
    ! grep -q "profile count data file not found" "$res/build_use_plugin.log" || stop "the plugin has objects without a profile"
    tar -cf "$T_NEW_TAR.part" -C $I $NEW-g4 $NEW-dd4hep && mv "$T_NEW_TAR.part" "$T_NEW_TAR" && tar -cf "$T_NEW_MT_TAR.part" -C $I $NEW-dd4hepmt && mv "$T_NEW_MT_TAR.part" "$T_NEW_MT_TAR" \
        && cp -r "$scr/plugin" "$T_PLUGINS/profile" || stop "storing the build"
    gzip -f "$res"/build_*.log "$res/profile_files.txt"; unset G5_CXX_FLAGS G5_LD_FLAGS G5_CMAKE_EXTRA G5_BUILD_JOBS
    rm -rf /tmp/g5build/bo-pgo2-g4 /tmp/g5build/bo-pgo2-dd4hep /tmp/g5build/bo-pgo2-plugin /tmp/g5src/bo-pgo2-x /tmp/g5src/bo-pgo2-g4 /tmp/g5install/bo-pgo2gen-g4 /tmp/g5install/bo-pgo2gen-dd4hep
    stamp "build done after $((SECONDS - t0)) s"
}

all_ok() { python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["pool"]["all_ok"] is not True)' "$res/pool_$1.json"; }
keep_logs() { (cd "$evt/$1" && grep -HE "G5_(WINDOW|READOUT|NULLFIELD|SLAB_WALK [gn].*tracks|ELECTRON_MANAGER|ZERO_FIELD|CONSTANT_FIELD|LIBS|DDSIM_DONE)" w*/log.txt) | cut -c1-300 > "$res/logs_$1.txt"; }
unpack() { local d; for d in $(tar -tf "$1" | cut -d/ -f1 | sort -u); do [ -d "$I/$d" ] || tar -xf "$1" -C $I "$d" || stop "unpacking $1"; done; }
arm() { # arm <name> [mt]: sets the build, the plugin and the options
    local b=$NEW p=profile; opts=("${today[@]}"); con=no
    case "$1" in base | constant) b="$OLD" p=plain ;; library) p=plain ;; profile | both | single) ;; *) stop "unknown arm $1" ;; esac
    case "$1" in constant | both | single) opts+=("${constant[@]}"); con=yes ;; esac
    batch=default; if [ "$1" = single ]; then opts+=(--steering-arg=--ui "--steering-arg=/run/eventModulo~1"); batch=1; fi
    export G5_G4_PREFIX="$I/$b-g4" G5_DD4HEP_PREFIX="$I/$b-dd4hep${2:-}" G5_PLUGIN_PATH="$T_PLUGINS/$p"
    preload="$(ls "$G5_G4_PREFIX"/lib/libG4*.so | paste -sd:):$tbb"   # only for the simulation
}
pool() { # pool <tag> <processes> <threads> <events per process> <input> <more options of bench.py>: the arm that was set last
    local t="$1" p="$2" th="$3" n="$4" in="$5" d; shift 5
    G5_PRELOAD="$preload" bench throughput --input "$in" --result "$res/pool_$t.json" --out-dir "$evt/$t" --procs "$p" --threads "$th" --events-per-proc "$n" --pin compact \
        "${opts[@]}" "$@" --label "retrained profile $t" > "$res/pool_$t.log" 2>&1   # it removes the event files, unless --keep-output is given
    keep_logs "$t"
    all_ok "$t" || { tail -qn 3 "$evt/$t"/w*/log.txt | head -40; stop "pool $t failed"; }
    [ "$(grep -c "G5_LIBS geant4=$G5_G4_PREFIX/lib dd4hep=$G5_DD4HEP_PREFIX/lib" "$res/logs_$t.txt")" = "$p" ] || stop "pool $t: other libraries"
    python3 "$here/bench/gate/window_arms.py" arm "$res/logs_$t.txt" --exact yes --window yes --rule hit --constant "$con" --workers "$p" > "$res/arm_$t.txt" 2>&1 || stop "pool $t: $(tail -1 "$res/arm_$t.txt")"
    extra_on "$t" "$p"
    mkdir -p "$res/workers_$t"; for d in "$evt/$t"/w*/; do cp "$d/bench.json" "$res/workers_$t/$(basename "$d").json" || stop "pool $t: no bench.json"; done
    # The batch check only labels a timing pool: the identity tests show what the events are, and a stopped pool costs more than an undecided label.
    # With single events asked, a pool the check can't place is reported "not decidable" and goes on. With default batches it still stops.
    if [ "$th" != 1 ] && ! python3 "$here/bench/gate/event_batches.py" "$batch" "$res/workers_$t"/*.json > "$res/batches_$t.txt" 2>&1; then
        [ "$batch" = 1 ] || stop "pool $t: $(tail -1 "$res/batches_$t.txt")"
        echo "BATCHES not decidable: $(tail -1 "$res/batches_$t.txt")" >> "$res/batches_$t.txt"; stamp "pool $t: batches not decidable, the pool goes on"
    fi
    stamp "$t $(python3 -c 'import json,sys
d=json.load(open(sys.argv[1])); p=d["pool"]; w=d["workers"]; m=lambda k: sum(x[k] for x in w)/len(w)
print("node_ms=%.1f loop=%.1f cpu_s=%.3f rss_gb=%.1f start_s=%.1f exit_s=%.1f" % (3.6e6/p["events_per_node_hour_outer"], p["node_ms_per_event_steady"], p["cpu_s_per_event_loop"], p["peak_sum_worker_rss_gb"], m("startup_wall_s"), m("exit_wall_s")))' "$res/pool_$t.json")"
}
fingerprint() { # fingerprint <tag>
    local t="${1:?}"
    inimage bash -c 'set -o pipefail; ls "$0"/*/edm4hep.root | xargs -P 32 -I{} sh -c "python3 $1/bitwise.py fingerprint {} -o {}.fp.json > /dev/null" \
        && python3 $1/bitwise.py merge "$0"/*/edm4hep.root.fp.json -o "$2"' "$scr/$t" "$here/bench/gate" "$scr/fp_$t.json" && [ -s "$scr/fp_$t.json" ] || stop "no fingerprint of $t"
    gzip -c "$scr/fp_$t.json" > "$res/fp_$t.json.gz"; rm -f "${scr:?}/${t:?}"/w*/edm4hep.root
}
same() { # same <tag> <tag>: all events in both, and none differs
    inimage python3 "$here/bench/gate/bitwise.py" compare "$scr/fp_$1.json" "$scr/fp_$2.json" --json "$res/bitwise_$1_$2.json" > "$res/bitwise_$1_$2.txt" 2>&1
    stamp "$1 against $2: $(tail -1 "$res/bitwise_$1_$2.txt")"
    python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); sys.exit(not (d["identical"] is True and d["events_compared"] == int(sys.argv[2]) and not d["events_differing"] and not d["events_only_in_reference"] and not d["events_only_in_candidate"]))' \
        "$res/bitwise_$1_$2.json" "$events" || stop "$1 and $2 are not identical"
}
step_identity() {
    local a first=""; events="${I_EVENTS:-1024}"
    [ "$(printf '%s\n' ${I_ARMS:-base both} | sort | uniq | wc -l)" -ge 2 ] || stop "identity needs two different arms"
    unpack "$T_MT_TAR"; unpack "$T_NEW_MT_TAR"
    for a in ${I_ARMS:-base constant library profile both}; do
        arm $a mt; pool "id_$a" 16 16 $((events / 16)) "${I_INPUT:?}" --seed 100401 --keep-output; fingerprint "id_$a"
        if [ -z "$first" ]; then first=$a; else same "id_$first" "id_$a"; fi
    done
    if [ "${I_ONE_THREAD:-1}" = 0 ]; then stamp "identity done: all identical"; return; fi
    for a in base both; do arm $a; pool "id1_$a" 128 1 $((events / 128)) "$I_INPUT" --seed 100401 --keep-output; fingerprint "id1_$a"; done
    same id1_base id1_both
    stamp "identity done: all identical"
}
step_screen() {
    local a k=0 t
    for a in ${S_ORDER:-base library profile both both profile library base base library profile both both profile library base}; do
        k=$((k + 1)); t="s$(printf %02d $k)_$a"; arm $a; pool "$t" 16 16 "${S_EVENTS:-64}" "$G5_INPUT" --same-events --seed 3001
    done
    stamp "screen done"
}
step_killed() {
    arm base; stamp "killed: one process of 16 threads, 512 events"
    ( G5_PRELOAD="$preload" bench throughput --input "$G5_INPUT" --result "$res/pool_killed.json" --out-dir "$scr/killed" --procs 1 --threads 16 --pin compact --events-per-proc 512 \
        --keep-output --seed 3001 "${opts[@]}" > "$res/pool_killed.log" 2>&1 ) &
    local b=$! pid; sleep "${K_SECONDS:-240}"
    pid="$(pgrep -u "$USER" -f "ddsim_golden.py --output $scr/killed/w000/" | tail -1)"; [ -n "$pid" ] || stop "killed: no process found"
    [ -s "$scr/killed/w000/edm4hep.root" ] || stop "killed: no event file yet"
    ls -l "$scr/killed/w000/edm4hep.root" > "$res/killed.txt"; kill -9 "$pid" || stop "killed: the process was gone"; wait $b
    cat > "$scr/read.py" <<'PY'
import sys
import ROOT
from podio.root_io import Reader   # a failed import is no test of the file
f = ROOT.TFile.Open(sys.argv[1])
print("recovered by ROOT:", bool(f) and f.TestBit(ROOT.TFile.kRecovered), "keys:", [k.GetName() for k in f.GetListOfKeys()] if f else None)
t = f.Get("events") if f else None
print("events in the tree:", t.GetEntries() if t else 0)
try:
    print("events podio reads:", len(Reader(sys.argv[1]).get("events")))
except Exception as e:
    print("podio:", type(e).__name__, str(e)[:200])
PY
    inimage python3 "$scr/read.py" "$scr/killed/w000/edm4hep.root" >> "$res/killed.txt" 2>&1 || stop "killed: $(tail -1 "$res/killed.txt")"
    grep -q "^events in the tree" "$res/killed.txt" && grep -qE "^(podio:|events podio reads)" "$res/killed.txt" || stop "killed: the file was not tested"
    cat "$res/killed.txt"
}
step_layouts() {
    local l first="" pp th; events="${I_EVENTS:-1024}"
    [ "$(printf '%s\n' ${I_LAYOUTS:?} | sort | uniq | wc -l)" -ge 2 ] || stop "layouts needs two different layouts"
    unpack "$T_MT_TAR"; unpack "$T_NEW_MT_TAR"
    for l in $I_LAYOUTS; do
        pp="${l%x*}" th="${l#*x}"; [ $((events % pp)) = 0 ] && [ $((pp * th)) -le 256 ] || stop "layout $l"
        arm "${I_LAYOUT_ARM:?}" mt; pool "idl_$l" "$pp" "$th" $((events / pp)) "${I_INPUT:?}" --seed 100401 --same-seed --keep-output; fingerprint "idl_$l"
        if [ -z "$first" ]; then first=$l; continue; fi
        inimage python3 "$here/bench/gate/by_event_number.py" "$scr/fp_idl_$first.json" "$scr/fp_idl_$l.json" --json "$res/by_number_${first}_$l.json" \
            --events-per-file $((events / ${first%x*})) $((events / pp)) > "$res/by_number_${first}_$l.txt" 2>&1
        stamp "idl_$first against idl_$l: $(tail -1 "$res/by_number_${first}_$l.txt")"
        grep -q "^BIT-IDENTICAL" "$res/by_number_${first}_$l.txt" || stop "idl_$first and idl_$l are not identical"
    done
    stamp "layouts done: all identical"
}
step_pools() {
    local x a n k=0 t need keep=() rot=()
    if [ -n "${P_OUT:-}" ]; then
        mkdir -p "$P_OUT" && evt="$(mktemp -d "$P_OUT/job${SLURM_JOB_ID:-none}.XXXXXX")" || stop "no new folder in $P_OUT"
        keep=(--keep-output); echo "$evt" >> "$P_OUT/left_behind.txt"   # taken off the list when its files are removed
        dd if=/dev/zero of="$evt/write_test" bs=1M count=2048 conv=fsync 2> "$res/write_test.txt" && [ "$(stat -c %s "$evt/write_test")" = 2147483648 ] || stop "cannot write to $evt"
        stamp "write test: $(tail -1 "$res/write_test.txt")"; rm -f "${evt:?}/write_test"
    fi
    for x in ${P_ORDER:?}; do
        IFS=: read -r a n lay <<< "$x"; lay="${lay:-16x16}"; pp="${lay%x*}" th="${lay#*x}"; k=$((k + 1)); t="${k}_${a}_$n"
        [ "$lay" = 16x16 ] || t="${t}_$lay"
        [ "$pp" -ge 1 ] && [ "$th" -ge 1 ] && [ $((pp * th)) -le 256 ] || stop "pool $t: layout $lay"
        [ -z "${P_OUT:-}" ] || [ "$lay" = 16x16 ] || stop "pool $t: P_OUT works only for 16 x 16"
        arm $a
        if [ -z "${P_OUT:-}" ]; then
            need=$(awk -v p="$pp" -v t="$th" -v n="$n" -v r="${P_RSS_GB:-6}" 'BEGIN { m = (t == 16) ? r : 1.5 + 0.25 * t; print int(25 + p * m + p * n * 5 / 1074) }')
            [ "$need" -le 400 ] || stop "pool $t would need $need GiB of memory with its files in /tmp"
        fi
        rot=(); [ "$n" -ge 1024 ] || rot=(--rotate-events 1024)
        pool "$t" "$pp" "$th" "$n" "${P_INPUT:-$G5_INPUT}" --same-events "${rot[@]}" --seed 3001 "${keep[@]}"
        if [ -n "${P_OUT:-}" ]; then
            inimage python3 "$here/bench/gate/readable_events.py" "$n" "$evt/$t"/w0{00..15}/edm4hep.root > "$res/read_$t.txt" 2>&1 \
                && grep -q "^READ BACK: 16 of 16 files good" "$res/read_$t.txt" || stop "read check of $t, files left in $evt/$t"
            [ "$(ls "$res/workers_$t" | wc -l)" = 16 ] && [ -s "$res/pool_$t.json" ] && [ -s "$res/logs_$t.txt" ] || stop "summaries of $t, files left in $evt/$t"
            stamp "$t: $(tail -1 "$res/read_$t.txt"), removing its event files"; rm "${evt:?}/${t:?}"/w0{00..15}/edm4hep.root || stop "removing the files of $t"
        fi
    done
    if [ -n "${P_OUT:-}" ]; then echo "removed: $evt" >> "$P_OUT/left_behind.txt"; fi
    stamp "pools done"
}
for s in "$@"; do
    case "$s" in
    build) step_build ;;
    identity | layouts | screen | killed | pools)
        unpack "$T_TAR"; unpack "$T_NEW_TAR"; sha256sum "$T_TAR" "$T_NEW_TAR" "$T_NEW_MT_TAR" "$T_MT_TAR" "$T_PLUGINS"/*/libGeant5Bench.so "$G5_INPUT" > "$res/inputs.sha256"; "step_$s" ;;
    *) stop "unknown step $s" ;;
    esac
done
stamp "node done"
