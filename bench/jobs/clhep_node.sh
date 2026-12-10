#!/usr/bin/env bash
# One node: CLHEP with the build flags of the Geant4 stack (docs/benchmarks/clhep.md).
#   clhep_node.sh <result dir> <step> [<step>...]
# The stack is the prebuilt profile-guided Geant4 and DD4hep (G5_PROD_TAR, and G5_PROD_MT_TAR for the threaded gate) with
# the checkout G5_PROD_DIR and its plugin G5_PLUGIN_PATH. Geant4 is not rebuilt: an arm differs from the reference in the
# CLHEP library that is preloaded.
#   ref, ref2   the CLHEP of the image (ref2 is the same again, for the error of the pairing)
#   flags       the same source with the flags of the stack and its own profile
#   patched     flags, with the patches of stack/patches/clhep
# Steps:
#   count    calls of the random engine per event (bench/telemetry/count_engine.cpp on the image's CLHEP)
#   build    instrumented builds, training on golden events 512 on, profile-guided builds, kept in C_CACHE as tar files;
#            with the tar files there, only unpacks them
#   screen   ref, flags, patched and ref2 side by side, 32 one-thread processes x 8 golden events each:
#            identity of all collections (bench/gate/bitwise.py) and paired CPU time
#   gate     C_GATE_ARM against ref at 16 x 16 x 16 on the DD4hep with a seed per event
#   pools    C_POOLS (arms joined by "+") one after the other at 16 x 16 x C_POOL_EVENTS, each alone on the node
# Outputs of the runs stay in G5_SCRATCH, which a job puts on the node.
res="${1:?result dir}"; shift
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
source "${G5_PROD_DIR:?}/bench/jobs/node_setup.sh"
export G5_MOUNTS="$G5_MOUNTS:$here"
src="${C_CLHEP_SRC:?unpacked CLHEP 2.4.7.2}"; cache="${C_CACHE:?}"
scr="$G5_SCRATCH/clhep"; gate="$G5_PROD_DIR/bench/gate"; so=libCLHEP-2.4.7.2.so
mkdir -p "$res" "$scr" "$cache" /tmp/g5install /tmp/g5build /tmp/g5src; cd "$scr" || exit 1
b=bo-pgo-tls-name; tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
[ -d "/tmp/g5install/$b-g4" ] || tar -xf "${G5_PROD_TAR:?}" -C /tmp/g5install || exit 1
[ -z "${G5_PROD_MT_TAR:-}" ] || [ -d "/tmp/g5install/$b-dd4hepmt" ] || tar -xf "$G5_PROD_MT_TAR" -C /tmp/g5install || exit 1
export G5_G4_PREFIX=/tmp/g5install/$b-g4 G5_DD4HEP_PREFIX=/tmp/g5install/$b-dd4hep
g4libs="$(ls $G5_G4_PREFIX/lib/libG4*.so | paste -sd:)"
opts=(--late-limit 25.5 --slab-walk both --null-field ECalBarrel,ECalEndcap,HCalBarrel,HCalEndcap,MuonSpectrometer)
{ echo "harness $(git -C "$G5_PROD_DIR" rev-parse HEAD)"; echo "scripts $(git -C "$here" rev-parse HEAD)$(git -C "$here" status --porcelain | head -1 | sed 's/.*/-dirty/')"
  sha256sum "$G5_PLUGIN_PATH"/*.so "$G5_PROD_TAR" "$here"/stack/patches/clhep/*.patch "$here/stack/build_clhep.sh"; echo "host $(hostname)"; } >> "$res/code.txt"

base="-march=x86-64 -mtune=generic -fno-semantic-interposition -fvisibility-inlines-hidden -fno-plt -ftls-model=initial-exec"
clhep_build() { # clhep_build <arm> gen|use
    local t="clhep-$1" f="-fprofile-generate -fprofile-update=atomic"
    [ "$2" = use ] && f="-fprofile-use -fprofile-correction -Wmissing-profile"
    if [ ! -d "/tmp/g5src/$t" ]; then
        local p=(); [ "$1" = patched ] && p=("$here"/stack/patches/clhep/*.patch)
        "$here/stack/patch_source.sh" "$src" "/tmp/g5src/$t" "${p[@]}" || return 1
    fi
    G5_CXX_FLAGS="$base $f" G5_LD_FLAGS="-Wl,-Bsymbolic-functions" G5_CMAKE_EXTRA="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON" \
        G5_G4_PREFIX="" G5_DD4HEP_PREFIX="" inimage "$here/stack/build_clhep.sh" "/tmp/g5src/$t" "/tmp/g5build/$t" "/tmp/g5install/$t-$2" \
        > "$res/build_$1_$2.log" 2>&1
}
preload() { # preload <arm>
    case "$1" in ref*) echo "$g4libs:$tbb" ;; *-gen) echo "/tmp/g5install/clhep-$1/lib/$so:$g4libs:$tbb" ;;
        *) echo "/tmp/g5install/clhep-$1-use/lib/$so:$g4libs:$tbb" ;; esac
}
pool() { # pool <tag> <arm> <bench.py arguments>
    local tag="$1" arm="$2" d; shift 2
    G5_PRELOAD="${extra_preload:+$extra_preload:}$(preload "$arm")" bench throughput --input "$G5_INPUT" --result "$res/$tag.json" \
        --out-dir "$scr/$tag" "${opts[@]}" --steering-arg=--dump-maps --steering-arg="$scr/maps_$tag.txt" "$@" --label "clhep $tag" > "$res/$tag.log" 2>&1
    mkdir -p "$res/plugin_$tag"; for d in "$scr/$tag"/w*/; do cp "$d/bench.json" "$res/plugin_$tag/$(basename "$d").json"; done
    grep -h "G5_WINDOW\|G5_SLAB_WALK [gn]\|G5_ALLOCATOR\|G5_ENGINE\|G5_DDSIM_DONE" "$scr/$tag"/w*/log.txt | cut -c1-300 > "$res/logs_$tag.txt"
    grep -h CLHEP "$scr/maps_$tag.txt" | grep -o '/.*' | sort -u > "$res/clhep_$tag.txt"
    python3 -c 'import json,sys; sys.exit(0 if json.load(open(sys.argv[1]))["pool"]["all_ok"] is True else 1)' "$res/$tag.json" \
        || { stamp "pool $tag failed"; return 1; }
    # The pool must have run on the CLHEP of its arm, and on no other.
    case "$arm" in ref*) [ "$(grep -c . "$res/clhep_$tag.txt")" = 1 ] && grep -q "^/spack/.*/$so\$" "$res/clhep_$tag.txt" ;;
        *) [ "$(cat "$res/clhep_$tag.txt")" = "$(preload "$arm" | cut -d: -f1)" ] ;; esac \
        || { stamp "pool $tag: unexpected CLHEP: $(cat "$res/clhep_$tag.txt")"; return 1; }
    stamp "pool $tag: arm $arm, $(grep -c "G5_DDSIM_DONE rc=0" "$res/logs_$tag.txt") workers ended well"
}
digest() { # digest <tag>: fingerprint of every event and collection
    inimage bash -c 'set -e; ls "$0"/*/edm4hep.root | xargs -P 32 -I{} sh -c "python3 $1/bitwise.py fingerprint {} -o {}.fp.json >/dev/null"
        python3 $1/bitwise.py merge $(ls "$0"/*/edm4hep.root.fp.json | sort) -o "$2"' "$scr/$1" "$gate" "$res/fingerprint_$1.json" || return 1
    stat -c '%s %n' "$scr/$1"/*/edm4hep.root > "$res/output_bytes_$1.txt"
}
compare() { # compare <reference tag> <candidate tag> <events>
    local v; v="$(inimage python3 "$gate/bitwise.py" compare "$res/fingerprint_$1.json" "$res/fingerprint_$2.json" --json "$res/bitwise_$1_vs_$2.json" | tail -1)"
    python3 -c 'import json,sys; sys.exit(0 if json.load(open(sys.argv[1]))["events_compared"] == int(sys.argv[2]) else 1)' \
        "$res/bitwise_$1_vs_$2.json" "$3" || v="gate incomplete"
    echo "$1 vs $2: $v" | tee -a "$res/identity.txt"
    [ "$v" = BIT-IDENTICAL ]
}
cores() { seq "$1" 4 $((${C_CORES:-128} - 1)) | paste -sd,; }  # every fourth core of both sockets
sp="${C_SERIAL_PROCS:-32}"; se="${C_SERIAL_EVENTS:-8}"; arms="${C_SCREEN:-ref flags patched ref2}"

for step in "$@"; do stamp "step $step"; case "$step" in
count)
    inimage g++ -O2 -shared -fPIC -o "$scr/libcount_engine.so" "$here/bench/telemetry/count_engine.cpp" -ldl || exit 1
    extra_preload="$scr/libcount_engine.so" pool count ref --procs "$sp" --threads 1 --events-per-proc "$se" --seed 1001 --pin compact --core-list "$(cores 0)" || exit 1
    grep G5_ENGINE "$res/logs_count.txt" | head -3 ;;
