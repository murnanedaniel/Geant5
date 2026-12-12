#!/usr/bin/env bash
# One node: the compiler profile of the benchmark plugin trained again, with the Geant4 and DD4hep build and its profile left as they are,
# then the new plugin against a reference plugin (docs/benchmarks/plugin_retrain.md).
#   plugin_retrain_node.sh <result dir>
# R_BUILD_TAR and R_MT_TAR: the official build and its DD4hep with a seed per event (tars of /tmp/g5install). R_REF_PLUGIN: the plugin to
# time against. R_TRAIN_INPUT: events for the training run that are in no timing pool and no identity test. G5_INPUT: the golden events.
# The plugin is built from the fixed source path of bench/plugin/build.sh and in the build directory below, both times; GCC finds the
# profile of an object by the path of its build directory, and that of functions in anonymous namespaces also by the path of the source.
# A later build with the stored profile (profile-plugin.tar, extracted into /tmp/g5build) must use the same build directory and flags.
# Steps: instrumented build, training run (128 x 2, 4 events per process, official options), build with the profile (build.sh stops it if
# a hot function has no usable profile), pools of 64 events per process at 16 x 16 in the order R N N R N R R N, and 256 golden events of
# both plugins compared bit for bit (DD4hep with a seed per event).
set -uo pipefail   # each step checks its own status and stops the job
out="${1:?result dir}"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)" || exit 1
mkdir -p "$out" "${G5_SCRATCH:?}" && out="$(cd "$out" && pwd)" && [ -n "$out" ] || { echo "cannot make the result dir $1" >&2; exit 1; }
: "${R_BUILD_TAR:?}" "${R_MT_TAR:?}" "${R_REF_PLUGIN:?}" "${R_TRAIN_INPUT:?}" "${G5_INPUT:?}"
source "$here/bench/jobs/node_setup.sh"
stop() { stamp "STOPPED: $*"; exit 1; }
unset G5_ALLOW_MISSING_PROFILE
scr="$(mktemp -d "$G5_SCRATCH/plugin_retrain.XXXXXX")" && [ -d "$scr" ] || stop "scratch folder"
trap 'rm -rf "${scr:?}"' EXIT   # only this is removed, never G5_SCRATCH
[ ! -e "$out/pool_train.json" ] && [ ! -e "$out/timing.json" ] || stop "$out holds results of an earlier run"
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; } > "$out/commit.txt"
I=/tmp/g5install PB=/tmp/g5build/bo-pgo4-plugin
own=("$I/bo-pgo3-g4" "$I/bo-pgo3-dd4hep" "$I/bo-pgo3-dd4hepmt")   # what the two tars unpack; only these are removed at the end
for p in "${own[@]}" "$PB"; do [ ! -e "$p" ] || stop "$p is left from an earlier run"; done
mkdir -p $I
common="-march=x86-64 -mtune=generic -fno-semantic-interposition -fvisibility-inlines-hidden -fno-plt"
plugin() { # plugin <install dir> <flags> <log>: against the Geant4 and DD4hep of the image, as in retrain_node.sh
    ( unset G5_G4_PREFIX G5_DD4HEP_PREFIX G5_PRELOAD G5_PLUGIN_PATH
      export G5_CXX_FLAGS="$2" G5_LD_FLAGS="-Wl,-Bsymbolic-functions" G5_CMAKE_EXTRA="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON" G5_PLUGIN_BUILD_DIR=$PB
      inimage "$here/bench/plugin/build.sh" "$1" ) > "$3" 2>&1
}
[ "$( (tar -tf "$R_BUILD_TAR"; tar -tf "$R_MT_TAR") | cut -d/ -f1 | sort -u | paste -sd' ')" = "bo-pgo3-dd4hep bo-pgo3-dd4hepmt bo-pgo3-g4" ] \
    || stop "the tars hold other folders than ${own[*]}"
tar -xf "$R_BUILD_TAR" -C $I && tar -xf "$R_MT_TAR" -C $I || stop "unpacking the build"
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
export G5_G4_PREFIX=$I/bo-pgo3-g4 G5_PRELOAD="$(ls $I/bo-pgo3-g4/lib/libG4*.so | paste -sd:):$tbb"
off=(--slab-walk both --steering-arg=--electron-manager --steering-arg=lean --steering-arg=--zero-field --steering-arg=on --steering-arg=--constant-field --steering-arg=on
     --steering-arg=--ui --steering-arg=/run/eventModulo~1 --late-limit 25.5 --readout-window 25 --steering-arg=--late-finish --steering-arg=hit
     --steering-arg=--em-settings --steering-arg=deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3)
# 1. instrumented plugin, training run, profile
plugin "$scr/gen" "$common -fprofile-generate -fprofile-update=atomic" "$out/build_gen.log" || stop "instrumented build"
(cd /tmp/g5build && find bo-pgo4-plugin -name '*.gcda' -delete) || stop "counts of the build itself"
G5_PLUGIN_PATH="$scr/gen" G5_DD4HEP_PREFIX=$I/bo-pgo3-dd4hep bench throughput --input "$R_TRAIN_INPUT" --result "$out/pool_train.json" \
    --out-dir "$scr/train" --procs 128 --threads 2 --pin compact --events-per-proc 4 --seed 5001 "${off[@]}" --label "plugin profile training" > "$out/pool_train.log" 2>&1 || stop "training run"
