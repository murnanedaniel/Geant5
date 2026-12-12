#!/bin/bash
# Stage PGO3, build the observers against the pinned plugin source, then
# run the control and record with the same event pool and verify worker zero.
set -eo pipefail
A=$1
W=$(realpath "$A/../..")
T=/pscratch/sd/d/danieltm/geant5_wp2/retrain
H=$W/wp4/dev/install/g4hepem
pin=$T/plugins3/profile
b=bo-pgo3
O=$A/cpu-$SLURM_JOB_ID
D=$PWD/bench/gpu/exact
mkdir -p "$O"/{record,src,build,lib}
source bench/jobs/env_perlmutter.sh
export G5_EXTRA_MOUNTS="$W:$T" G5_SCRATCH="$O" G5_G4DATA_SRC="$W/wp2/cache/g4data.tar"
unset G5_PRELOAD G5_PLUGIN_PATH G5_STEERING_ARGS
export G5_NO_G4DATA=1
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
echo "$G5_GIT_COMMIT" > "$O/version"
ref=$(cat "$pin/commit.txt")
test "$ref" = 0386e724d918bc1d826ca4a6bd7339aef66ec5f1
sha256sum "$T/build3/"{pgo3.tar,pgo3-mt.tar,profile-63025169.tar} "$pin/libGeant5Bench.so" "$G5_INPUT" "$H"/lib/*.so > "$O/inputs.sha256"
mkdir -p /tmp/g5install
for t in pgo3 pgo3-mt; do tar xf "$T/build3/$t.tar" -C /tmp/g5install; done
git archive "$ref" bench/plugin | tar xf - -C "$O/src" --strip-components=2
cp bench/plugin/src/Geant5StepRecord.cpp "$D"/{observe.cpp,hooks.hh,record.hh} "$O/src/src/"
python3 "$D/instrument.py" "$O/src"
stamp 'compiling observers'
export G5_PLUGIN_PATH=$H/lib
inimage cmake -S "$O/src" -B "$O/build" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH="$H" > "$O/build.log" 2>&1
inimage cmake --build "$O/build" -j 20 >> "$O/build.log" 2>&1
cp "$O/build"/libGeant5Bench* "$O/lib/"
inimage g++ -O2 -shared -fPIC -o "$O/count.so" bench/telemetry/count_engine.cpp -ldl
export G5_G4_PREFIX=/tmp/g5install/$b-g4 G5_DD4HEP_PREFIX=/tmp/g5install/$b-dd4hepmt
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
export G5_PRELOAD="$(ls "$G5_G4_PREFIX"/lib/libG4*.so | paste -sd:):$tbb:$O/count.so"
pool() {
  local tag=$1 count=$2 threads=$3 events=$4
  shift 4
  stamp "$tag"
  inimage python3 bench/bench.py throughput --result "$O/$tag.json" --out-dir "$O/$tag" --procs "$count" --threads "$threads" \
    --events-per-proc "$events" --pin compact --same-events --seed 3001 --keep-output --input "$G5_INPUT" \
    --slab-walk both --steering-arg=--electron-manager --steering-arg=lean --steering-arg=--zero-field --steering-arg=on \
    --late-limit 25.5 --readout-window 25 --steering-arg=--late-finish --steering-arg=hit \
    --steering-arg=--constant-field --steering-arg=on --steering-arg=--ui --steering-arg=/run/eventModulo~1 \
    --steering-arg=--em-settings --steering-arg=deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3 \
    --label "charged record $tag" "$@" > "$O/$tag.log" 2>&1
  python3 -c 'import json,sys; assert json.load(open(sys.argv[1]))["pool"]["all_ok"]' "$O/$tag.json"
  for log in "$O/$tag"/w*/log.txt; do
    grep -qF "G5_LIBS geant4=$G5_G4_PREFIX/lib" "$log"
    grep -qF 'deep_MeV=0.3,0.3,0.3,0.3 factor=1 on=1' "$log"
    grep -qE 'G5_EM_SETTINGS stopped_when_made=[1-9]' "$log"
  done
}
export G5_PLUGIN_PATH="$O/lib:$H/lib" G5_RUN_ENV="EXACT_TABLES=$O"
# Build tables in a separate single-thread process so its initialisation
# cannot affect any recorded step or stream.
pool tables 1 1 1 &
table_pid=$!
export G5_RUN_ENV="EXACT_DIR=$O/record"
pool observed 16 16 16 --steering-arg=--step-record --steering-arg="$O/record/"
export G5_PLUGIN_PATH="$pin"
pool pinned 16 16 16
unset G5_PRELOAD G5_PLUGIN_PATH
inimage python3 bench/gate/bitwise.py compare "$O"/{pinned,observed}/w000/edm4hep.root --json "$O/identity.json"
grep G5_STEP_RECORD "$O/observed/w000/log.txt"
wait "$table_pid"
test -s "$O/hep.json" && test -s "$O/wentzel.bin" || exit 1
stamp done