build)
    sum="$({ cat "$here"/stack/patches/clhep/*.patch "$here/stack/build_clhep.sh"; echo "$base $G5_PROD_TAR $sp ${C_TRAIN_EVENTS:-2}"
        sed -n 's/^G5_IMAGE_DIGEST=//p' "$here/stack/image.env"; (cd "$src" && tar --sort=name --mtime=@0 --owner=0 --group=0 -cf - .); } | sha256sum | cut -c1-12)"; tarf="$cache/clhep-$sum.tar"
    if [ -f "$tarf" ]; then tar -xf "$tarf" -C /tmp/g5install || exit 1; echo "from $tarf" >> "$res/code.txt"; else
        for a in flags patched; do clhep_build $a gen || { stamp "build $a gen failed"; exit 1; }; done
        k=0; pids=""; for a in flags patched; do
            pool "train_$a" "$a-gen" --procs "$sp" --threads 1 --events-per-proc "${C_TRAIN_EVENTS:-2}" --first-event 512 --seed 5001 --pin compact --core-list "$(cores $k)" &
            pids="$pids $!"; k=$((k + 1)); done
        for p in $pids; do wait "$p" || { stamp "training failed"; exit 1; }; done
        for a in flags patched; do
            t="clhep-$a"; [ "$(grep -c "G5_DDSIM_DONE rc=0" "$res/logs_train_$a.txt")" = "$sp" ] || { stamp "training $a failed"; exit 1; }
            # GCC looks for the profile of an object at its own path: the second build uses the same directory, empty
            # but for the profile files.
            mv "/tmp/g5build/$t" "/tmp/g5build/$t.gen" && mkdir "/tmp/g5build/$t" || exit 1
            ( cd "/tmp/g5build/$t.gen" && find . -name '*.gcda' | sort > "$res/profile_files_$a.txt" && tar -cf "$scr/profile_$a.tar" -T "$res/profile_files_$a.txt" ) || exit 1
            tar -xf "$scr/profile_$a.tar" -C "/tmp/g5build/$t" && clhep_build $a use || { stamp "build $a use failed"; exit 1; }
            echo "$a: $(wc -l < "$res/profile_files_$a.txt") profile files, sha256 $(sha256sum "$scr/profile_$a.tar" | cut -c1-12); profile missing for $(grep -o "/CLHEP.dir/[^ ]*gcda" "$res/build_${a}_use.log" | sort -u | wc -l) objects of the library" | tee -a "$res/code.txt"
            ! grep -q "/CLHEP.dir/[^ ]*gcda.*not found" "$res/build_${a}_use.log" || { stamp "$a: objects without a profile"; exit 1; }
            cp "$scr/profile_$a.tar" "$cache/profile-$a-$sum.tar"
        done
        tar -cf "$tarf.tmp" -C /tmp/g5install clhep-flags-use clhep-patched-use && mv "$tarf.tmp" "$tarf"
    fi
    # Every symbol that Geant4, DD4hep and the plugin take from CLHEP must be there.
    for a in flags patched; do
        inimage bash -c 'export LD_PRELOAD="$0"; for f in "$G5_G4_PREFIX"/lib/libG4*.so "$G5_DD4HEP_PREFIX"/lib/libDDG4*.so "$G5_PLUGIN_PATH"/*.so; do ldd -r "$f" 2>&1 | grep "undefined symbol.*CLHEP"; done | sort -u' \
            "/tmp/g5install/clhep-$a-use/lib/$so" > "$res/undefined_$a.txt"
        stamp "$a: $(wc -l < "$res/undefined_$a.txt") undefined CLHEP symbols"; [ ! -s "$res/undefined_$a.txt" ] || exit 1
    done ;;
