#!/bin/bash
# Run in the phase2a worktree. Reference and hybrid pools slice the identical
# golden file with the same worker count, first event and worker seeds.
set -eo pipefail
A=$(realpath ..)
O=$A/pool-$SLURM_JOB_ID
if [[ ${1:-} == check ]]; then O=$O-$3; fi
T=/pscratch/sd/d/danieltm/geant5_wp2/retrain
mode=${1:?reference, smoke, screen or timing}
mkdir -p "$O" /tmp/g5install
source bench/jobs/env_perlmutter.sh
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS G5_RUN_ARGS G5_RUN_ENV
export G5_SCRATCH=$O G5_EXTRA_MOUNTS="$A:$T" G5_NO_G4DATA=1
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
echo "$G5_GIT_COMMIT" > "$O/version"
for t in pgo3 pgo3-mt; do tar xf "$T/build3/$t.tar" -C /tmp/g5install; done
export G5_G4_PREFIX=/tmp/g5install/bo-pgo3-g4 G5_DD4HEP_PREFIX=/tmp/g5install/bo-pgo3-dd4hepmt
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
export G5_PRELOAD="$(ls "$G5_G4_PREFIX"/lib/libG4*.so | paste -sd:):$tbb"
export G5_PLUGIN_PATH=$T/plugins3/profile
if [[ $mode != reference && $mode != profile ]]; then
  export G5_PLUGIN_PATH=$A/link-${2:?library job}/lib
  export G5_RUN_ARGS="--gpu"
  export G5_MOUNTS="$G5_MOUNTS:/opt/nvidia/hpc_sdk"
  export G5_RUN_ENV="G5_WORKER_GPUS=4 G5_SHOWER_LIBRARY=$G5_PLUGIN_PATH/libG5Transport.so G5_SHOWER_GEOMETRY=$A/geo-63090933/geometry.bin G5_SHOWER_DATA=$A/cpu-63085096 G5_SHOWER_ALIGNMENT=$A/align-63089643.out CUDA_CACHE_PATH=$O/cache"
  if [[ -n ${G5_ATOMIC_JOB:-} ]]; then
    export G5_RUN_ENV="$G5_RUN_ENV G5_NATIVE_ROOT=$A G5_ATOMIC=$A/geo-$G5_ATOMIC_JOB/geometry.bin.active"
  fi
  sha256sum "$G5_PLUGIN_PATH/"*.so > "$O/libraries"
  if [[ $mode == check ]]; then
    unset G5_RUN_ARGS
    export G5_RUN_ENV="G5_SHOWER_TRACE=1 G5_SHOWER_LIBRARY=$G5_HOST_LIBRARY G5_SHOWER_GEOMETRY=$A/geo-63090933/geometry.bin G5_SHOWER_DATA=$A/cpu-63085096 G5_SHOWER_ALIGNMENT=$A/align-63089643.out"
  else
  nvidia-smi -L
  nvidia-smi --query-gpu=timestamp,index,utilization.gpu,memory.used --format=csv,noheader,nounits -l 1 > "$O/gpu.csv" &
  monitor=$!
  trap 'kill "$monitor" 2>/dev/null || true' EXIT
  fi
fi

pool() {
  local label=$1 procs=$2 n=$3 first=$4 seed=$5
  shift 5
  stamp "$label"
  if [[ $mode != reference && $mode != profile ]]; then
    export G5_RUN_ENV="$G5_RUN_ENV G5_SHOWER_SEED=$seed"
  fi
  echo "${G5_RUN_ENV:-pinned}" > "$O/settings"
  inimage python3 bench/bench.py throughput --result "$O/$label.json" --out-dir "$O/$label" \
    --procs "$procs" --threads 1 --events-per-proc "$n" --first-event "$first" --seed "$seed" \
    --input "$G5_INPUT" --keep-output --slab-walk both --steering-arg=--electron-manager --steering-arg=lean \
    --steering-arg=--zero-field --steering-arg=on --late-limit 25.5 --readout-window 25 \
    --steering-arg=--late-finish --steering-arg=hit --steering-arg=--constant-field --steering-arg=on \
    --steering-arg=--ui --steering-arg=/run/eventModulo~1 \
    --steering-arg=--em-settings --steering-arg=deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3 \
    --label "$label" "$@" > "$O/$label.log" 2>&1
  python3 -c 'import json,sys; assert json.load(open(sys.argv[1]))["pool"]["all_ok"]' "$O/$label.json"
  for f in "$O/$label"/w*/log.txt; do
    grep -qF "G5_LIBS geant4=$G5_G4_PREFIX/lib" "$f"
    grep -qF 'deep_MeV=0.3,0.3,0.3,0.3 factor=1 on=1' "$f"
    grep -qF 'G5_DDSIM_DONE rc=0' "$f"
    if [[ $mode != reference && $mode != profile ]]; then test "$(grep -c '^G5_LIVE event=' "$f")" = "$n"; fi
  done
  if [[ $mode != reference && $mode != profile ]]; then
    python3 bench/gpu/shower/verify_keys.py "$O/$label"
  fi
  stamp "verified $label"
}

