#!/usr/bin/env bash
# One node: a compiler profile trained on the options of decision 0011, the constant field, and longer runs (docs/benchmarks/retrained_profile.md).
#   retrain_node.sh <result dir> <step> [<step> ...]     steps, in this order: build, ref, identity, screen, killed, pools
# All arms have the exact options, the late limit and the readout window, and run as 16 processes x 16 threads, pinned:
#   base      the build in T_TAR, the plugin as it was built so far (image flags, no profile)
#   constant  the same, with --constant-field on
#   library   Geant4, DD4hep and the detector plugin with the new profile, the old plugin
#   profile   the same, and the benchmark plugin with the flags of Geant4 and its own profile
#   both      the same, with --constant-field on: the official configuration
#   single    the same, and Geant4 hands out one event at a time (/run/eventModulo 1) in place of batches (docs/benchmarks/single_events.md)
# Arms for an option that became official later (docs/benchmarks/drop_profile.md), all with the constant field and single events:
#   official  the build in T_TAR with its own plugin T_OLD_PLUGIN, without T_EXTRA
#   newoff    the new build and plugin, without T_EXTRA
#   newon     the new build and plugin, with T_EXTRA
# T_EXTRA: more options (words) for the training run and all arms but official and newoff, such as a setting that became official after this
#   script was written. Every worker then has to print the pattern T_EXTRA_MARK, and no worker of official and newoff may print it.
# build: instrumented build, training run on B_INPUT, final build. Writes T_NEW_TAR, T_NEW_MT_TAR (DD4hep with a seed per event) and
#   T_PLUGINS (plain/ and profile/). It stops if one of them exists.
#   It needs a node without build directories of an earlier run.
# identity: I_ARMS on I_EVENTS events of I_INPUT (seed per event) at 16 x 16, and base against both in one-thread processes with the
#   libraries that are timed (not with I_ONE_THREAD=0). The first difference stops the job.
# ref: the arm I_REF_ARM against the stored fingerprints I_REF (json.gz) of another job, with its input I_REF_INPUT, its seed I_REF_SEED and 16 x 16 x 64.
# screen: pools of S_EVENTS events per process in the order S_ORDER.
# chunkbuild: DD4hep with the patch edm4hep-output-chunks on the Geant4 of T_NEW_TAR, with the stored profile T_PROFILE; writes C_TAR and C_MT_TAR
#   (docs/benchmarks/chunked_output.md). The arm chunks is newon on this DD4hep, writing closed chunks of C_EVENTS_PER_FILE events.
# chunkid: newon against chunks (chunks of C_ID_EVENTS_PER_FILE, 10 by default) on I_EVENTS events of I_INPUT with a seed per event, by event number.
# chunkzero: the DD4hep of chunkbuild with EventsPerFile 0 against the official one, bit-identical, at Z_PHASES events (16, then 512).
# chunkruns: two runs in one process with chunks (bench/gate/chunk_runs_test.py).
# chunkchain: newon and chunks (C_CHAIN_EVENTS_PER_FILE, 32) on C_CHAIN_EVENTS (1,280) events of C_CHAIN_INPUT at 16 x 16, the chunks merged in event order
#   (bench/chain/unique_events.py), both through the chain after Geant4 (bench/jobs/order_chain.sh, needs G5_CML_*): byte-identical published tables.
# chunkkill: one process, 512 events, chunks of C_KILL_EVENTS_PER_FILE (64): a reference, a kill while events are written, a kill inside the
#   rotation (G5_CHUNK_TEST_PAUSE_S). The closed chunks of the killed runs are checked and compared with the reference.
# killed: one process is killed in the middle of its run, to see what can be read from its file.
# pools: the long pools. P_ORDER has <arm>:<events per process>. P_INPUT has at least that many events (bench/repeat_events.py).
# Event files stay in G5_SCRATCH on the node and are removed pool by pool. /tmp of a node is memory, so they count against its 503 GiB:
#   a long pool is refused if its files, its processes (P_RSS_GB each) and 25 GiB for the system would need more than 400 GiB.
#   P_OUT: a directory on a file system that is not memory. The job makes a new folder of its own there for the files of the long pools, and
#   writing there is part of the time. The files of a pool are removed in the same job, and only after the event counts, the summaries and the
#   read check (bench/gate/readable_events.py). If anything fails they stay, and P_OUT/left_behind.txt names the folder.
res="${1:?result dir}"; shift; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res" "${G5_SCRATCH:?}"
source "$here/bench/jobs/node_setup.sh"
: "${T_TAR:?}" "${T_MT_TAR:?}" "${T_NEW_TAR:?}" "${T_NEW_MT_TAR:?}" "${T_PLUGINS:?}" "${G5_INPUT:?}"
I=/tmp/g5install S=/tmp/g5src B=/tmp/g5build NEW=bo-pgo3; mkdir -p $I $S $B
scr="$(mktemp -d "$G5_SCRATCH/retrain.XXXXXX")"; trap 'rm -rf "${scr:?}"' EXIT
evt="$scr"   # where the pools write; never removed as a whole, unlike $scr
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
stop() { stamp "STOPPED: $*"; exit 1; }
commit="$(git -C "$here" rev-parse HEAD)"
{ echo "$commit"; git -C "$here" status --short; df -h /tmp /dev/shm; free -g; } > "$res/code_$(hostname).txt"
today=(--slab-walk both --steering-arg=--electron-manager --steering-arg=lean --steering-arg=--zero-field --steering-arg=on
       --late-limit 25.5 --readout-window 25 --steering-arg=--late-finish --steering-arg=hit)
