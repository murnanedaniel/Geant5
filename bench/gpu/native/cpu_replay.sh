#!/bin/bash
# Stock CPU control for the two digitization orders of the development prefixes.
set -eo pipefail
A=$(realpath ..)
W=$(realpath "$A/../..")
O=$A/p3-cpureplay-${SLURM_JOB_ID:?}
T=/pscratch/sd/d/danieltm/geant5_wp2/retrain
input=/pscratch/sd/d/danieltm/geant5_gate/ref/input
runs=(1032 1034 1036 1038)
pilot=bench/gpu/native/cpu_replay.py
mkdir "$O"
source bench/jobs/env_perlmutter.sh
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS G5_RUN_ARGS G5_RUN_ENV G5_G4_PREFIX G5_DD4HEP_PREFIX
unset G5_CALO_TRUTH G5_WORKER_GPUS G5_ODD_COMPACT G5_WINDOW G5_EVENT_ORDER G5_REF_STAGES G5_REUSE PYTHONOPTIMIZE
export G5_SCRATCH=$O G5_EXTRA_MOUNTS="$A:$T:$input" G5_NO_G4DATA=1
export G5_REF_EVENTS=256 G5_REF_DIGI_THREADS=12 G5_REF_UNIT_OFFSET=1000
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
echo "$G5_GIT_COMMIT" > "$O/version"

# Match team.sh on the CPU, with the archived thread count and one process per full source.
(
  stamp "CPU transport"
  mkdir -p /tmp/g5install
  for t in pgo3 pgo3-mt; do tar xf "$T/build3/$t.tar" -C /tmp/g5install; done
  export G5_G4_PREFIX=/tmp/g5install/bo-pgo3-g4 G5_DD4HEP_PREFIX=/tmp/g5install/bo-pgo3-dd4hepmt
  tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
  export G5_PRELOAD="$(ls "$G5_G4_PREFIX"/lib/libG4*.so | paste -sd:):$tbb"
  export G5_PLUGIN_PATH=$T/plugins3/profile
  test "$(cat "$G5_PLUGIN_PATH/commit.txt")" = 0386e724d918bc1d826ca4a6bd7339aef66ec5f1
  sha256sum "$T/build3/"{pgo3,pgo3-mt}.tar "$G5_PLUGIN_PATH/libGeant5Bench.so" \
    "$G5_DD4HEP_PREFIX"/lib/{libDDCore,libDDG4}.so "$G5_G4_PREFIX"/lib/libG4*.so > "$O/stack.sha256"
  pids=()
  for run in "${runs[@]}"; do
    d=$O/run_$run
    mkdir "$d"
    inimage python3 bench/bench.py throughput --result "$d/production.json" --out-dir "$d/production" \
      --procs 1 --threads 42 --events-per-proc "$G5_REF_EVENTS" --first-event 0 --seed "$run" --pin none \
      --input "$input/$run.hepmc" --keep-output --slab-walk both --steering-arg=--electron-manager --steering-arg=lean \
      --steering-arg=--zero-field --steering-arg=on --late-limit 25.5 --readout-window 25 \
      --steering-arg=--late-finish --steering-arg=hit --steering-arg=--constant-field --steering-arg=on \
      --steering-arg=--ui --steering-arg=/run/eventModulo~1 \
      --steering-arg=--em-settings --steering-arg=deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3 \
      --label production > "$d/production.log" 2>&1 &
    pids+=($!)
  done
  rc=0
  for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
  exit "$rc"
)

export G5_CML_REPO="$W/wp3/cml"
export G5_CML_SETUP=/global/cfs/cdirs/m4958/usr/danieltm/ColliderML/software/colliderml-prod-v23/scripts/cli/setup_container_env.sh
export G5_CML_MOUNTS=/global/cfs/cdirs/m4958:/pscratch/sd/d/danieltm
export G5_ANALYSIS_PYTHON=/global/common/software/nersc/pe/conda-envs/26.11.0/python-3.13/nersc-python/bin/python

# Only now consult the archive. The permutation reads identity columns alone.
stamp "Order and audit"
"$G5_ANALYSIS_PYTHON" "$pilot" plan "$O" "$input" "$W/wp9"
pids=()
for run in "${runs[@]}"; do
  (
    w=$O/run_$run/production/w000
    inimage python3 bench/window/production_check.py "$w" --json "$O/window-$run.json"
    for arm in generator aligned; do
      d=$O/$arm/g4/run_$run
      mkdir -p "$d"
      order=$input/$run.hepmc
      if [[ $arm == aligned ]]; then order=$O/run_$run/headers.txt; fi
      inimage python3 bench/gpu/shower/serial.py "$w/edm4hep.root" "$d/edm4hep.root" "$G5_REF_EVENTS" "$order" reorder
      sha256sum "$d/edm4hep.root" > "$d/.done"
    done
  ) > "$O/audit-$run.log" 2>&1 &
  pids+=($!)
done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
((rc==0)) || exit 1

for arm in generator aligned; do
  d=$O/$arm
  stamp "Reconstruct $arm"
  G5_REF_GROUP="cpu$arm" bash bench/gate/reference_chain.sh "$d/g4" "$d/reco" "$d/results" \
    "$d/summaries" "$input" "${runs[@]}"
done
stamp "Compare all summaries"
"$G5_ANALYSIS_PYTHON" "$pilot" compare "$O" "$input" "$W/wp9"
