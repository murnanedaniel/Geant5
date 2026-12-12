#!/usr/bin/env bash
# plugin_sections.sh <out dir>: the plugin of origin/main and of wp9/merge-check, built from the same source path and build directory with the
# official flags and the stored pgo3 profile; object files and sections of the library compared.
set -euo pipefail
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp9; X=$W/mergecheck; out="${1:?}"; mkdir -p "$out"
C=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp2/cache/builds; PROF=$C/profile-pgo3-008bdfc7b452.tar
B=$out/build; mkdir -p "$B"
[ -z "$(git -C $X status --porcelain)" ] || { echo "$X not clean"; exit 2; }
for arm in main merged; do
    if [ $arm = main ]; then git -C $X checkout -q --detach origin/main; else git -C $X checkout -q wp9/merge-check; fi
    git -C $X rev-parse HEAD > "$out/commit_$arm.txt"
    rm -rf "$B/bo-pgo3-plugin"; tar -xf $PROF -C "$B" --wildcards 'bo-pgo3-plugin/*'
    ( export G5_CXX_FLAGS="-march=x86-64 -mtune=generic -fno-semantic-interposition -fvisibility-inlines-hidden -fno-plt -fprofile-use -fprofile-correction -Wmissing-profile -Wno-error=coverage-mismatch" \
          G5_LD_FLAGS="-Wl,-Bsymbolic-functions" G5_CMAKE_EXTRA="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON" G5_PLUGIN_BUILD_DIR="$B/bo-pgo3-plugin"
      $X/stack/run_in_image.sh $X/bench/plugin/build.sh "$out/plugin_$arm" ) > "$out/build_$arm.log" 2>&1
    mkdir -p "$out/obj_$arm"; (cd "$B/bo-pgo3-plugin" && find . -name '*.o' | while read -r f; do cp "$f" "$out/obj_$arm/$(basename "$f")"; done)
    grep -c "coverage-mismatch\]" "$out/build_$arm.log" > "$out/mismatch_$arm.txt" || true
done
git -C $X checkout -q wp9/merge-check
$X/stack/run_in_image.sh python3 - "$out" > "$out/sections.txt" <<'PY'
import glob, hashlib, os, subprocess, sys, tempfile
out = sys.argv[1]; bad = 0
h = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
a = sorted(os.path.basename(p) for p in glob.glob(f"{out}/obj_main/*.o")); b = sorted(os.path.basename(p) for p in glob.glob(f"{out}/obj_merged/*.o"))
print("objects only in merged:", sorted(set(b) - set(a)) or "none"); print("objects only in main:", sorted(set(a) - set(b)) or "none")
bad += len(set(a) ^ set(b))
for o in a:
    if o in b:
        same = h(f"{out}/obj_main/{o}") == h(f"{out}/obj_merged/{o}"); bad += not same
        print(f"{o} object {'same' if same else 'DIFFERENT'}")
libs = [f"{out}/plugin_{x}/libGeant5Bench.so" for x in ("main", "merged")]
for sec in (".text", ".rodata", ".data.rel.ro", ".data", ".eh_frame", ".init_array", ".dynsym", ".dynstr"):
    hs = []
    for lib in libs:
        with tempfile.NamedTemporaryFile() as t:
            r = subprocess.run(["objcopy", "-O", "binary", "--only-section=" + sec, lib, t.name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            hs.append(h(t.name) if r.returncode == 0 else "missing")
    same = hs[0] == hs[1]; bad += not same
    print(f"libGeant5Bench.so {sec} {'same' if same else 'DIFFERENT'}")
print("library whole file", "same" if h(libs[0]) == h(libs[1]) else "different")
print("objects or sections that differ: %d" % bad)
PY
tail -1 "$out/sections.txt"