screen)
    k=0; pids=""; for a in $arms; do
        pool "screen_$a" "$a" --procs "$sp" --threads 1 --events-per-proc "$se" --seed 1001 --pin compact --core-list "$(cores $k)" --keep-output &
        pids="$pids $!"; k=$((k + 1)); done
    for p in $pids; do wait "$p" || { stamp "screen failed"; exit 1; }; done
    for a in $arms; do
        [ "$(grep -c "G5_DDSIM_DONE rc=0" "$res/logs_screen_$a.txt")" = "$sp" ] || { stamp "screen $a failed"; exit 1; }
        digest "screen_$a" || exit 1; done
    for a in $arms; do [ "$a" = ref ] && continue
        compare screen_ref "screen_$a" $((sp * se)) || differ=1
        python3 "$G5_PROD_DIR/bench/paired_timing.py" "$res/plugin_screen_ref" "$res/plugin_screen_$a" --json "$res/timing_$a.json" > /dev/null || exit 1
        python3 -c 'import json,sys; t=json.load(open(sys.argv[1]))["loop"]; print(sys.argv[2], "against ref: log ratio", t["mean_log_ratio"], "+-", t["stderr_log_ratio"], "pairs", t["pairs"])' "$res/timing_$a.json" "$a" | tee -a "$res/timing.txt"
    done
    [ -z "${differ:-}" ] || { stamp "screen: output differs"; exit 1; } ;;
gate)
    g="${C_GATE_ARM:?}"; gp="${C_GATE_PROCS:-16}"; gt="${C_GATE_THREADS:-16}"; ge="${C_GATE_EVENTS:-16}"
    dd="$G5_DD4HEP_PREFIX"; export G5_DD4HEP_PREFIX="/tmp/g5install/$b-dd4hepmt"
    for a in ref "$g"; do pool "gate_$a" "$a" --procs "$gp" --threads "$gt" --events-per-proc "$ge" --seed 1001 --keep-output && digest "gate_$a" || exit 1; done
    export G5_DD4HEP_PREFIX="$dd"
    compare gate_ref "gate_$g" $((gp * ge)) || { stamp "gate: output differs"; exit 1; } ;;
pools)
    n=0; for a in $(echo "${C_POOLS:?}" | tr + ' '); do n=$((n + 1))
        pool "pool${n}_$a" "$a" --procs "${C_POOL_PROCS:-16}" --threads "${C_POOL_THREADS:-16}" --events-per-proc "${C_POOL_EVENTS:-128}" --same-events --seed 3001 || exit 1; done ;;
*) stamp "unknown step $step"; exit 2 ;;
esac; done
stamp "job done"