python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["pool"]["all_ok"] is not True)' "$out/pool_train.json" || stop "training run"
rm -rf "$scr/train"
(cd /tmp/g5build && find bo-pgo4-plugin -name '*.gcda' | sort > "$out/profile_files.txt" && tar -cf "$out/profile-plugin.tar" -T "$out/profile_files.txt") || stop "profile"
sha256sum "$out/profile-plugin.tar" > "$out/profile.sha256"
stamp "trained: $(wc -l < "$out/profile_files.txt") files with counts"
# 2. the plugin with the new profile, in the same build directory
plugin "$out/plugin" "$common -fprofile-use -fprofile-correction -Wmissing-profile -Wno-error=coverage-mismatch" "$out/build_use.log" || { tail -5 "$out/build_use.log"; stop "build with the profile"; }
echo "use: $(grep -c 'not found in profile data' "$out/build_use.log") without profile, $(grep -c 'coverage-mismatch\]' "$out/build_use.log") mismatch, guard lines: $(grep -c 'PROFILE GUARD' "$out/build_use.log")" | tee "$out/warnings.txt"
head -1 "$out/commit.txt" > "$out/plugin/commit.txt"; sha256sum "$R_REF_PLUGIN"/*.so "$out/plugin"/*.so > "$out/plugins.sha256"
# 3. timing and identity
pool() { # pool <tag> <plugin> <dd4hep> <more options>
    local t=$1 p=$2 d=$3; shift 3
    G5_PLUGIN_PATH=$p G5_DD4HEP_PREFIX=$d bench throughput --input "$G5_INPUT" --result "$out/pool_$t.json" --out-dir "$scr/$t" --procs 16 --threads 16 \
        --pin compact "${off[@]}" "$@" > "$out/pool_$t.log" 2>&1 || stop "pool $t"
    (cd "$scr/$t" && grep -H "G5_ELECTRON_MANAGER\|G5_DDSIM_DONE\|G5_LIBS" w*/log.txt) > "$out/logs_$t.txt"
    python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["pool"]["all_ok"] is not True)' "$out/pool_$t.json" || stop "pool $t"
    stamp "$t $(python3 -c 'import json,sys; p=json.load(open(sys.argv[1]))["pool"]; print("ok=%s node_ms=%.2f" % (p["all_ok"], p["node_ms_per_event_steady"]))' "$out/pool_$t.json")"
}
k=0; for a in R N N R N R R N; do
    k=$((k + 1)); [ $a = R ] && p="$R_REF_PLUGIN" || p="$out/plugin"
    pool "t${k}_$a" "$p" $I/bo-pgo3-dd4hep --events-per-proc 64 --same-events --seed 3001; rm -rf "$scr/t${k}_$a"
done
for a in R N; do [ $a = R ] && p="$R_REF_PLUGIN" || p="$out/plugin"
    pool "id_$a" "$p" $I/bo-pgo3-dd4hepmt --events-per-proc 16 --seed 118701 --keep-output
    inimage bash -c 'set -o pipefail; ls "$0"/*/edm4hep.root | xargs -P 16 -I{} sh -c "python3 $1/bitwise.py fingerprint {} -o {}.fp.json > /dev/null" \
        && python3 $1/bitwise.py merge "$0"/*/edm4hep.root.fp.json -o "$2"' "$scr/id_$a" "$here/bench/gate" "$out/fp_$a.json" || stop "fingerprints"
done
inimage python3 "$here/bench/gate/bitwise.py" compare "$out/fp_R.json" "$out/fp_N.json" --json "$out/bitwise.json" > "$out/bitwise.txt" 2>&1 || { tail -3 "$out/bitwise.txt"; stop "the outputs differ"; }
[ "$(tail -1 "$out/bitwise.txt")" = BIT-IDENTICAL ] || stop "the outputs differ"
python3 -c 'import json,sys; sys.exit(any(len(json.load(open(f))["events"]) != 256 for f in sys.argv[1:]))' "$out/fp_R.json" "$out/fp_N.json" || stop "not 256 events in each"
gzip -f "$out/fp_R.json" "$out/fp_N.json"
python3 - "$out" <<'P'
import json, glob, re, statistics as st, sys
d = sys.argv[1]; v = {"R": [], "N": []}
for f in sorted(glob.glob(d + "/pool_t[0-9]*_[RN].json"), key=lambda f: int(re.search(r"pool_t(\d+)_", f).group(1))):
    v[re.search(r"_([RN])\.json$", f).group(1)].append(json.load(open(f))["pool"]["node_ms_per_event_steady"])
assert len(v["R"]) == len(v["N"]) == 4, v   # pairs t1-t2, t4-t3, t6-t5, t7-t8
diffs = [n - r for r, n in zip(v["R"], v["N"])]
r = {"reference": v["R"], "new": v["N"], "new_minus_reference": diffs, "mean": st.mean(diffs),
     "two_se": 2 * st.stdev(diffs) / len(diffs) ** .5, "ratio": st.mean(v["N"]) / st.mean(v["R"])}
json.dump(r, open(d + "/timing.json", "w"), indent=1); print(json.dumps(r))
P
[ $? = 0 ] || stop "summary"
rm -rf "$PB" "${own[@]}" /tmp/g5src/geant5-plugin
stamp "done"
