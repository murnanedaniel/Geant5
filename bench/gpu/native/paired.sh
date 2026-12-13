#!/bin/bash
# Same node, external bank reader, CPU concurrency and start/end clocks.
set -eo pipefail
A=$(realpath ..)
W=$(realpath "$A/../..")
O=$A/p3-paired-$SLURM_JOB_ID
mkdir "$O"
source bench/jobs/env_perlmutter.sh
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS G5_RUN_ENV G5_G4_PREFIX G5_DD4HEP_PREFIX
export G5_WORK=$W G5_SCRATCH=$O G5_G4DATA_SRC=$W/wp2/cache/g4data.tar
export G5_EXTRA_MOUNTS=/opt/nvidia/hpc_sdk G5_RUN_ARGS=--gpu
source bench/jobs/node_setup.sh
lib=$W/wp5/install
T=/pscratch/sd/d/danieltm/geant5_wp2/retrain/plugins3/profile
export G5_MOUNTS="$G5_MOUNTS:$T"
cuda=/opt/nvidia/hpc_sdk/Linux_x86_64/25.5
native=$A/link-${2:?callback build}/lib
src=$A/p3-input-${1:?bank job}/roots.bin
bank=$(mktemp -d /tmp/g5paired.XXXXXXXX)/events
python3 bench/gpu/native/stage_bank.py "$src" "$bank"
echo "$G5_GIT_COMMIT" > "$O/version"
sha256sum "$src" "$lib/celeritas_gn/lib/libCelerPhysics.so" "$T/libGeant5Bench.so" "$native"/*.so > "$O/inputs"
nvidia-smi -L
engines=(external native)
if [[ ${3:-} == native ]]; then engines=(native); fi
threads=${4:-1}
seed=${5:-43101}
for engine in "${engines[@]}"; do
  mkdir "$O/$engine"
  pids=()
  for i in 0 1 2 3; do
    (
      mkdir "$O/$engine/w00$i"
      cd "$O/$engine/w00$i"
      export G5_RUN_ENV="CUDA_VISIBLE_DEVICES=$i CUDA_CACHE_PATH=$O/cache"
      if [[ $engine == external ]]; then
        export G5_PLUGIN_PATH=$lib/celeritas_gn/lib:$lib/vecgeom2/lib:$cuda/cuda/12.9/lib64:$cuda/math_libs/12.9/lib64:$T
        export G5_RUN_ENV="$G5_RUN_ENV G5_CELER_GDML=0 G5_CELER_LATE_LIMIT=25.5 CELER_LOG=info CELER_LOG_LOCAL=warning"
        flags=(--celeritas --celer-max-tracks 262144 --celer-init-capacity 4194304
               --celer-field-map "$W/wp5/cache/odd_solenoid_rz.covfie")
      else
        export G5_PLUGIN_PATH=$native
        export G5_RUN_ENV="$G5_RUN_ENV G5_SHOWER_SEED=${6:-43101} G5_GRAPH_FOUR=1 G5_NATIVE_ROOT=$A G5_ATOMIC=$A/geo-63102599/geometry.bin.active G5_SHOWER_LIBRARY=$native/libG5Transport.so G5_SHOWER_GEOMETRY=$A/geo-63090933/geometry.bin"
        flags=(--electron-manager lean --slab-walk both --zero-field on --constant-field on)
      fi
      inimage python3 "$G5_REPO_DIR/stack/ddsim_golden.py" --output "$PWD/edm4hep.root" --bench-json "$PWD/bench.json" \
        --em-source "$bank" --em-source-first "$((24*i))" --gun geantino --events 24 --threads "$threads" \
        --seed "$((seed+i))" --late-limit 25.5 --late-finish hit --readout-window 25 \
        --em-settings deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3 "${flags[@]}"
    ) >"$O/$engine/w$i.log" 2>&1 &
    pids+=($!)
  done
  rc=0
  for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
  ((rc==0)) || exit 1
done
python3 bench/gpu/native/paired.py "$O" "${engines[@]}" > "$O/times.json"
cat "$O/times.json"