constant=(--steering-arg=--constant-field --steering-arg=on)
extra=() extra_on=0 ex=0
if [ -n "${T_EXTRA:-}" ]; then read -r -a extra <<< "$T_EXTRA"; extra_on=1; : "${T_EXTRA_MARK:?a pattern that every worker prints with T_EXTRA}"; fi
extra_check() { # extra_check <tag> <workers>: the option of T_EXTRA acted in every worker, or in none if the arm is without it
    [ -n "${T_EXTRA:-}" ] || return 0
    local k; k="$(grep -lE -- "$T_EXTRA_MARK" "$evt/$1"/w*/log.txt | wc -l)"
    if [ "$ex" = 1 ]; then [ "$k" = "$2" ] || stop "pool $1: not every worker printed '$T_EXTRA_MARK'"; else [ "$k" = 0 ] || stop "pool $1: $k workers printed '$T_EXTRA_MARK'"; fi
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
    local g="$1" to="$2"; shift 2; rm -rf /tmp/g5src/bo-pgo3-dd4hep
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
    (cd /tmp/g5build && find bo-pgo3-g4 bo-pgo3-dd4hep bo-pgo3-plugin -name '*.gcda' -delete) || stop "counts of the build itself"   # what the builds themselves ran
    # 2. The training run: the options of today with the constant field, two threads per process so that the code of threaded runs is
    #    covered, 512 events that are in no timing pool and no identity test of this job.
    ( unset G5_CXX_FLAGS G5_LD_FLAGS G5_CMAKE_EXTRA; export G5_G4_PREFIX=$I/${NEW}gen-g4 G5_DD4HEP_PREFIX=$I/${NEW}gen-dd4hep G5_PLUGIN_PATH=$I/${NEW}gen-plugin G5_PRELOAD="$tbb"
      bench throughput --input "${B_INPUT:?}" --result "$res/pool_train.json" --out-dir "$scr/train" --procs 128 --threads 2 --pin compact \
        --events-per-proc 4 --seed 5001 "${today[@]}" "${constant[@]}" "${extra[@]}" --label "profile training" ) > "$res/pool_train.log" 2>&1
    keep_logs train; all_ok train || { tail -qn 3 "$scr"/train/w*/log.txt | head -40; stop "training run"; }
    [ "$(grep -c "G5_LIBS geant4=$I/${NEW}gen-g4/lib dd4hep=$I/${NEW}gen-dd4hep/lib" "$res/logs_train.txt")" = 128 ] || stop "the training run used other libraries"
    python3 "$here/bench/gate/window_arms.py" arm "$res/logs_train.txt" --exact yes --window yes --rule hit --constant yes --workers 128 || stop "options of the training run"
    ex=1; extra_check train 128
    local pro="$store/profile-${SLURM_JOB_ID:-nojob}.tar"
    (cd /tmp/g5build && find . -name '*.gcda' | sed 's#^\./##' | grep "^$NEW-" | sort > "$res/profile_files.txt" && tar -cf "$pro" -T "$res/profile_files.txt") || stop "profile"
    sha256sum "$pro" > "$res/profile.sha256"
    stamp "trained after $((SECONDS - t0)) s, files with counts: $(for p in g4 dd4hep plugin; do echo -n "$p $(grep -c "^$NEW-$p/" "$res/profile_files.txt") "; done)"
    # 3. The final build in the same directories, empty but for the profile, with thread-local storage as in the official build.
    rm -rf /tmp/g5build/bo-pgo3-g4 /tmp/g5build/bo-pgo3-dd4hep /tmp/g5build/bo-pgo3-plugin && tar -xf "$pro" -C $B || stop "profile"
    export G5_CXX_FLAGS="$use_flags" G5_CMAKE_EXTRA="$lto -DGEANT4_BUILD_TLS_MODEL=initial-exec -DDD4HEP_IGNORE_GEANT4_TLS=True"
    inimage "$here/stack/build_geant4.sh" $S/$NEW-g4 $B/$NEW-g4 $I/$NEW-g4 > "$res/build_use_g4.log" 2>&1 || stop "Geant4"
    dd4hep $I/$NEW-g4 $I/$NEW-dd4hep "${dd_patches[@]}" > "$res/build_use_dd4hep.log" 2>&1 || stop "DD4hep"
    rm -rf /tmp/g5build/bo-pgo3-dd4hep && tar -xf "$pro" -C $B $NEW-dd4hep || stop "profile"
    dd4hep $I/$NEW-g4 $I/$NEW-dd4hepmt "$patches"/dd4hep/0001-event-seed-per-thread.patch "${dd_patches[@]}" > "$res/build_use_dd4hepmt.log" 2>&1 || stop "DD4hep with a seed per event"
    plugin "$scr/plugin" "$use_flags" > "$res/build_use_plugin.log" 2>&1 || stop "plugin with the profile"
    for p in g4 dd4hep dd4hepmt plugin; do
        stamp "$p: $(grep -o "[^ ]*\.gcda[^ ]* profile count data file not found" "$res/build_use_$p.log" | sort -u | wc -l) objects without a profile, $(grep -c "coverage-mismatch" "$res/build_use_$p.log") mismatch warnings"
    done
    ! grep -q "profile count data file not found" "$res/build_use_plugin.log" || stop "the plugin has objects without a profile"
    tar -cf "$T_NEW_TAR.part" -C $I $NEW-g4 $NEW-dd4hep && mv "$T_NEW_TAR.part" "$T_NEW_TAR" && tar -cf "$T_NEW_MT_TAR.part" -C $I $NEW-dd4hepmt && mv "$T_NEW_MT_TAR.part" "$T_NEW_MT_TAR" \
        && cp -r "$scr/plugin" "$T_PLUGINS/profile" || stop "storing the build"
    gzip -f "$res"/build_*.log "$res/profile_files.txt"; unset G5_CXX_FLAGS G5_LD_FLAGS G5_CMAKE_EXTRA G5_BUILD_JOBS
    rm -rf /tmp/g5build/bo-pgo3-g4 /tmp/g5build/bo-pgo3-dd4hep /tmp/g5build/bo-pgo3-plugin /tmp/g5src/bo-pgo3-x /tmp/g5src/bo-pgo3-g4 /tmp/g5install/bo-pgo3gen-g4 /tmp/g5install/bo-pgo3gen-dd4hep
    stamp "build done after $((SECONDS - t0)) s"
}

