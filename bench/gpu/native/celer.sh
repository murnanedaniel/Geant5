#!/bin/bash
# External throughput control only, using the unmodified installed DDG4 action.
set -eo pipefail
A=$(realpath ..)
W=$(realpath "$A/../..")
O=$A/p3-celer-$SLURM_JOB_ID
mkdir "$O"
source bench/jobs/env_perlmutter.sh
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS G5_RUN_ENV
export G5_WORK=$W G5_SCRATCH=$O G5_G4DATA_SRC=$W/wp2/cache/g4data.tar
export G5_EXTRA_MOUNTS=/opt/nvidia/hpc_sdk G5_RUN_ARGS=--gpu
source bench/jobs/node_setup.sh
lib=$W/wp5/install
T=/pscratch/sd/d/danieltm/geant5_wp2/retrain/plugins3/profile
export G5_MOUNTS="$G5_MOUNTS:$T"
cuda=/opt/nvidia/hpc_sdk/Linux_x86_64/25.5
export G5_PLUGIN_PATH=$lib/celeritas_gn/lib:$lib/vecgeom2/lib:$cuda/cuda/12.9/lib64:$cuda/math_libs/12.9/lib64:$T
bank=$A/p3-input-${1:?input job}/roots.bin
sha256sum "$bank" "$lib/celeritas_gn/lib/libCelerPhysics.so" "$T/libGeant5Bench.so" >"$O/inputs"
git -C "$W/wp5/src/celeritas_gn" rev-parse HEAD >>"$O/inputs"
events=4
# Private per-run copy: a fresh mode-700 directory, so no existing file can be overwritten.
staged=$(mktemp -d /tmp/g5native.XXXXXXXX)/bank
if [[ ${3:-} == warm ]]; then
  events=24
  python3 bench/gpu/native/stage_bank.py "$bank" "$staged"
else
  cp --no-clobber "$bank" "$staged"
  cmp "$bank" "$staged"
fi
echo "$G5_GIT_COMMIT" > "$O/version"
nvidia-smi -L
pids=()
for i in 0 1 2 3; do
  (
    mkdir "$O/w$i"
    cd "$O/w$i"
    export G5_RUN_ENV="CUDA_VISIBLE_DEVICES=$i G5_CELER_GDML=0 G5_CELER_LATE_LIMIT=25.5 CELER_LOG=info CELER_LOG_LOCAL=warning CUDA_CACHE_PATH=$O/cache"
    if [[ ${2:-field} != default ]]; then export G5_RUN_ENV="$G5_RUN_ENV G5_CELER_GAMMA_NUCLEAR=1"; fi
    if [[ ${2:-field} == straight ]]; then export G5_RUN_ENV="$G5_RUN_ENV G5_CELER_NO_FIELD=1"; fi
    inimage python3 "$G5_REPO_DIR/stack/ddsim_golden.py" --output "$PWD/edm4hep.root" --bench-json "$PWD/bench.json" \
      --em-source "$staged" --em-source-first "$((events*i))" --gun geantino --events "$events" --threads 4 \
      --seed "$((73001+i))" --late-limit 25.5 --late-finish hit --readout-window 25 \
      --em-settings deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3 \
      --celeritas --celer-max-tracks 262144 --celer-init-capacity 4194304 \
      --celer-field-map "$W/wp5/cache/odd_solenoid_rz.covfie"
  ) >"$O/w$i.log" 2>&1 &
  pids+=($!)
done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
for i in 0 1 2 3; do
  grep -q 'G5_DDSIM_DONE rc=0' "$O/w$i.log" || rc=1
  test -s "$O/w$i/edm4hep.root" || rc=1
done
exit "$rc"
