#!/usr/bin/env bash
# One node: builds, identity and paired replay timing of the inner-loops arms (docs/benchmarks/bertini_inner_loops.md, measurements 2 to 5).
#   cascade_inner_ab.sh <result dir> <capture dir of step 1> <profile dir of step 1> <build store dir>
# 1. builds     with the official sources, patches, flags and compiler profile, at the paths of the official build:
#               probe (R and T, full profile) to find the translation units whose profile no longer fits; then A0 (no change, full
#               profile, code sections equal to the official build), A1 (no change, profile of the units U withheld), and R, T, RT
#               (patches of bench/cascade/patches/, profile of U withheld). U = the Bertini sources plus every unit the probe reports.
#               Gate: against A0, a build may add profile messages only for units in U.
# 2. replay     g5_cascade_replay rebuilt from this commit; the corpus and the timing set checked against the checksums of step 1;
#               every build replays all calls of the corpus in the original order and a shuffle, two repetitions each, all identical
# 3. events     A0 against A1, R, T, RT: 16 x 1 thread x 1 event (DD4hep of the official build), and 16 x 16 x 16 on the DD4hep
#               that seeds every event; bit-identical by input event
# 4. timing     for R, T and RT, 20 pairs of fresh processes of A1 and the arm on core 0, alternating which runs first, each pair on
#               its own shuffle of the 10,000 lowest-priority calls; one warm-up pass and I_TIMED timed passes per process
# T_TAR, T_PROFILE, T_PLUGIN, C_MT_TAR, G5_SOURCES, G5_INPUT, STEP1_SUMS (SHA256SUMS of the step 1 files).
set -uo pipefail
res="${1:?result dir}"; cap="${2:?capture dir}"; prof="${3:?profile dir}"; store="${4:?build store}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res" "$store" "${G5_SCRATCH:?}"; res="$(cd "$res" && pwd)"
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS G5_DD4HEP_PREFIX; export G5_REPO_DIR="$here"; source "$here/bench/jobs/node_setup.sh"
: "${T_TAR:?}" "${T_PROFILE:?}" "${T_PLUGIN:?}" "${C_MT_TAR:?}" "${G5_SOURCES:?}" "${G5_INPUT:?}" "${STEP1_SUMS:?}"
NT="${I_TIMED:-5}"; NPAIRS="${I_PAIRS:-20}"
stop() { stamp "STOPPED: $*"; stamp "STOPPED: $*" >&2; exit 1; }  # not tee /dev/stderr: it reopens and truncates the job log
# sort, comm and the Python lists must share one (bytewise) order; only there, since podman-hpc fails under LC_ALL=C
sort() { LC_ALL=C command sort "$@"; }; comm() { LC_ALL=C command comm "$@"; }
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
I=/tmp/g5install S=/tmp/g5src B=/tmp/g5build NEW=bo-pgo3 ARMS=/tmp/g5arms
for p in $S/$NEW-g4 $B/$NEW-g4 $I/$NEW-g4 $ARMS; do [ ! -e "$p" ] || stop "$p is left from an earlier run"; done
mkdir -p $I $S/$NEW-x $B $ARMS /tmp/g5official
scr="$(mktemp -d "$G5_SCRATCH/inner.XXXXXX")"
PR="$here/bench/cascade/patches"
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; hostname; sha256sum "$T_TAR" "$T_PROFILE" "$C_MT_TAR" "$G5_SOURCES/geant4.tar.gz" \
    "$here"/stack/patches/geant4/*.patch "$PR"/*.patch; } > "$res/code.txt"

# ---- 1. builds ----
common="-march=x86-64 -mtune=generic -fno-semantic-interposition -fvisibility-inlines-hidden -fno-plt"
export G5_BUILD_JOBS=128 G5_LD_FLAGS="-Wl,-Bsymbolic-functions" G5_CXX_FLAGS="$common -fprofile-use -fprofile-correction -Wmissing-profile -Wno-error=coverage-mismatch"
export G5_CMAKE_EXTRA="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON -DGEANT4_BUILD_TLS_MODEL=initial-exec -DDD4HEP_IGNORE_GEANT4_TLS=True"
tar -xzf "$G5_SOURCES/geant4.tar.gz" -C $S/$NEW-x || stop "source"
profmsgs() { # profmsgs <log>: the translation units with a profile message, one per line; a message belongs to the unit of the
             # last "Building CXX object" line before it, since a message on an inline function names the header
    zcat -f "$1" | python3 -c '
import re, sys
cur, out = None, set()
for l in sys.stdin:
    m = re.match(r"\[\d+/\d+\] Building CXX object source/CMakeFiles/[^/]+\.dir/(\S+)\.o$", l.strip())
    if m:
        cur = "/tmp/g5src/" + sys.argv[1] + "/source/" + m.group(1)
    elif re.search(r"\[-W(missing-profile|coverage-mismatch)\]|profile data may be|out of date", l):
        out.add(cur or "?")
print("\n".join(sorted(out)))' "$NEW-g4" | sed '/^$/d'
}
build() { # build <name> <withhold list or -> [patches...]: the install goes to $ARMS/<name>/$NEW-g4
    local name="$1" wh="$2"; shift 2; local t0=$SECONDS
    rm -rf -- "${S:?}/$NEW-g4" "${B:?}/$NEW-g4" "${I:?}/$NEW-g4"
    "$here/stack/patch_source.sh" $S/$NEW-x/geant4-v11.3.2 $S/$NEW-g4 "$here"/stack/patches/geant4/*.patch "$@" > "$res/patch_$name.log" 2>&1 || stop "patch $name"
    tar -xf "$T_PROFILE" -C $B $NEW-g4 || stop "profile $name"
    if [ "$wh" != - ]; then
        local n=0
        while read -r src; do
            rel="${src#/tmp/g5src/$NEW-g4/source/}"
            for g in $B/$NEW-g4/source/CMakeFiles/*.dir/"$rel".gcda; do [ -e "$g" ] && rm -f -- "$g" && n=$((n + 1)); done
        done < "$wh"
        echo "$n" > "$res/withheld_$name.txt"
    fi
    inimage "$here/stack/build_geant4.sh" $S/$NEW-g4 $B/$NEW-g4 $I/$NEW-g4 > "$res/build_$name.log" 2>&1 || { tail -20 "$res/build_$name.log"; stop "build $name"; }
    mkdir -p $ARMS/$name && mv $I/$NEW-g4 $ARMS/$name/ || stop "moving $name"
    profmsgs "$res/build_$name.log" > "$res/profmsgs_$name.txt"
    gzip -f "$res/build_$name.log"
    stamp "build $name after $((SECONDS - t0)) s: $(wc -l < "$res/profmsgs_$name.txt") units with a profile message"
}
build A0 -
tar -xf "$T_TAR" -C /tmp/g5official $NEW-g4/lib || stop "official build"
python3 - "$ARMS/A0/$NEW-g4/lib" "/tmp/g5official/$NEW-g4/lib" > "$res/sections_A0.txt" <<'PY' || stop "A0 sections: $(tail -1 "$res/sections_A0.txt")"
import glob, hashlib, os, subprocess, sys, tempfile
new, old = sys.argv[1:3]
bad = 0
for f in sorted(glob.glob(os.path.join(old, "libG4*.so"))):
    g = os.path.join(new, os.path.basename(f))
    for sec in (".text", ".rodata", ".data.rel.ro"):
        h = []
        for lib in (f, g):
            with tempfile.NamedTemporaryFile() as t:
                r = subprocess.run(["objcopy", "-O", "binary", "--only-section=" + sec, lib, t.name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                h.append(hashlib.sha256(open(t.name, "rb").read()).hexdigest() if r.returncode == 0 else "missing")
        bad += h[0] != h[1]
        print("%s %s %s" % (os.path.basename(f), sec, "same" if h[0] == h[1] else "DIFFERENT"))
print("libraries with a different code or data section: %d" % bad)
sys.exit(bad > 0)
PY
stamp "A0: $(tail -1 "$res/sections_A0.txt")"
build probe - "$PR/inner_R.patch" "$PR/inner_T.patch"
{ ls $S/$NEW-x/geant4-v11.3.2/source/processes/hadronic/models/cascade/cascade/src/*.cc | sed "s|^$S/$NEW-x/geant4-v11.3.2|/tmp/g5src/$NEW-g4|"
  comm -13 "$res/profmsgs_A0.txt" "$res/profmsgs_probe.txt"; } | sort -u > "$res/withhold.txt"
stamp "U: $(wc -l < "$res/withhold.txt") units"
rm -rf -- "${ARMS:?}/probe"
build A1 "$res/withhold.txt"
build R "$res/withhold.txt" "$PR/inner_R.patch"
build T "$res/withhold.txt" "$PR/inner_T.patch"
build RT "$res/withhold.txt" "$PR/inner_R.patch" "$PR/inner_T.patch"
for a in A1 R T RT; do
    extra="$(comm -13 "$res/profmsgs_A0.txt" "$res/profmsgs_$a.txt" | comm -23 - "$res/withhold.txt")"
    [ -z "$extra" ] || { echo "$extra" > "$res/gate_$a.txt"; stop "gate $a: profile messages outside U: $(echo "$extra" | head -3)"; }
done
stamp "gate: every build adds profile messages only inside U"
for a in R T RT; do tar -cf "$store/inner_$a.tar.part" -C $ARMS/$a $NEW-g4 && mv "$store/inner_$a.tar.part" "$store/inner_$a.tar"; done
(cd "$store" && sha256sum inner_*.tar) > "$res/stored_builds.sha256"
rm -rf -- "${S:?}/$NEW-g4" "${B:?}/$NEW-g4"

# ---- 2. replay identity ----
for t in "$T_TAR" "$C_MT_TAR"; do for d in $(tar -tf "$t" | cut -d/ -f1 | sort -u); do [ -d "$I/$d" ] || tar -xf "$t" -C "$I" "$d" || stop "unpacking"; done; done
DDP="$I/$NEW-dd4hep"; DDMT="$I/$(tar -tf "$C_MT_TAR" | cut -d/ -f1 | sort -u)"
stamp "replay build"
export G5_G4_PREFIX="$I/$NEW-g4"
C="$res/cascade_lib"; inimage "$here/bench/cascade/build.sh" "$C" "$scr/cbuild" > "$res/replay_build.log" 2>&1 || { tail -20 "$res/replay_build.log"; stop "replay build"; }
sha256sum "$C"/* >> "$res/code.txt"
corpus="$cap/corpus.bin"; lowest="$prof/lowest.bin"; man="$(ls "$cap/cap_t3_record"/manifest_*.txt | head -1)"
want() { grep "  \./$1\$" "$STEP1_SUMS" | cut -d' ' -f1; }
[ "$(sha256sum < "$corpus" | cut -d' ' -f1)" = "$(want 63038485/corpus.bin)" ] || stop "corpus checksum"
[ "$(sha256sum < "$lowest" | cut -d' ' -f1)" = "$(want 63059903/lowest.bin)" ] || stop "timing set checksum"
[ "$(sha256sum < "$man" | cut -d' ' -f1)" = "$(want "63038485/cap_t3_record/$(basename "$man")")" ] || stop "manifest checksum"
ncorpus=$(($(wc -l < "$cap/corpus.csv") - 1)); nlowest=$(($(wc -l < "$prof/lowest.csv") - 1))
replay() { # replay <arm> <corpus> <order> <repeat> <warm> [times file]: the summary line; stops on any difference
    local a="$1" lib="$ARMS/$1/$NEW-g4/lib"
    local out="$scr/replay_$1_$$.csv"
    G5_G4_PREFIX="${lib%/lib}" G5_PRELOAD="$tbb" \
        taskset -c 0 "$here/stack/run_in_image.sh" "$C/g5_cascade_replay" run "$man" "$2" "$3" "$4" "$5" ${6:+"$6"} > "$out" 2> "$scr/replay_err.txt"
    local rc=$? s; s="$(grep -h "^# SUMMARY" "$out")"
    [ "$(grep -h "^# library" "$out")" = "# library $lib/libG4processes.so" ] || stop "replay $a: other Geant4 libraries ($(grep -h "^# library" "$out"))"
    [ $rc = 0 ] && echo "$s" | grep -q " differ=0 " || { grep -h "STOPPED\|^# record" "$out" | head -5; stop "replay $a $3: $s"; }
    echo "$s"
}
for a in A0 A1 R T RT; do
    for o in original shuffle:11; do
        s="$(replay $a "$corpus" $o 2 0)" || exit 1
        echo "$a $s" >> "$res/replay_identity.txt"
        echo "$s" | grep -q " records=$ncorpus calls=$ncorpus " || stop "replay $a: not all $ncorpus records"
    done
done
stamp "replay identity: all $ncorpus calls identical in two orders, two repetitions, for A0 A1 R T RT"

# ---- 3. full events ----
export G5_PLUGIN_PATH="$T_PLUGIN"
opts=(--slab-walk both --steering-arg=--electron-manager --steering-arg=lean --steering-arg=--zero-field --steering-arg=on
      --steering-arg=--constant-field --steering-arg=on --steering-arg=--ui "--steering-arg=/run/eventModulo~1"
      --late-limit 25.5 --readout-window 25 --steering-arg=--late-finish --steering-arg=hit
      --steering-arg=--em-settings --steering-arg=deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3)
pool() { # pool <tag> <arm> <procs> <threads> <events> [bench options]
    local t="$1" a="$2" p="$3" w="$4" n="$5"; shift 5
    export G5_G4_PREFIX="$ARMS/$a/$NEW-g4"; local preload; preload="$(ls "$G5_G4_PREFIX"/lib/libG4*.so | paste -sd:):$tbb"
    stamp "pool $t: $a, $p x $w x $n"
    G5_PRELOAD="$preload" bench throughput --input "$G5_INPUT" --same-events --result "$res/pool_$t.json" --out-dir "$scr/$t" --procs "$p" --threads "$w" \
        --events-per-proc "$n" --seed 3001 --pin compact "${opts[@]}" "$@" --label "inner $t" > "$res/pool_$t.log" 2>&1
    (cd "$scr/$t" && grep -HE "G5_(LIBS|DDSIM_DONE|EM_SETTINGS stopped)" w*/log.txt) | cut -c1-300 > "$res/logs_$t.txt"
    python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["pool"]["all_ok"] is not True)' "$res/pool_$t.json" || { tail -qn 3 "$scr/$t"/w*/log.txt | head -20; stop "pool $t failed"; }
    [ "$(grep -c "G5_LIBS geant4=$G5_G4_PREFIX/lib dd4hep=$G5_DD4HEP_PREFIX/lib" "$res/logs_$t.txt")" = "$p" ] || stop "pool $t: other libraries"
    [ "$(grep -lE "G5_EM_SETTINGS stopped_when_made=[1-9]" "$scr/$t"/w*/log.txt | wc -l)" = "$p" ] || stop "pool $t: the drop did not act in every process"
}
fingerprint() { # fingerprint <tag>: all events of the pool, then its edm4hep files are removed
    local t="${1:?}"
    inimage bash -c 'set -o pipefail; ls "$0"/*/edm4hep.root | xargs -P 32 -I{} sh -c "python3 $1/bitwise.py fingerprint {} -o {}.fp.json > /dev/null" \
        && python3 $1/bitwise.py merge "$0"/*/edm4hep.root.fp.json -o "$2"' "$scr/$t" "$here/bench/gate" "$scr/fp_$t.json" && [ -s "$scr/fp_$t.json" ] || stop "$t: no fingerprint"
    rm -f -- "${scr:?}/${t:?}"/*/edm4hep.root
}
same() { # same <a> <b> <events>
    inimage python3 "$here/bench/gate/bitwise.py" compare "$scr/fp_$1.json" "$scr/fp_$2.json" --json "$res/bitwise_$1_$2.json" > "$res/bitwise_$1_$2.txt" 2>&1 || stop "$2 differs from $1: $(tail -1 "$res/bitwise_$1_$2.txt")"
    python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["events_compared"] != int(sys.argv[2]))' "$res/bitwise_$1_$2.json" "$3" || stop "$1 $2: not all $3 events compared"
    stamp "identity $1 $2: $3 events, $(tail -1 "$res/bitwise_$1_$2.txt")"
}
export G5_DD4HEP_PREFIX="$DDP"
for a in A0 A1 R T RT; do pool id1_$a $a 16 1 1 --keep-output; fingerprint id1_$a; done
for a in A1 R T RT; do same id1_A0 id1_$a 16; done
export G5_DD4HEP_PREFIX="$DDMT"
for a in A0 A1 R T RT; do pool idmt_$a $a 16 16 16 --keep-output; fingerprint idmt_$a; done
for a in A1 R T RT; do same idmt_A0 idmt_$a 256; done
unset G5_DD4HEP_PREFIX G5_PLUGIN_PATH

# ---- 4. timing ----
stamp "timing: $NPAIRS pairs per arm, 1 warm-up and $NT timed passes of $nlowest calls per process"
echo "arm,pair,first,order,cpu_ns_A1,cpu_ns_arm" > "$res/timing.csv"
mkdir -p "$res/times"
for a in R T RT; do
    for k in $(seq 1 "$NPAIRS"); do
        o="shuffle:$((1000 + k))"
        if [ $((k % 2)) = 1 ]; then first=A1; second=$a; else first=$a; second=A1; fi
        declare -A c=()
        for b in $first $second; do
            s="$(replay $b "$lowest" "$o" $((NT + 1)) 1 "$res/times/${a}_${k}_$b.csv")" || exit 1
            echo "$s" | grep -q " records=$nlowest calls=$nlowest " || stop "timing $a $k $b: not all calls"
            c[$b]="$(echo "$s" | grep -oE "cpu_ns_timed=[0-9]+" | cut -d= -f2)"
        done
        echo "$a,$k,$first,$o,${c[A1]},${c[$a]}" >> "$res/timing.csv"
    done
    stamp "timing $a done"
done
xz -T 8 "$res"/times/*.csv
python3 "$here/bench/cascade/inner_ab.py" "$res/timing.csv" --times "$res/times" --json "$res/inner_ab.json" | tee "$res/inner_ab.txt"
stamp "node done"
