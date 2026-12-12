#!/usr/bin/env bash
#SBATCH -A m4958 -C cpu -q regular -N 1 -t 01:00:00 --exclusive -J g5-wp10-ep8
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp10/runs/slurm-ep8-%j.out
# The plugin of main trained from the fixed source path (prediction in runs/ab/prediction_ep8.txt), then the new plugin against the
# ledger plugin 7c4bf99d: official options, 16 x 16, order L N N L N L L N, and 256 golden events bit for bit.
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work; source $W/wp10/env_wp10.sh; unset G5_G4DATA; C=$W/wp2/cache/builds
SM=/pscratch/sd/d/danieltm/geant5_wp10/srcmain LED=$W/wp2/cache/plugin_pgo3_7c4bf99d92c1
out=$W/wp10/runs/ab/ep8_$SLURM_JOB_ID; mkdir -p $out; { git -C $SM rev-parse HEAD; git -C $SM status --short; } > $out/commit.txt
export G5_REPO_DIR=$SM G5_SCRATCH=/tmp/g5wp10ep8 G5_EXTRA_MOUNTS="/global/cfs/cdirs/m4958/data:$PSCRATCH"; mkdir -p $G5_SCRATCH
source $SM/bench/jobs/node_setup.sh
I=/tmp/g5install PB=/tmp/g5build/bo-pgo4-plugin; mkdir -p $I; rm -rf /tmp/g5build/bo-pgo4-plugin
common="-march=x86-64 -mtune=generic -fno-semantic-interposition -fvisibility-inlines-hidden -fno-plt"
plugin() { # plugin <install dir> <flags> <log>: always in the build directory PB, so that GCC finds the profile
    ( unset G5_G4_PREFIX G5_DD4HEP_PREFIX G5_PRELOAD G5_PLUGIN_PATH   # against the Geant4 and DD4hep of the image, as in retrain_node.sh
      export G5_CXX_FLAGS="$2" G5_LD_FLAGS="-Wl,-Bsymbolic-functions" G5_CMAKE_EXTRA="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON" G5_PLUGIN_BUILD_DIR=$PB
      inimage $SM/bench/plugin/build.sh $1 ) > $3 2>&1
}
tar -xf $C/pgo3-935b49805457.tar -C $I && tar -xf $C/pgo3-dd86c829c185-mt.tar -C $I || exit 1
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
export G5_G4_PREFIX=$I/bo-pgo3-g4 G5_PRELOAD="$(ls $I/bo-pgo3-g4/lib/libG4*.so | paste -sd:):$tbb"
off=(--slab-walk both --steering-arg=--electron-manager --steering-arg=lean --steering-arg=--zero-field --steering-arg=on --steering-arg=--constant-field --steering-arg=on
     --steering-arg=--ui --steering-arg=/run/eventModulo~1 --late-limit 25.5 --readout-window 25 --steering-arg=--late-finish --steering-arg=hit
     --steering-arg=--em-settings --steering-arg=deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3)
# 1. instrumented plugin, training run, profile
plugin $G5_SCRATCH/gen "$common -fprofile-generate -fprofile-update=atomic" $out/build_gen.log || { echo "instrumented build failed"; exit 1; }
(cd /tmp/g5build && find bo-pgo4-plugin -name '*.gcda' -delete)   # what the build itself ran
G5_PLUGIN_PATH=$G5_SCRATCH/gen G5_DD4HEP_PREFIX=$I/bo-pgo3-dd4hep bench throughput --input $PSCRATCH/geant5_gate/ref/input/1002.hepmc --result $out/pool_train.json \
    --out-dir $G5_SCRATCH/train --procs 128 --threads 2 --pin compact --events-per-proc 4 --seed 5001 "${off[@]}" --label "plugin profile training" > $out/pool_train.log 2>&1