all_ok() { python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["pool"]["all_ok"] is not True)' "$res/pool_$1.json"; }
keep_logs() { (cd "$evt/$1" && grep -HE "G5_(WINDOW|READOUT|NULLFIELD|SLAB_WALK [gn].*tracks|ELECTRON_MANAGER|ZERO_FIELD|CONSTANT_FIELD|LIBS|DDSIM_DONE|EM_DROP|EM_SETTINGS stopped)" w*/log.txt) | cut -c1-300 > "$res/logs_$1.txt"; }
unpack() { local d; for d in $(tar -tf "$1" | cut -d/ -f1 | sort -u); do [ -d "$I/$d" ] || tar -xf "$1" -C $I "$d" || stop "unpacking $1"; done; }
arm() { # arm <name> [mt]: sets the build, the plugin and the options
    local b=$NEW p=profile; opts=("${today[@]}"); con=no
    case "$1" in newon | chunks | chunkoff) [ -n "${T_EXTRA:-}" ] || stop "arm $1 needs T_EXTRA" ;; esac
    case "$1" in base | constant) b="$OLD" p=plain ;; library) p=plain ;; official) b="$OLD" ;; profile | both | single | newoff | newon | chunks | chunkoff) ;; *) stop "unknown arm $1" ;; esac
    case "$1" in constant | both | single | official | newoff | newon | chunks | chunkoff) opts+=("${constant[@]}"); con=yes ;; esac
    batch=default; case "$1" in single | official | newoff | newon | chunks | chunkoff) opts+=(--steering-arg=--ui "--steering-arg=/run/eventModulo~1"); batch=1 ;; esac
    case "$1" in official | newoff) ex=0 ;; *) ex="$extra_on"; opts+=("${extra[@]}") ;; esac
    export G5_G4_PREFIX="$I/$b-g4" G5_DD4HEP_PREFIX="$I/$b-dd4hep${2:-}" G5_PLUGIN_PATH="$T_PLUGINS/$p"
    # chunks: newon with the DD4hep of step chunkbuild, writing closed chunks of C_EVENTS_PER_FILE events. chunkoff: the same DD4hep, one file.
    case "$1" in chunks | chunkoff) export G5_DD4HEP_PREFIX="$I/$b-dd4hepchunk${2:-}" ;; esac
    [ "$1" != chunks ] || opts+=(--steering-arg=--events-per-file "--steering-arg=${C_EVENTS_PER_FILE:?}")
    if [ "$1" = official ]; then export G5_PLUGIN_PATH="${T_OLD_PLUGIN:?}"; fi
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
    extra_check "$t" "$p"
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
    inimage bash -c 'set -o pipefail; ls "$0"/*/edm4hep*.root | xargs -P 32 -I{} sh -c "python3 $1/bitwise.py fingerprint {} -o {}.fp.json > /dev/null" \
        && python3 $1/bitwise.py merge "$0"/*/edm4hep*.root.fp.json -o "$2"' "$scr/$t" "$here/bench/gate" "$scr/fp_$t.json" && [ -s "$scr/fp_$t.json" ] || stop "no fingerprint of $t"
    gzip -c "$scr/fp_$t.json" > "$res/fp_$t.json.gz"; rm -f "${scr:?}/${t:?}"/w*/edm4hep*.root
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
    local one=(${I_ONE_ARMS:-base both})
    [ "${#one[@]}" = 2 ] && [ "${one[0]}" != "${one[1]}" ] || stop "I_ONE_ARMS needs two different arms"
    for a in "${one[@]}"; do arm $a; pool "id1_$a" 128 1 $((events / 128)) "$I_INPUT" --seed 100401 --keep-output; fingerprint "id1_$a"; done
    same "id1_${one[0]}" "id1_${one[1]}"
    stamp "identity done: all identical"
}
step_ref() {
    local a="${I_REF_ARM:?}"; events=1024; unpack "$T_MT_TAR"; unpack "$T_NEW_MT_TAR"
    zcat "${I_REF:?}" > "$scr/fp_ref.json" && [ -s "$scr/fp_ref.json" ] || stop "no reference fingerprints"; sha256sum "$I_REF" "${I_REF_INPUT:?}" > "$res/ref.sha256"
    arm "$a" mt; pool "ref_$a" 16 16 64 "$I_REF_INPUT" --seed "${I_REF_SEED:?}" --keep-output; fingerprint "ref_$a"; same ref "ref_$a"
    stamp "ref done: identical"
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
chunk_checks() { # chunk_checks <dir of a pool> <tag> <events per worker> [--closed-only]: chunk_check.py on every worker, in parallel
    local d="$1" t="$2" n="$3"; shift 3
    inimage bash -c 'ls -d "$0"/w*/ | xargs -P 32 -I{} sh -c "python3 $1/chunk_check.py {} $2 $3 > {}chunk_check.txt 2>&1; echo \$? > {}chunk_check.rc"' \
        "$d" "$here/bench/gate" "$C_EVENTS_PER_FILE" "$([ "$n" = - ] && echo "${1:---closed-only}" || echo "--events=$n")"
    for w in "$d"/w*/; do mkdir -p "$res/chunks_$t"; cp "$w/chunk_check.txt" "$res/chunks_$t/$(basename "$w").txt"
        [ "$(cat "$w/chunk_check.rc")" = 0 ] || stop "chunks of $t/$(basename "$w"): $(tail -1 "$w/chunk_check.txt")"; done
    stamp "$t: chunks good in $(ls -d "$d"/w*/ | wc -l) workers"
}
one_file_each() { # one_file_each <tag> <workers>: each of w000 to w<workers-1> wrote edm4hep.root and no chunk file, and there is no other worker (before fingerprint, which removes them)
    local i w c
    [ "$(find "$scr/$1" -mindepth 1 -maxdepth 1 -type d -name 'w*' | wc -l)" = "$2" ] || stop "pool $1: not $2 worker directories"
    for ((i = 0; i < $2; i++)); do w="$(printf '%s/%s/w%03d' "$scr" "$1" "$i")"
        [ -s "$w/edm4hep.root" ] || stop "pool $1: no edm4hep.root in $(basename "$w")"
        c="$(find "$w" -maxdepth 1 -name '*.chunk*.root' | wc -l)"; [ "$c" = 0 ] || stop "pool $1: $c chunk files in $(basename "$w")"
    done
    stamp "pool $1: one file in each of $2 workers"
}
compare_numbers() { # compare_numbers <tag a> <tag b> <out name> [<options>]: by_event_number.py, a fresh json, and its exit code checked
    local a="$1" b="$2" o="$3" rc; shift 3; rm -f "$res/$o.json"
    inimage python3 "$here/bench/gate/by_event_number.py" "$scr/fp_$a.json" "$scr/fp_$b.json" --json "$res/$o.json" "$@" > "$res/$o.txt" 2>&1; rc=$?
    [ "$rc" = 0 ] && [ -s "$res/$o.json" ] || stop "$a against $b: comparison exit $rc: $(tail -1 "$res/$o.txt")"
}
step_chunkbuild() { # DD4hep with the patch for chunks, on the Geant4 of T_NEW_TAR and with the stored profile T_PROFILE; writes C_TAR and C_MT_TAR
    local t0=$SECONDS store; store="$(dirname "${C_TAR:?}")"; mkdir -p "$store"
    for p in "$C_TAR" "${C_MT_TAR:?}" $B/$NEW-dd4hep $I/$NEW-dd4hepchunk $I/$NEW-dd4hepchunkmt; do [ ! -e "$p" ] || stop "$p exists"; done
    unpack "$T_NEW_TAR"; sha256sum "${T_PROFILE:?}" "$T_NEW_TAR" > "$res/chunkbuild_inputs.sha256"
    export G5_BUILD_JOBS=128 G5_LD_FLAGS="$ld" G5_CMAKE_EXTRA="$lto -DGEANT4_BUILD_TLS_MODEL=initial-exec -DDD4HEP_IGNORE_GEANT4_TLS=True" G5_CXX_FLAGS="$use_flags"
    local chunk="$patches"/dd4hep/edm4hep-output-chunks.patch
    tar -xf "$T_PROFILE" -C $B $NEW-dd4hep || stop "profile"
    dd4hep $I/$NEW-g4 $I/$NEW-dd4hepchunk "${dd_patches[@]}" "$chunk" > "$res/build_chunk_dd4hep.log" 2>&1 || stop "DD4hep with chunks"
    rm -rf /tmp/g5build/bo-pgo3-dd4hep && tar -xf "$T_PROFILE" -C $B $NEW-dd4hep || stop "profile"
    dd4hep $I/$NEW-g4 $I/$NEW-dd4hepchunkmt "$patches"/dd4hep/0001-event-seed-per-thread.patch "${dd_patches[@]}" "$chunk" > "$res/build_chunk_dd4hepmt.log" 2>&1 || stop "DD4hep with chunks and a seed per event"
    for p in chunk_dd4hep chunk_dd4hepmt; do stamp "$p: $(grep -c "profile count data file not found" "$res/build_$p.log") objects without a profile, $(grep -c "coverage-mismatch" "$res/build_$p.log") mismatch warnings"; done
    tar -cf "$C_TAR.part" -C $I $NEW-dd4hepchunk && mv "$C_TAR.part" "$C_TAR" && tar -cf "$C_MT_TAR.part" -C $I $NEW-dd4hepchunkmt && mv "$C_MT_TAR.part" "$C_MT_TAR" || stop "storing"
    gzip -f "$res"/build_chunk_*.log; unset G5_CXX_FLAGS G5_LD_FLAGS G5_CMAKE_EXTRA G5_BUILD_JOBS; rm -rf /tmp/g5build/bo-pgo3-dd4hep
    stamp "chunk build done after $((SECONDS - t0)) s"
}
step_chunkid() { # identity: newon against chunks on the DD4hep with a seed per event, the same slices of I_INPUT, C_ID_EVENTS_PER_FILE per chunk
    local events="${I_EVENTS:-1024}" n; n=$((events / 16)); unpack "$T_NEW_MT_TAR"; unpack "${C_MT_TAR:?}"
    arm newon mt; pool id_newon 16 16 "$n" "${I_INPUT:?}" --seed 100401 --keep-output; one_file_each id_newon 16; fingerprint id_newon
    ( export C_EVENTS_PER_FILE="${C_ID_EVENTS_PER_FILE:-10}"; arm chunks mt; pool id_chunks 16 16 "$n" "$I_INPUT" --seed 100401 --keep-output
      chunk_checks "$scr/id_chunks" id_chunks "$n" ) || exit 1
    fingerprint id_chunks
    compare_numbers id_newon id_chunks by_number_chunks
    stamp "id_newon against id_chunks: $(tail -1 "$res/by_number_chunks.txt")"
    python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); sys.exit(not (d["identical"] is True and d["events_compared"] == int(sys.argv[2]) and d["events_skipped_other_seed"] == 0))' \
        "$res/by_number_chunks.json" "$events" || stop "chunks are not identical"
    python3 -c 'import gzip,json,sys; sys.exit(any(json.load(gzip.open(f))["duplicate_entries"] for f in sys.argv[1:]))' "$res/fp_id_newon.json.gz" "$res/fp_id_chunks.json.gz" || stop "an event twice in a file"
    stamp "chunk identity done"
}
step_chunkkill() { # one process of 16 threads, 512 events of I_INPUT, chunks of C_KILL_EVENTS_PER_FILE: a reference, a kill while events are written, a kill inside the rotation
    unpack "${C_MT_TAR:?}"; export C_EVENTS_PER_FILE="${C_KILL_EVENTS_PER_FILE:-64}"; arm chunks mt
    local k pid b=() r
    for k in ref write rotate; do
        ( [ $k = rotate ] && export G5_CHUNK_TEST_PAUSE_S=900
          G5_PRELOAD="$preload" bench throughput --input "${I_INPUT:?}" --result "$res/pool_kill_$k.json" --out-dir "$scr/kill_$k" --procs 1 --threads 16 --pin none \
            --events-per-proc 512 --seed 100401 --keep-output "${opts[@]}" --label "chunk kill $k" > "$res/pool_kill_$k.log" 2>&1 ) & b+=($!)
    done
    for k in write rotate; do   # three closed chunks, then for "write" 10 s more, for "rotate" at once: the writer is in its pause
        until [ "$(grep -c "G5_CHUNK closed" "$scr/kill_$k/w000/log.txt" 2>/dev/null)" -ge 3 ]; do sleep 5; [ $SECONDS -lt 7200 ] || stop "kill $k: no third chunk"; done
        [ $k = rotate ] || sleep 10
        pid="$(pgrep -u "$USER" -f "ddsim_golden.py --output $scr/kill_$k/w000/" | tail -1)"; [ -n "$pid" ] || stop "kill $k: no process"
        kill -9 "$pid" || stop "kill $k: the process was gone"; command sleep 2   # the list is taken after the kill, so no chunk closes in between
        grep "G5_CHUNK closed" "$scr/kill_$k/w000/log.txt" > "$res/kill_${k}_closed.txt"; ls -l "$scr/kill_$k/w000/" > "$res/kill_${k}_files.txt"
        stamp "kill $k: killed after $(wc -l < "$res/kill_${k}_closed.txt") closed chunks"
    done
    for r in "${b[@]}"; do wait "$r" || true; done
    all_ok kill_ref || stop "the reference run of the kill test failed"
    chunk_checks "$scr/kill_ref" kill_ref 512
    for k in write rotate; do
        chunk_checks "$scr/kill_$k" "kill_$k" - --closed-only
        # Only the closed chunks are compared with the reference; the open one is left aside.
        mkdir -p "$scr/kill_${k}_closed/w000"; while read -r line; do f="$(sed 's/.*file=\(\S*\) .*/\1/' <<< "$line")"; ln "$f" "$scr/kill_${k}_closed/w000/" || stop "kill $k: $f"; done < "$res/kill_${k}_closed.txt"
    done
    fingerprint kill_ref
    for k in write rotate; do
        fingerprint "kill_${k}_closed"
        python3 "$here/bench/gate/closed_chunks_compare.py" "$scr/fp_kill_ref.json" "$scr/fp_kill_${k}_closed.json" > "$res/kill_${k}_compare.txt" 2>&1 \
            || stop "kill: closed chunks differ from the reference: $(tail -1 "$res/kill_${k}_compare.txt")"
        stamp "kill $k: $(tail -1 "$res/kill_${k}_compare.txt")"
    done
    stamp "chunk kill done"
}
step_chunkruns() { # two runs in one process, in one file name and with FilesByRun (bench/gate/chunk_runs_test.py)
    # The files (a few MB of muons) go to the result directory, so that they stay if a step fails. ddsim runs with the preload of the
    # build; podio reads the chunks in a process without it.
    local d="$res/chunk_runs_files"; unpack "$T_NEW_TAR"; unpack "${C_MT_TAR:?}"
    ( export C_EVENTS_PER_FILE=1; arm chunks mt; mkdir -p "$d"
      G5_PRELOAD="$preload" inimage python3 "$here/bench/gate/chunk_runs_test.py" run "$d" > "$res/chunk_runs.txt" 2>&1
      inimage python3 "$here/bench/gate/chunk_runs_test.py" check "$d" >> "$res/chunk_runs.txt" 2>&1 ); local rc=$?
    [ "$rc" = 0 ] || stop "two runs: $(tail -1 "$res/chunk_runs.txt")"
    stamp "two runs: $(tail -1 "$res/chunk_runs.txt")"
}
step_chunkchain() { # the chain after Geant4 on the official output and on merged chunks of the same events: published tables must be byte-identical
    local n=$((${C_CHAIN_EVENTS:-1280} / 16)) w; unpack "$T_NEW_MT_TAR"; unpack "${C_MT_TAR:?}"; : "${C_CHAIN_INPUT:?}"
    arm newon mt; pool cc_off 16 16 "$n" "$C_CHAIN_INPUT" --seed 1001 --keep-output
    ( export C_EVENTS_PER_FILE="${C_CHAIN_EVENTS_PER_FILE:-32}"; arm chunks mt; pool cc_chunks 16 16 "$n" "$C_CHAIN_INPUT" --seed 1001 --keep-output
      chunk_checks "$evt/cc_chunks" cc_chunks "$n" ) || exit 1
    for w in "$evt"/cc_chunks/w0*/; do mkdir -p "$evt/cc_merged/$(basename "$w")"; done
    inimage bash -c 'set -o pipefail; pids=(); for w in "$0"/w0*/; do python3 "$1/unique_events.py" "$w"edm4hep.chunk*.root "$2/$(basename "$w")/edm4hep.root" | tail -1 & pids+=($!); done
        rc=0; for p in "${pids[@]}"; do wait "$p" || rc=1; done; exit $rc' \
        "$evt/cc_chunks" "$here/bench/chain" "$evt/cc_merged" > "$res/merge_chunks.txt" 2>&1 || stop "merging the chunks: $(tail -1 "$res/merge_chunks.txt")"
    [ "$(grep -c ": $n events of $n entries" "$res/merge_chunks.txt")" = 16 ] || stop "merging the chunks: not 16 files of $n events"
    inimage bash -c 'set -o pipefail; for a in cc_off cc_merged; do ls "$1/$a"/w0*/edm4hep.root | xargs -P 32 -I{} sh -c "python3 $0/bitwise.py fingerprint {} -o {}.fp.json > /dev/null" || exit 3
            python3 $0/bitwise.py merge "$1/$a"/w0*/edm4hep.root.fp.json -o "$1/fp_$a.json" || exit 3; done
        python3 $0/by_event_number.py "$1/fp_cc_off.json" "$1/fp_cc_merged.json" --json "$2/merged_against_official.json"' "$here/bench/gate" "$evt" "$res" > "$res/merged_against_official.txt" 2>&1 \
        || stop "merged chunks against the official files: $(tail -1 "$res/merged_against_official.txt")"
    stamp "merged chunks against the official files: $(tail -1 "$res/merged_against_official.txt")"
    mkdir -p "$res/chain"
    ( export G5_ORDER_CHAIN_EVENTS="$n" G5_ORDER_CHAIN_RUNS=16 G5_CML_MOUNTS="${G5_CML_MOUNTS:?}:/tmp"; source "$here/bench/jobs/order_chain.sh" "$evt/cc_off" "$evt/cc_merged" "$res/chain" ) > "$res/chain/chain.log" 2>&1
    local rc=$?; stamp "chain: rc=$rc $(grep -h "verdict" "$res/chain/chain.log" | tail -1)"
    # The frame parameters of the inputs the chain read, run 0 of both arms (after the rewrite in event order)
    local oc="$G5_SCRATCH/${SLURM_JOB_ID:-nojob}/order_chain_cc_off_cc_merged"
    inimage python3 "$here/bench/gate/frame_params_diff.py" "$oc/ref/runs/0/edm4hep.root" "$oc/cand/runs/0/edm4hep.root" > "$res/frame_params_run0.txt" 2>&1 || true
    local c; c="$(ls -d "$G5_SCRATCH/${SLURM_JOB_ID:-nojob}"/order_chain_cc_off_cc_merged)"
    inimage python3 "$here/bench/window/table_diff.py" "$c/ref/parquet" "$c/cand/parquet" --events "$((16 * n))" --tables 10 --workers 64 --json "$res/table_diff.json" > "$res/table_diff.txt" 2>&1
    local rt=$?; stamp "published tables, every column: rc=$rt $(tail -1 "$res/table_diff.txt")"
    # The verdict of order_chain.sh also fails on frame parameters of the intermediate files, so only the published tables decide here.
    grep -q "published 10 of 10" "$res/chain/order_chain/verdict.txt" && [ "$rt" = 0 ] || stop "the published tables of merged chunks differ from the official chain"
    stamp "chunk chain done"
}
step_chunkzero() { # the patched DD4hep with EventsPerFile 0 against the official one, both with a seed per event: Z_PHASES events each (16, one per process, first)
    local events t; unpack "$T_NEW_MT_TAR"; unpack "${C_MT_TAR:?}"
    for events in ${Z_PHASES:-16 512}; do
        t="z$events"; arm newon mt; pool "${t}_off" 16 16 $((events / 16)) "${I_INPUT:?}" --seed 100401 --keep-output; one_file_each "${t}_off" 16; fingerprint "${t}_off"
        arm chunkoff mt; pool "${t}_zero" 16 16 $((events / 16)) "$I_INPUT" --seed 100401 --keep-output; one_file_each "${t}_zero" 16; fingerprint "${t}_zero"
        compare_numbers "${t}_off" "${t}_zero" "by_number_$t"
        python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); sys.exit(not (d["identical"] is True and d["events_compared"] == int(sys.argv[2]) and d["events_skipped_other_seed"] == 0))' \
            "$res/by_number_$t.json" "$events" || stop "EventsPerFile 0 is not bit-identical to the official DD4hep at $events events: $(tail -1 "$res/by_number_$t.txt")"
        python3 -c 'import gzip,json,sys; sys.exit(any(json.load(gzip.open(f))["duplicate_entries"] for f in sys.argv[1:]))' "$res/fp_${t}_off.json.gz" "$res/fp_${t}_zero.json.gz" || stop "an event twice in a file"
        stamp "EventsPerFile 0 against the official DD4hep, $events events: $(tail -1 "$res/by_number_$t.txt")"
    done
}
step_pools() {
    local x a n k=0 t need keep=()
    if [ -n "${P_OUT:-}" ]; then
        mkdir -p "$P_OUT" && evt="$(mktemp -d "$P_OUT/job${SLURM_JOB_ID:-none}.XXXXXX")" || stop "no new folder in $P_OUT"
        keep=(--keep-output); echo "$evt" >> "$P_OUT/left_behind.txt"   # taken off the list when its files are removed
        dd if=/dev/zero of="$evt/write_test" bs=1M count=2048 conv=fsync 2> "$res/write_test.txt" && [ "$(stat -c %s "$evt/write_test")" = 2147483648 ] || stop "cannot write to $evt"
        stamp "write test: $(tail -1 "$res/write_test.txt")"; rm -f "${evt:?}/write_test"
    fi
    case " $P_ORDER" in *" chunk"*) unpack "${C_TAR:?}" ;; esac
    for x in ${P_ORDER:?}; do
        a="${x%:*}" n="${x#*:}"; k=$((k + 1)); t="${k}_${a}_$n"; arm $a
        if [ -z "${P_OUT:-}" ]; then
            need=$((25 + 16 * ${P_RSS_GB:-6} + 16 * n * 5 / 1074)); [ "$need" -le 400 ] || stop "pool $t would need $need GiB of memory with its files in /tmp"
        fi
        if [ "$a" = chunks ]; then   # the chunks stay until all are checked, outside the timed pool
            [ -z "${P_OUT:-}" ] || stop "chunks with P_OUT are not supported"
            pool "$t" 16 16 "$n" "${P_INPUT:-$G5_INPUT}" --same-events --seed 3001 --keep-output
            chunk_checks "$evt/$t" "$t" "$n"; rm -f "${evt:?}/${t:?}"/w0*/edm4hep*.root
            continue
        fi
        pool "$t" 16 16 "$n" "${P_INPUT:-$G5_INPUT}" --same-events --seed 3001 "${keep[@]}"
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
    chunkbuild) step_chunkbuild ;;
    ref | identity | screen | killed | pools | chunkid | chunkkill | chunkruns | chunkchain | chunkzero)
        unpack "$T_TAR"; unpack "$T_NEW_TAR"; sha256sum "$T_TAR" "$T_NEW_TAR" "$T_NEW_MT_TAR" "$T_MT_TAR" "$T_PLUGINS"/*/libGeant5Bench.so ${T_OLD_PLUGIN:+"$T_OLD_PLUGIN/libGeant5Bench.so"} "$G5_INPUT" > "$res/inputs.sha256"; "step_$s" ;;
    *) stop "unknown step $s" ;;
    esac
done
stamp "node done"
