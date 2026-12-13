#!/bin/bash
# Four full-event arms. Reversal swaps both engine and schedule order.
set -eo pipefail
A=$(realpath ..)
W=$(realpath "$A/../..")
N=$PWD/bench/gpu/native
T=/pscratch/sd/d/danieltm/geant5_wp2/retrain
src=/pscratch/sd/d/danieltm/geant5_gate/ref/input
lib=$W/wp5/install
cuda=/opt/nvidia/hpc_sdk/Linux_x86_64/25.5
plugin=$A/p3-balance-${1:?balance CPU pilot}
native=$A/link-${2:?native reader}/lib
policy=${3:-energy}
direction=${4:-forward}
per=${5:-128}
threads=32
[[ $policy == energy || $policy == count ]] || exit 2
[[ $per == 128 || $per == 256 ]] || exit 2
case "$direction" in
  forward) plans=(identity "$policy"); engines=(native external) ;;
  reverse) plans=("$policy" identity); engines=(external native) ;;
  *) exit 2 ;;
esac
sha256sum -c "$plugin/release.sha256"
sha256sum -c "$plugin/plugin.sha256"
source bench/jobs/env_perlmutter.sh
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS G5_RUN_ENV G5_G4_PREFIX G5_DD4HEP_PREFIX G5_RUN_ARGS G5_CALO_TRUTH
export G5_WORK=$W G5_SCRATCH=$A G5_NO_G4DATA=1 G5_EXTRA_MOUNTS="$src:$T:/opt/nvidia/hpc_sdk"
export G5_RUN_ARGS=--gpu
nvidia-smi -L
python3 -B "$N/require_angle.py" "$A" 63107284
(cd "$A/geo-63109035" && sha256sum -c range.sha256)
source bench/jobs/node_setup.sh
mkdir -p /tmp/g5install
for t in pgo3 pgo3-mt; do tar xf "$T/build3/$t.tar" -C /tmp/g5install; done
export G5_G4DATA=$W/wp0/cache/g4data G5_G4_PREFIX=/tmp/g5install/bo-pgo3-g4 G5_DD4HEP_PREFIX=/tmp/g5install/bo-pgo3-dd4hepmt
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
export G5_PRELOAD="$(ls "$G5_G4_PREFIX"/lib/libG4*.so |paste -sd:):$tbb"
original=$T/plugins3/profile
for plan in "${plans[@]}"; do
  O=$A/p3-whole-$SLURM_JOB_ID-$plan
  mkdir "$O"
  echo 1032 > "$O/first_run"
  echo normal > "$O/startup"
  echo shared > "$O/target"
  echo default > "$O/scope"
  echo fixed > "$O/policy"
  echo "$plan" > "$O/balance"
  echo "$G5_GIT_COMMIT" > "$O/version"
  printf '%s\n' "${engines[@]}" > "$O/order"
  cp "$plugin/plugin.sha256" "$O/balance.sha256"
  sha256sum "$lib/celeritas_gn/lib/libCelerPhysics.so" "$native"/*.so > "$O/device.sha256"
  sha256sum "$src"/{1032,1034,1036,1038}.hepmc "$original/libGeant5Bench.so" \
    "$G5_DD4HEP_PREFIX"/lib/{libDDCore,libDDG4}.so "$G5_G4_PREFIX"/lib/libG4*.so > "$O/common.sha256"
  for engine in "${engines[@]}"; do
    mkdir "$O/$engine"
    pids=()
    date +%s%N > "$O/$engine/start"
    for i in 0 1 2 3; do
      (
        dir=$O/$engine/w00$i
        mkdir "$dir"
        cd "$dir"
        run=$((1032+2*i))
        export G5_RUN_ENV="CUDA_VISIBLE_DEVICES=$i CUDA_CACHE_PATH=$O/cache"
        if [[ $engine == native ]]; then
          # Bridge adds the directory rank to this base exactly once.
          base=$((run-i))
          test "$((base+10#${dir: -3}))" = "$run"
          export G5_PLUGIN_PATH=$plugin/lib:$native
          export G5_RUN_ENV="$G5_RUN_ENV G5_SHOWER_SEED=$base G5_NATIVE_ROOT=$A G5_ATOMIC=$A/geo-63102599/geometry.bin.active G5_SHOWER_LIBRARY=$native/libG5Transport.so G5_SHOWER_GEOMETRY=$A/geo-63090933/geometry.bin G5_GRAPH_FOUR=1 G5_ASYNC_SERVICE=1 G5_ASYNC_LOG=1 G5_CALO_TRUTH=all"
          flags=(--electron-manager lean --slab-walk both --zero-field on --constant-field on)
        else
          export G5_PLUGIN_PATH=$plugin/lib:$lib/celeritas_gn/lib:$lib/vecgeom2/lib:$cuda/cuda/12.9/lib64:$cuda/math_libs/12.9/lib64:$original
          export G5_RUN_ENV="$G5_RUN_ENV G5_CELER_GDML=0 G5_CELER_LATE_LIMIT=25.5 CELER_LOG=info CELER_LOG_LOCAL=warning"
          flags=(--celeritas --celer-max-tracks 262144 --celer-init-capacity 4194304
                 --celer-field-map "$W/wp5/cache/odd_solenoid_rz.covfie")
        fi
        printf '%s\n' "${flags[@]}" > "$dir/engine-options.txt"
        inimage python3 "$N/balance_driver.py" "$G5_REPO_DIR/stack/ddsim_golden.py" "$plan" \
          --input "$src/$run.hepmc" --output "$PWD/edm4hep.root" --bench-json "$PWD/bench.json" \
          --events "$per" --threads "$threads" --seed "$run" --ui /run/eventModulo~1 \
          --late-limit 25.5 --late-finish hit --readout-window 25 \
          --em-settings deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3 "${flags[@]}"
      ) > "$O/$engine/w$i.log" 2>&1 &
      pids+=($!)
    done
    failed=0
    for pid in "${pids[@]}"; do wait "$pid" || failed=1; done
    date +%s%N > "$O/$engine/end"
    if ((failed)); then exit 1; fi
    python3 -B "$N/whole.py" "$O" "$engine" "$threads" "$per"
  done
done