python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["pool"]["all_ok"] is not True)' $out/pool_train.json || { echo "training failed"; exit 1; }
rm -rf $G5_SCRATCH/train
(cd /tmp/g5build && find bo-pgo4-plugin -name '*.gcda' | sort > $out/profile_files.txt && tar -cf $out/profile-plugin.tar -T $out/profile_files.txt) || exit 1
stamp "trained: $(wc -l < $out/profile_files.txt) files with counts"
# 2. the plugin with the new profile, in the same build directory; the guard of build.sh stops it if a hot function has no profile
plugin $out/plugin "$common -fprofile-use -fprofile-correction -Wmissing-profile -Wno-error=coverage-mismatch" $out/build_use.log || { echo "build with the profile failed"; tail -5 $out/build_use.log; exit 1; }
echo "use: $(grep -c 'not found in profile data' $out/build_use.log) without profile, $(grep -c 'coverage-mismatch\]' $out/build_use.log) mismatch, guard lines: $(grep -c 'PROFILE GUARD' $out/build_use.log)" | tee $out/warnings.txt
head -1 $out/commit.txt > $out/plugin/commit.txt; sha256sum $LED/*.so $out/plugin/*.so > $out/plugins.sha256
# 3. timing and identity
pool() { # pool <tag> <plugin> <dd4hep> <extra...>
    local t=$1 p=$2 d=$3; shift 3
    G5_PLUGIN_PATH=$p G5_DD4HEP_PREFIX=$d bench throughput --input "$G5_INPUT" --result $out/pool_$t.json --out-dir $G5_SCRATCH/$t --procs 16 --threads 16 \
        --pin compact "${off[@]}" "$@" > $out/pool_$t.log 2>&1
    (cd $G5_SCRATCH/$t && grep -H "G5_ELECTRON_MANAGER\|G5_DDSIM_DONE\|G5_LIBS" w*/log.txt) > $out/logs_$t.txt
    stamp "$t $(python3 -c 'import json,sys; p=json.load(open(sys.argv[1]))["pool"]; print("ok=%s node_ms=%.2f" % (p["all_ok"], p["node_ms_per_event_steady"]))' $out/pool_$t.json)"
}
k=0; for a in L N N L N L L N; do
    k=$((k + 1)); [ $a = L ] && p=$LED || p=$out/plugin
    pool t${k}_$a $p $I/bo-pgo3-dd4hep --events-per-proc 64 --same-events --seed 3001; rm -rf $G5_SCRATCH/t${k}_$a
done
for a in L N; do [ $a = L ] && p=$LED || p=$out/plugin
    pool id_$a $p $I/bo-pgo3-dd4hepmt --events-per-proc 16 --seed 118701 --keep-output
    inimage bash -c 'set -o pipefail; ls "$0"/*/edm4hep.root | xargs -P 16 -I{} sh -c "python3 $1/bitwise.py fingerprint {} -o {}.fp.json > /dev/null" \
        && python3 $1/bitwise.py merge "$0"/*/edm4hep.root.fp.json -o "$2"' $G5_SCRATCH/id_$a $SM/bench/gate $out/fp_$a.json
done
inimage python3 $SM/bench/gate/bitwise.py compare $out/fp_L.json $out/fp_N.json --json $out/bitwise.json > $out/bitwise.txt 2>&1; tail -1 $out/bitwise.txt
gzip -f $out/fp_L.json $out/fp_N.json
python3 - $out <<'P'
import json, glob, statistics as st, sys
d = sys.argv[1]; v = {"L": [], "N": []}
for f in sorted(glob.glob(d + "/pool_t*.json")):
    v[f.split("_")[-1][0]].append(json.load(open(f))["pool"]["node_ms_per_event_steady"])
diffs = [n - l for l, n in zip(v["L"], v["N"])]
r = {"ledger": v["L"], "new": v["N"], "new_minus_ledger": diffs, "mean": st.mean(diffs), "two_se": 2 * st.stdev(diffs) / len(diffs) ** .5,
     "ratio": st.mean(v["N"]) / st.mean(v["L"])}
json.dump(r, open(d + "/timing.json", "w"), indent=1); print(json.dumps(r))
P
rm -rf $G5_SCRATCH /tmp/g5build/bo-pgo4-plugin $I /tmp/g5src/geant5-plugin
