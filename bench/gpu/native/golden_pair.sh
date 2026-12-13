#!/bin/bash
# Same node, external bank reader, CPU concurrency and start/end clocks.
set -eo pipefail
A=$(realpath ..)
W=$(realpath "$A/../..")
O=$A/p3-paired-$SLURM_JOB_ID${G5_BANK_CASE:+/$G5_BANK_CASE}
mkdir "$O"
source bench/jobs/env_perlmutter.sh
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS G5_RUN_ENV G5_G4_PREFIX G5_DD4HEP_PREFIX
export G5_WORK=$W G5_SCRATCH=$O G5_G4DATA_SRC=$W/wp2/cache/g4data.tar
export G5_EXTRA_MOUNTS=/opt/nvidia/hpc_sdk G5_RUN_ARGS=--gpu
if [[ -n ${G5_BANK_CASE:-} ]]; then export G5_NO_G4DATA=1; fi
source bench/jobs/node_setup.sh
if [[ -n ${G5_BANK_CASE:-} ]]; then
  export G5_G4DATA=$W/wp0/cache/g4data G5_G4_PREFIX=/tmp/g5install/bo-pgo3-g4 G5_DD4HEP_PREFIX=/tmp/g5install/bo-pgo3-dd4hepmt
  tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
  export G5_PRELOAD="$(ls "$G5_G4_PREFIX"/lib/libG4*.so | paste -sd:):$tbb"
  sha256sum "$G5_DD4HEP_PREFIX"/lib/{libDDCore,libDDG4}.so "$G5_G4_PREFIX"/lib/libG4event.so > "$O/stack.sha256"
fi
lib=$W/wp5/install
T=/pscratch/sd/d/danieltm/geant5_wp2/retrain/plugins3/profile
per=${G5_BANK_EVENTS:-32}
[[ $per == 32 || $per == 128 ]]
cuda=/opt/nvidia/hpc_sdk/Linux_x86_64/25.5
native=$A/link-${2:?callback build}/lib
src=$A/p3-golden-${1:?bank job}/roots.bin
bank=$(mktemp -d /tmp/g5paired.XXXXXXXX)/events
(cd "$(dirname "$src")" && sha256sum -c hashes.sha256)
cp "$src" "$bank"
cmp "$src" "$bank"
echo "$G5_GIT_COMMIT" > "$O/version"
sha256sum "$src" "$lib/celeritas_gn/lib/libCelerPhysics.so" "$T/libGeant5Bench.so" "$native"/*.so > "$O/inputs"
nvidia-smi -L
engines=(external native)
if [[ ${3:-} == reverse ]]; then engines=(native external); fi
if [[ ${3:-} == native ]]; then engines=(native); fi
if [[ ${3:-} == external ]]; then engines=(external); fi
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
      if [[ -n ${G5_LOCAL_MAP:-} ]]; then
        read -r bus domain localset physical < <(sed -n "$((i+1))p" "$G5_LOCAL_MAP")
        case "$G5_PLACEMENT" in
          physical) taskset -pc "$physical" "$BASHPID" ;;
          local) taskset -pc "$localset" "$BASHPID" ;;
          free) ;;
          *) exit 1 ;;
        esac
        export G5_RUN_ENV="$G5_RUN_ENV CUDA_DEVICE_ORDER=PCI_BUS_ID"
        echo "G5_CPU_MAP rank=$i pci=$bus domain=$domain layout=$G5_PLACEMENT"
        grep Cpus_allowed_list /proc/self/status
      fi
      if [[ $engine == external ]]; then
        export G5_MOUNTS="$G5_MOUNTS:$T"
        export G5_PLUGIN_PATH=$lib/celeritas_gn/lib:$lib/vecgeom2/lib:$cuda/cuda/12.9/lib64:$cuda/math_libs/12.9/lib64:$T
        export G5_RUN_ENV="$G5_RUN_ENV G5_CELER_GDML=0 G5_CELER_LATE_LIMIT=25.5 CELER_LOG=info CELER_LOG_LOCAL=warning"
        flags=(--celeritas --celer-max-tracks 262144 --celer-init-capacity 4194304
               --celer-field-map "$W/wp5/cache/odd_solenoid_rz.covfie")
      else
        export G5_PLUGIN_PATH=$native
        export G5_RUN_ENV="$G5_RUN_ENV G5_SHOWER_SEED=${6:-43101} G5_GRAPH_FOUR=1 G5_NATIVE_ROOT=$A G5_ATOMIC=$A/geo-63102599/geometry.bin.active G5_SHOWER_LIBRARY=$native/libG5Transport.so G5_SHOWER_GEOMETRY=$A/geo-63090933/geometry.bin"
        if [[ ${G5_BANK_CASE:-} == joined ]]; then export G5_RUN_ENV="$G5_RUN_ENV G5_JOIN_LIVE=1"; fi
        if [[ ${G5_BANK_CASE:-} == sleeping ]]; then export G5_RUN_ENV="$G5_RUN_ENV G5_WAIT_EVENT=1"; fi
        if [[ ${G5_RETAIN_REASON:-0} == 1 ]]; then
          export G5_RUN_ENV="$G5_RUN_ENV G5_CALO_TRUTH=all"
        fi
        if [[ -n ${G5_LIVE_TUNING:-} ]]; then export G5_RUN_ENV="$G5_RUN_ENV $G5_LIVE_TUNING"; fi
        if [[ " ${G5_LIVE_TUNING:-} " == *" G5_HIT_ROUTE_MODE="* ]]; then
          sha256sum -c --quiet "$native/../route.sha256"
          export G5_PRELOAD="$native/../route/libG5CellLookup.so:$G5_PRELOAD"
          export G5_RUN_ENV="$G5_RUN_ENV G5_CELL_DDG4=$G5_DD4HEP_PREFIX/lib/libDDG4.so"
        fi
        flags=(--electron-manager lean --slab-walk both --zero-field on --constant-field on)
      fi
      launch=(inimage)
      if [[ ${G5_PERF_LIVE:-0} == 1 ]]; then
        launch=(perf record -q -e cycles:u -F 199 --call-graph dwarf,4096 -k CLOCK_MONOTONIC -m "$G5_PERF_PAGES"
                -o "$PWD/record.data" -- "$G5_REPO_DIR/stack/run_in_image.sh")
        flags+=(--dump-maps "$PWD/maps.txt")
      fi
      "${launch[@]}" python3 "$G5_REPO_DIR/stack/ddsim_golden.py" --output "$PWD/edm4hep.root" --bench-json "$PWD/bench.json" \
        --em-source "$bank" --em-source-first "$((per*i))" --gun geantino --events "$per" --threads "$threads" \
        --seed "$((seed+i))" --late-limit 25.5 --late-finish hit --readout-window 25 \
        --em-settings deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3 "${flags[@]}"
    ) >"$O/$engine/w$i.log" 2>&1 &
    pids+=($!)
  done
  rc=0
  for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
  ((rc==0)) || exit 1
  if [[ -n ${G5_BANK_CASE:-} ]]; then
    for file in "$O/$engine"/w?.log; do
      grep -qF "G5_LIBS geant4=$G5_G4_PREFIX/lib dd4hep=$G5_DD4HEP_PREFIX/lib" "$file"
    done
  fi
done
python3 bench/gpu/native/golden_times.py "$O" "$threads" "${engines[@]}" > "$O/times.json"
cat "$O/times.json"
