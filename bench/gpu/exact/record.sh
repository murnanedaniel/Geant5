#!/bin/bash
# Stage PGO3, build the observers against the pinned plugin source, then
# run the control and record with the same event pool and verify worker zero.
set -eo pipefail
A=$1
first=${FIRST_EVENT:-0}
events_per_worker=${RECORD_EVENTS:-16}
W=$(realpath "$A/../..")
T=/pscratch/sd/d/danieltm/geant5_wp2/retrain
HEP=$W/wp4/src/g4hepem
pin=$T/plugins3/profile
b=bo-pgo3
base=$A/cpu-$SLURM_JOB_ID
O=$base${2:+/export}
# Optional second argument runs only the table export in the existing allocation.
H=$O/hep
D=$PWD/bench/gpu/exact
mkdir -p "$O"/{record,src,build,lib}
source bench/jobs/env_perlmutter.sh
export G5_EXTRA_MOUNTS="$W:$T" G5_SCRATCH="$O"
unset G5_PRELOAD G5_PLUGIN_PATH G5_STEERING_ARGS
export G5_NO_G4DATA=1
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
echo "$G5_GIT_COMMIT" > "$O/version"
git -C "$HEP" rev-parse HEAD >> "$O/version"
ref=$(cat "$pin/commit.txt")
test "$ref" = 0386e724d918bc1d826ca4a6bd7339aef66ec5f1
sha256sum "$T/build3/"{pgo3.tar,pgo3-mt.tar,profile-63025169.tar} "$pin/libGeant5Bench.so" "$G5_INPUT" > "$O/inputs.sha256"
if [[ -z ${2:-} ]]; then
  mkdir -p /tmp/g5install
  for t in pgo3 pgo3-mt; do tar xf "$T/build3/$t.tar" -C /tmp/g5install; done
fi
if [[ -n ${TABLE_JOB:-} ]]; then
  source_job=$A/cpu-$TABLE_JOB
  H=$source_job/hep
  if [[ -d $source_job/export/hep ]]; then H=$source_job/export/hep; fi
  cp "$source_job/lib/"* "$O/lib/"
  cp "$source_job/"{count.so,hep.json,wentzel.bin} "$O/"
  sha256sum "$O/"{count.so,hep.json,wentzel.bin} "$O/lib/libGeant5Bench.so" >> "$O/inputs.sha256"
else
# The PGO3 material cache changes the size of G4CrossSectionDataStore.
# G4HepEmInit constructs that object on the stack. Use the same headers.
export G5_G4_PREFIX=/tmp/g5install/$b-g4
stamp 'building table library against PGO3'
inimage cmake -S "$HEP" -B "$O/hep-build" -G Ninja -DCMAKE_INSTALL_PREFIX="$H" \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_STANDARD=20 -DBUILD_TESTING=OFF \
  -DG4HepEm_EARLY_TRACKING_EXIT=ON > "$O/hep-build.log" 2>&1
inimage cmake --build "$O/hep-build" -j 16 >> "$O/hep-build.log" 2>&1
inimage cmake --install "$O/hep-build" >> "$O/hep-build.log" 2>&1
unset G5_G4_PREFIX
sha256sum "$H"/lib/*.so >> "$O/inputs.sha256"
if [[ -z ${2:-} ]]; then
  git archive "$ref" bench/plugin | tar xf - -C "$O/src" --strip-components=2
  cp bench/plugin/src/Geant5StepRecord.cpp "$D"/{observe.cpp,hooks.hh,record.hh} "$O/src/src/"
  python3 "$D/instrument.py" "$O/src"
  stamp 'compiling observers'
  export G5_PLUGIN_PATH=$H/lib
  inimage cmake -S "$O/src" -B "$O/build" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH="$H" > "$O/build.log" 2>&1
  inimage cmake --build "$O/build" -j 20 >> "$O/build.log" 2>&1
  cp "$O/build"/libGeant5Bench* "$O/lib/"
  inimage g++ -O2 -shared -fPIC -o "$O/count.so" bench/telemetry/count_engine.cpp -ldl
else
  cp "$base/lib/"* "$O/lib/"
  cp "$base/count.so" "$O/count.so"
fi
fi
export G5_G4_PREFIX=/tmp/g5install/$b-g4 G5_DD4HEP_PREFIX=/tmp/g5install/$b-dd4hepmt
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
export G5_PRELOAD="$(ls "$G5_G4_PREFIX"/lib/libG4*.so | paste -sd:):$tbb:$O/count.so"
pool() {
  local tag=$1 count=$2 threads=$3 events=$4
  shift 4
  stamp "$tag"
  inimage python3 bench/bench.py throughput --result "$O/$tag.json" --out-dir "$O/$tag" --procs "$count" --threads "$threads" \
    --events-per-proc "$events" --pin compact --same-events --first-event "$first" --seed "${CPU_SEED:-93001}" --keep-output --input "$G5_INPUT" \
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
if [[ -n ${2:-} ]]; then
  export G5_PRELOAD="$G5_PRELOAD:$H/lib/libg4HepEmInit.so"
  pool tables 1 1 1
  cp "$O/hep.json" "$O/wentzel.bin" "$base/"
  exit 0
fi
if [[ -z ${TABLE_JOB:-} ]]; then
  pool tables 1 1 1 &
  table_pid=$!
fi
export G5_RUN_ENV="EXACT_DIR=$O/record"
pool observed 16 16 "$events_per_worker" --steering-arg=--step-record --steering-arg="$O/record/"
export G5_PLUGIN_PATH="$pin"
pool pinned 16 16 "$events_per_worker"
unset G5_PRELOAD G5_PLUGIN_PATH
inimage python3 bench/gate/bitwise.py compare "$O"/{pinned,observed}/w000/edm4hep.root --json "$O/identity.json"
grep G5_STEP_RECORD "$O/observed/w000/log.txt"
if [[ -n ${table_pid:-} ]]; then wait "$table_pid"; fi
test -s "$O/hep.json" && test -s "$O/wentzel.bin" || exit 1
python3 "$D/coverage.py" "$O" "$events_per_worker"
python3 "$D/check_inputs.py" "$O" "$events_per_worker"
stamp done
