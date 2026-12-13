#!/bin/bash
# Start from HepMC for all arms. The elapsed interval spans all four processes.
set -eo pipefail
A=$(realpath ..)
W=$(realpath "$A/../..")
N=$PWD/bench/gpu/native
O=$A/p3-whole-$SLURM_JOB_ID${G5_SETUP_LABEL:+-$G5_SETUP_LABEL}
T=/pscratch/sd/d/danieltm/geant5_wp2/retrain
src=/pscratch/sd/d/danieltm/geant5_gate/ref/input
lib=$W/wp5/install
cuda=/opt/nvidia/hpc_sdk/Linux_x86_64/25.5
mkdir "$O"
source bench/jobs/env_perlmutter.sh
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS G5_RUN_ENV G5_G4_PREFIX G5_DD4HEP_PREFIX G5_RUN_ARGS
export G5_WORK=$W G5_SCRATCH=$O G5_NO_G4DATA=1 G5_EXTRA_MOUNTS="$src:$T"
order=$1 threads=$2 per=$3
startup=${5:-normal}
[[ $startup == normal || $startup == overlap ]]
echo "$startup" > "$O/startup"
target=${6:-shared}
[[ $target == shared || $target == local ]]
echo "$target" > "$O/target"
scope=${7:-default}
[[ $scope == default || $scope == calorimeters || $scope == early ]]
if [[ $scope == early ]]; then
  plates=$A/p3-plates-63119906
  sha256sum -c "$plates/checked.sha256"
  cp "$plates/checked.sha256" "$O/early.sha256"
fi
echo "$scope" > "$O/scope"
policy=${8:-fixed}
[[ $policy == pools || $policy == receipts || $policy == forest || $policy == forestcheck || $policy == pgo || $policy == fixed || $policy == direct || $policy == recover || $policy == sooner ]]
echo "$policy" > "$O/policy"
setup=${9:-default}
writers=${10:-0}
[[ $setup == default || $setup == ordinary || $setup == shadow || $setup == shared ]]
[[ $writers =~ ^(0|1|2|4)$ ]]
echo "$setup $writers" > "$O/setup"
case "$policy" in
  pools) [[ $setup == default && $4 == 63124799-multiservice && $writers == 0 && $scope == early && $per == 128 && $G5_SETUP_LABEL =~ ^g[234]$ ]] || exit 1 ;;
  receipts) [[ $setup == shared && $4 == *-receipts && $writers == 0 && $scope == early && $per == 128 ]] || exit 1 ;;
  forest) [[ $setup == shared && $4 == *-forest && $writers == 0 ]] || exit 1 ;;
  forestcheck) [[ $setup == shadow && $4 == *-forestcheck && $writers == 0 ]] || exit 1 ;;
  *) if [[ $setup != default ]]; then [[ $policy == fixed && $startup == normal ]] || exit 1; fi ;;
esac
if [[ $target == local ]]; then
  [[ $per == 128 ]] || exit 1
  local_dir=$(mktemp -d /tmp/g5-event-output.XXXXXXXX)
  test "$(df -B1 --output=avail "$local_dir" |tail -1)" -gt 10000000000
fi
if [[ ${G5_FULL_FILES:-0} == 1 ]]; then
  [[ ($order == first || $order == second) && $per == 1280 && $threads == 32 ]]
  [[ $policy == pgo && $4 == 63121466 && $startup == normal && $scope == early && $target == shared ]]
  [[ $setup == default && $writers == 0 && ${G5_LOCAL_ONLY:-0} == 1 ]]
  cp "$A/p3-capacity-$SLURM_JOB_ID.json" "$O/full_files"
else
  [[ $per == 128 || $per == 256 || ($order == train && $per == 16) ]]
