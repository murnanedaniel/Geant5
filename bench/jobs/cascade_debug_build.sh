#!/usr/bin/env bash
# One node: the official Geant4 build again, with -g added, so that profiles of the official libraries can be read with inline frames
# (docs/benchmarks/bertini_capture.md). Same source, patches, directories, compiler profile and flags as the build of job 63025169
# (bench/jobs/retrain_node.sh, step build). The code sections of every library are compared with those of the official build.
#   cascade_debug_build.sh <result dir> <output tar>
# Needs T_TAR (the official build), T_PROFILE (its profile tar), G5_SOURCES.
set -uo pipefail
res="${1:?result dir}"; out="${2:?output tar}"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res" "${G5_SCRATCH:?}"; res="$(cd "$res" && pwd)"
export G5_NO_G4DATA=1; source "$here/bench/jobs/node_setup.sh"
mkdir -p "$G5_G4DATA"   # stack/run_in_image.sh mounts it even when no data is staged
: "${T_TAR:?}" "${T_PROFILE:?}"
stop() { stamp "STOPPED: $*"; exit 1; }
[ ! -e "$out" ] || stop "$out exists"
I=/tmp/g5install S=/tmp/g5src B=/tmp/g5build NEW=bo-pgo3
for p in $S/$NEW-g4 $S/$NEW-x $B/$NEW-g4 $I/$NEW-g4; do [ ! -e "$p" ] || stop "$p is left from an earlier run"; done
mkdir -p $I $S/$NEW-x $B /tmp/g5official
common="-march=x86-64 -mtune=generic -fno-semantic-interposition -fvisibility-inlines-hidden -fno-plt"
use_flags="$common -fprofile-use -fprofile-correction -Wmissing-profile -Wno-error=coverage-mismatch"
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; hostname; sha256sum "$T_TAR" "$T_PROFILE" "${G5_SOURCES:?}/geant4.tar.gz" "$here"/stack/patches/geant4/*.patch; } > "$res/code_$(hostname).txt"
t0=$SECONDS
tar -xzf "$G5_SOURCES/geant4.tar.gz" -C $S/$NEW-x && "$here/stack/patch_source.sh" $S/$NEW-x/geant4-v11.3.2 $S/$NEW-g4 "$here"/stack/patches/geant4/*.patch > "$res/patch.log" 2>&1 || stop "source"
tar -xf "$T_PROFILE" -C $B $NEW-g4 || stop "profile"
export G5_BUILD_JOBS=128 G5_LD_FLAGS="-Wl,-Bsymbolic-functions" G5_CXX_FLAGS="$use_flags -g"
export G5_CMAKE_EXTRA="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON -DGEANT4_BUILD_TLS_MODEL=initial-exec -DDD4HEP_IGNORE_GEANT4_TLS=True"
inimage "$here/stack/build_geant4.sh" $S/$NEW-g4 $B/$NEW-g4 $I/$NEW-g4 > "$res/build_g4.log" 2>&1 || { tail -20 "$res/build_g4.log"; stop "Geant4"; }
stamp "built after $((SECONDS - t0)) s; $(grep -o "[^ ]*\.gcda[^ ]* profile count data file not found" "$res/build_g4.log" | sort -u | wc -l) objects without a profile"
tar -xf "$T_TAR" -C /tmp/g5official $NEW-g4/lib || stop "official build"
# Code and data sections of every library: equal bytes, or the profiles are read without inline frames.
python3 - "$I/$NEW-g4/lib" "/tmp/g5official/$NEW-g4/lib" > "$res/sections.txt" <<'PY' || stop "section comparison: $(tail -1 "$res/sections.txt")"
import glob, hashlib, os, subprocess, sys, tempfile
new, old = sys.argv[1:3]
bad = 0
for f in sorted(glob.glob(os.path.join(old, "libG4*.so"))):
    g = os.path.join(new, os.path.basename(f))
    for sec in (".text", ".rodata", ".data.rel.ro", ".eh_frame"):
        h = []
        for lib in (f, g):
            with tempfile.NamedTemporaryFile() as t:
                r = subprocess.run(["objcopy", "-O", "binary", "--only-section=" + sec, lib, t.name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                h.append(hashlib.sha256(open(t.name, "rb").read()).hexdigest() if r.returncode == 0 else "missing")
        same = h[0] == h[1]
        bad += not same and sec != ".eh_frame"
        print("%s %s %s" % (os.path.basename(f), sec, "same" if same else "DIFFERENT"))
print("libraries with a different code or data section: %d" % bad)
sys.exit(bad > 0)
PY
grep -c "DIFFERENT" "$res/sections.txt" >/dev/null; stamp "$(tail -1 "$res/sections.txt")"
tar -cf "$out.part" -C $I $NEW-g4 && mv "$out.part" "$out" && sha256sum "$out" > "$res/debug_build.sha256" || stop "storing"
gzip -f "$res/build_g4.log"; stamp "done"