case "$mode" in
  production)
    # Each original file has its own seed. Retain the entire file for
    # event matching, including the events outside the test prefix.
    input=/pscratch/sd/d/danieltm/geant5_gate/ref/input
    export G5_MOUNTS="$G5_MOUNTS:$input"
    pids=()
    for gpu in 0 1 2 3; do
      (
        run=$(( ${G5_FIRST_RUN:-1000} + gpu*2 ))
        O=$O/run_$run
        mkdir "$O"
        G5_INPUT=$input/$run.hepmc
        G5_RUN_ENV="${G5_RUN_ENV/G5_WORKER_GPUS=4/G5_WORKER_GPUS=1} CUDA_VISIBLE_DEVICES=$gpu"
        pool production 1 "${G5_NEV:-64}" 0 "$run" --pin none
      ) &
      pids+=($!)
    done
    rc=0
    for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
    ((rc==0)) || exit 1
    grep -hE '^G5_(NATIVE_)?DEVICE ' "$O"/run_*/production/w000/log.txt > "$O/devices"
    test "$(awk '{for(i=1;i<=NF;i++) if ($i~/^pci=/) print $i}' "$O/devices" | sort -u | wc -l)" == 4 ;;
  timing)
    devices=${3:?one or four}
    [[ "$devices" == 1 || "$devices" == 4 ]] || exit 2
    G5_RUN_ENV="${G5_RUN_ENV/G5_WORKER_GPUS=4/G5_WORKER_GPUS=$devices}"
    case "${4:?scoring}" in
      hits) ;;
      off) export G5_RUN_ENV="$G5_RUN_ENV G5_SHOWER_NO_OUTPUT=1" ;;
      *) exit 2 ;;
    esac
    if [[ ${G5_COST:-0} == 1 ]]; then
      [[ $devices == 4 && $4 == hits ]] || exit 2
      export G5_RUN_ENV="$G5_RUN_ENV G5_SHOWER_COST=1"
    fi
    G5_INPUT=$A/timing-input.hepmc3
    pool timing 4 7 0 43001 ;;
  check) pool check 1 1 0 43001 --steering-arg=--step-record --steering-arg=profile ;;
  smoke) pool smoke 4 1 0 43001 --steering-arg=--step-record --steering-arg=profile ;;
  profile)
    export G5_PLUGIN_PATH=$A/link-${2:?library job}/lib
    export G5_PRELOAD="$G5_PRELOAD:$A/cpu-63085096/count.so"
    pool profile 4 32 128 53001 --steering-arg=--step-record --steering-arg=profile
    unset G5_PLUGIN_PATH G5_PRELOAD
    for worker in w000 w001 w002 w003; do
      inimage python3 bench/gate/bitwise.py compare "$A/pool-${3:?reference job}/reference/$worker/edm4hep.root" \
        "$O/profile/$worker/edm4hep.root" --json "$O/$worker-identity.json"
    done ;;
  screen) export G5_RUN_ENV="$G5_RUN_ENV G5_ALL_CALLBACKS=1"
    if [[ ${G5_RETAIN_REASON:-0} == 1 ]]; then export G5_RUN_ENV="$G5_RUN_ENV G5_CALO_TRUTH=all"; fi
    pool screen 4 32 128 53001 --steering-arg=--step-record --steering-arg=profile ;;
  reference) pool "$mode" 4 32 128 53001 ;;
  *) exit 2 ;;
esac