fi
first_run=1032
case "$order" in
  stock) engines=(stock); [[ $threads == 32 || $threads == 42 || $threads == 64 ]] ;;
  first|second|connection|train)
    if [[ ${G5_LOCAL_ONLY:-0} == 1 ]]; then
      [[ $policy == pgo && $scope == early && ($threads == 32 || $threads == 40 || $threads == 48) ]] || exit 1
    else
      [[ $threads == 16 || $threads == 24 || $threads == 32 ]]
    fi
    native=$A/link-${4:?reader}/lib
    if [[ $policy == pgo ]]; then
      [[ $4 =~ ^[0-9]+$ && $order != train ]] || exit 1
      sha256sum -c "$native/../hashes.sha256"
      test "$(grep -h -c '^identical development prefix' "$native"/../check-?.log |grep -c '^1$')" = 4
      grep -q 'fprofile-use' "$native/../mode"
    fi
    engines=(native external)
    if [[ $order == train ]]; then
      [[ $per == 16 && $threads == 16 && $4 =~ ^[0-9]+$ ]] || exit 1
      sha256sum -c "$A/link-$4/hashes.sha256"
      echo "$4" > "$O/generator"
      engines=(native)
    fi
    if [[ $order == second ]]; then engines=(external native); fi
    if [[ $order == connection ]]; then
      [[ $per == 128 ]] || exit 1
      first_run=1040
      engines=(native)
    fi
    export G5_RUN_ARGS=--gpu G5_EXTRA_MOUNTS="$G5_EXTRA_MOUNTS:/opt/nvidia/hpc_sdk"
    if [[ ${G5_LOCAL_ONLY:-0} == 1 ]]; then
      export G5_RUN_ARGS="--gpu --network none"
      echo none > "$O/network"
    fi
    nvidia-smi -L
    python3 -B "$N/require_angle.py" "$A" 63107284
    (cd "$A/geo-63109035" && sha256sum -c range.sha256)
    sha256sum "$lib/celeritas_gn/lib/libCelerPhysics.so" "$native"/*.so > "$O/device.sha256" ;;
  *) exit 1 ;;
esac
source bench/jobs/node_setup.sh
mkdir -p /tmp/g5install
for t in pgo3 pgo3-mt; do tar xf "$T/build3/$t.tar" -C /tmp/g5install; done
export G5_G4DATA=$W/wp0/cache/g4data G5_G4_PREFIX=/tmp/g5install/bo-pgo3-g4 G5_DD4HEP_PREFIX=/tmp/g5install/bo-pgo3-dd4hepmt
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
export G5_PRELOAD="$(ls "$G5_G4_PREFIX"/lib/libG4*.so |paste -sd:):$tbb"
original=$T/plugins3/profile
echo "$first_run" > "$O/first_run"
hepmc=()
for i in 0 1 2 3; do hepmc+=("$src/$((first_run+2*i)).hepmc"); done
sha256sum "${hepmc[@]}" "$original/libGeant5Bench.so" \
  "$G5_DD4HEP_PREFIX"/lib/{libDDCore,libDDG4}.so "$G5_G4_PREFIX"/lib/libG4*.so > "$O/common.sha256"
if [[ -f "$O/full_files" ]]; then
  for name in common.sha256 device.sha256 early.sha256; do
    cmp "$O/$name" "$A/p3-whole-63121722-feedback/$name"
  done
fi
echo "$G5_GIT_COMMIT" > "$O/version"
printf '%s\n' "${engines[@]}" > "$O/order"
gang=${G5_GANG:-}
if [[ -n $gang ]]; then
  [[ $scope == early && $threads == 32 && $per == 128 && $target == shared && $setup == default ]]
  [[ $order == first || $order == second ]]
  [[ $gang == original || $gang == single || $gang == warm || $gang == staged ]]
  echo "$gang" > "$O/gang"
fi
rc=0
for engine in "${engines[@]}"; do
  mkdir "$O/$engine"
  pids=()
  date +%s%N > "$O/$engine/start"
  if [[ $gang == staged ]]; then
    [[ $G5_GANG_DATA =~ ^[0-9]+$ && $G5_GANG_SEAL =~ ^[a-f0-9]{64}$ ]]
    source_dir=$A/p3-gangdata-$G5_GANG_DATA
    cmp "$source_dir/verified" <(echo "$G5_GANG_SEAL")
    G5_G4DATA=$(mktemp -d /tmp/g5-gang-worker.XXXXXXXX)
    export G5_G4DATA
    echo "$G5_GANG_DATA $G5_GANG_SEAL" > "$O/$engine/stage"
    python3 -B "$N/gang_data.py" restore "$source_dir" "$G5_G4DATA" "$G5_GANG_SEAL" > "$O/$engine/stage.log"
  fi
  if [[ -n $gang ]]; then date +%s%N > "$O/$engine/launch"; fi
  for i in 0 1 2 3; do
    logfile=$O/$engine/w$i.log
    if [[ -n $gang && $gang != original ]]; then
      if ((i)); then continue; fi
      logfile=$O/$engine/controller.log
    fi
    (
      dir=$O/$engine/w00$i
      mkdir "$dir"
      cd "$dir"
      run=$((first_run+2*i))
      export G5_PLUGIN_PATH=$original
      flags=(--electron-manager lean --slab-walk both --zero-field on --constant-field on)
      if [[ $engine == native ]]; then
        # The bridge adds the numeric suffix of w00i to this base.
        base=$((run-i))
        test "$((base+10#${dir: -3}))" = "$run"
        export G5_PLUGIN_PATH=$native
        export G5_RUN_ENV="CUDA_VISIBLE_DEVICES=$i CUDA_CACHE_PATH=$O/cache G5_SHOWER_SEED=$base G5_NATIVE_ROOT=$A G5_ATOMIC=$A/geo-63102599/geometry.bin.active G5_SHOWER_LIBRARY=$native/libG5Transport.so G5_SHOWER_GEOMETRY=$A/geo-63090933/geometry.bin G5_GRAPH_FOUR=1 G5_ASYNC_SERVICE=1 G5_ASYNC_LOG=1 G5_CALO_TRUTH=all"
        if [[ $order == train ]]; then
          mkdir "$O/count-$i"
          export G5_RUN_ENV="$G5_RUN_ENV GCOV_PREFIX=$O/count-$i GCOV_PREFIX_STRIP=0"
        fi
        if [[ $setup != default ]]; then
          export G5_RUN_ENV="$G5_RUN_ENV G5_SETUP_MODE=$setup G5_SETUP_WRITERS=$writers"
        fi
        if [[ $policy == receipts && $G5_SETUP_LABEL == keep ]]; then
          export G5_RUN_ENV="$G5_RUN_ENV G5_KEEP_AUXILIARY=1"
        fi
        case "$policy" in
          pools) export G5_RUN_ENV="$G5_RUN_ENV G5_ACTIVE_GRAPHS=${G5_SETUP_LABEL#g}" ;;
          direct) export G5_RUN_ENV="$G5_RUN_ENV G5_STAGEOUT_ROOTS=0" ;;
          recover) export G5_RUN_ENV="$G5_RUN_ENV G5_STAGEOUT_ROOTS=8192 G5_RECOVER_MS=64" ;;
          sooner) export G5_RUN_ENV="$G5_RUN_ENV G5_STAGEOUT_ROOTS=8192 G5_RECOVER_MS=16" ;;
        esac
      elif [[ $engine == external ]]; then
        export G5_PLUGIN_PATH=$lib/celeritas_gn/lib:$lib/vecgeom2/lib:$cuda/cuda/12.9/lib64:$cuda/math_libs/12.9/lib64:$original
        export G5_RUN_ENV="CUDA_VISIBLE_DEVICES=$i CUDA_CACHE_PATH=$O/cache G5_CELER_GDML=0 G5_CELER_LATE_LIMIT=25.5 CELER_LOG=info CELER_LOG_LOCAL=warning"
        flags=(--celeritas --celer-max-tracks 262144 --celer-init-capacity 4194304
               --celer-field-map "$W/wp5/cache/odd_solenoid_rz.covfie")
        if [[ $scope == early ]]; then
          export G5_PLUGIN_PATH=${G5_PLUGIN_PATH%:$original}:$plates/lib
          export G5_RUN_ENV="$G5_RUN_ENV G5_EARLY_PLATES=1"
        fi
        if [[ $scope == calorimeters || $scope == early ]]; then
          for region in ECalBarrelRegion ECalEndcapRegion HCalBarrelRegion HCalEndcapRegion G5AbsorberECal G5AbsorberHCal; do
            flags+=(--celer-region "$region")
          done
        fi
      fi
      printf '%s\n' "${flags[@]}" > "$dir/engine-options.txt"
      driver=("$G5_REPO_DIR/stack/ddsim_golden.py")
      if [[ $engine == native && $startup == overlap ]]; then
        driver=("$N/start_service.py" "${driver[@]}")
      fi
      if [[ -n $gang && $gang != original ]]; then
        driver=("$N/gang.py" "$engine" "${driver[@]}")
      fi
      dest="$PWD/edm4hep.root"
      if [[ $target == local ]]; then
        mkdir "$local_dir/$engine-$i"
        dest="$local_dir/$engine-$i/edm4hep.root"
      fi
      inimage python3 "${driver[@]}" --input "$src/$run.hepmc" --output "$dest" \
        --bench-json "$PWD/bench.json" --events "$per" --threads "$threads" --seed "$run" --ui /run/eventModulo~1 \
        --late-limit 25.5 --late-finish hit --readout-window 25 \
        --em-settings deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3 "${flags[@]}"
      if [[ $target == local ]]; then
        date +%s%N > "$dir/copy_start"
        cp "$dest" "$dir/edm4hep.root"
        cmp "$dest" "$dir/edm4hep.root"
        date +%s%N > "$dir/copy_end"
      fi
    ) > "$logfile" 2>&1 &
    pids+=($!)
  done
  failed=0
  for pid in "${pids[@]}"; do wait "$pid" || failed=1; done
  date +%s%N > "$O/$engine/end"
  if ((failed)); then rc=1; continue; fi
  if [[ $order == train ]]; then
    for i in 0 1 2 3; do
      test -d "$O/count-$i/tmp/g5pgo-$4/build" || exit 1
      ! grep -q 'profiling error' "$O/native/w$i.log" || exit 1
    done
    (cd "$O" && find count-* -name '*.gcda' -print0 | sort -z | xargs -0 -r sha256sum > hashes.sha256)
    test -s "$O/hashes.sha256" || exit 1
    continue
  fi
  python3 -B "$N/whole.py" "$O" "$engine" "$threads" "$per" || rc=1
done
exit "$rc"
