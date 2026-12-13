#!/bin/bash
# A development diagnostic. The worker containers receive no CPU trajectory or hit file.
set -eo pipefail
A=$(realpath ..)
W=$(realpath "$A/../..")
O=$A/p3-coupled-$SLURM_JOB_ID
N=$PWD/bench/gpu/native
lib=$A/link-$1/lib
cpu=$A/p3-draws-$2
src=/pscratch/sd/d/danieltm/geant5_gate/ref/input
T=/pscratch/sd/d/danieltm/geant5_wp2/retrain
mkdir "$O"
test -s "$cpu/draws.json"
test -s "$cpu/large.sha256"
if [[ $1 == *-hosts || $1 == *-photonlink ]]; then
  if [[ $1 == *-photonlink ]]; then
    test "$2" = 63122001
    test "$(cat "$cpu/policy")" = every
    test "$(cat "$cpu/attempts")" = 2048
    (cd "$N" && sha256sum -c --quiet "$lib/../link.sha256")
    echo photonlink > "$O/link"
  else
    test "$(cat "$cpu/policy")" = hosts
  fi
  test -s "$cpu/consume-coverage.json"
  cmp "$cpu/source.sha256" "$lib/../source.sha256"
  (cd "$N" && sha256sum -c --quiet "$cpu/source.sha256")
  (cd "$cpu/uniforms" && printf '%s\0' *.bin | xargs -0 -n1 -P8 sha256sum | sort -k2) > "$O/checked.sha256"
  cmp "$O/checked.sha256" "$cpu/files.sha256"
  sed "s@  @  $cpu/uniforms/@" "$O/checked.sha256" | cmp - "$cpu/table.sha256"
elif [[ $2 == 63120606 ]]; then
  test "$(cat "$cpu/policy")" = addressed
  [[ $1 == *-addressed ]]
  test "$(sha256sum "$N/birth_slots.hh" |cut -d' ' -f1)" = "$(cat "$lib/../birth.digest")"
  sha256sum -c --quiet "$cpu/table.sha256"
else
  test "$2" = 63117932
  [[ $1 == *-coupled ]]
fi
test "$(sha256sum "$N/primary_draws.cpp" |cut -d' ' -f1)" = "$(cat "$lib/../draws.digest")"
cmp "$lib/libG5Transport.so" "$A/link-63113742-pathasync/lib/libG5Transport.so"
(cd "$A/geo-63109035" && sha256sum -c range.sha256)
sha256sum "$src/1032.hepmc" "$lib/"*.so "$cpu/table.sha256" > "$O/inputs"
python3 -B "$N/require_angle.py" "$A" 63107284
source bench/jobs/env_perlmutter.sh
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS G5_RUN_ENV G5_G4_PREFIX G5_DD4HEP_PREFIX
export G5_WORK=$W/wp0 G5_SCRATCH=$O G5_NO_G4DATA=1 G5_RUN_ARGS=--gpu
export G5_EXTRA_MOUNTS="/opt/nvidia/hpc_sdk:$lib:$src:$A/cpu-63085096:$A/align-63089643.out:$A/geo-63090933:$A/geo-63109035:$A/geo-63102599"
source bench/jobs/node_setup.sh
mkdir -p /tmp/g5install
for t in pgo3 pgo3-mt; do tar xf "$T/build3/$t.tar" -C /tmp/g5install; done
export G5_G4DATA=$W/wp0/cache/g4data G5_G4_PREFIX=/tmp/g5install/bo-pgo3-g4 G5_DD4HEP_PREFIX=/tmp/g5install/bo-pgo3-dd4hepmt
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
export G5_PRELOAD="$(ls "$G5_G4_PREFIX"/lib/libG4*.so |paste -sd:):$tbb"
export G5_PLUGIN_PATH=$lib
modes=(ordinary independent parents consume)
if [[ $1 == *-photonlink ]]; then modes=(ordinary independent placebo consume); fi
pids=()
for i in 0 1 2 3; do
  arm=${modes[i]}
  mkdir -p "$O/$arm/w000"
  (
    cd "$O/$arm/w000"
    cache=$O/cache
    if [[ $1 == *-photonlink ]]; then cache=$PWD/cache; fi
    export G5_RUN_ENV="CUDA_VISIBLE_DEVICES=$i CUDA_CACHE_PATH=$cache G5_SHOWER_SEED=1032 G5_NATIVE_ROOT=$A G5_ATOMIC=$A/geo-63102599/geometry.bin.active G5_SHOWER_LIBRARY=$lib/libG5Transport.so G5_SHOWER_GEOMETRY=$A/geo-63090933/geometry.bin G5_GRAPH_FOUR=1 G5_ASYNC_SERVICE=1 G5_CALO_TRUTH=all"
    if [[ $1 == *-photonlink ]]; then
      export G5_MOUNTS="$O/$arm:$G5_EXTRA_MOUNTS:/tmp"
      if [[ $arm == placebo ]]; then export G5_RUN_ENV="$G5_RUN_ENV G5_LINK_DEPTH=0"; fi
      if [[ $arm == consume ]]; then export G5_RUN_ENV="$G5_RUN_ENV G5_LINK_DEPTH=1"; fi
    fi
    if [[ $arm != ordinary ]]; then
      if [[ $1 == *-hosts || $1 == *-photonlink ]]; then export G5_PRELOAD="$lib/count.so:$G5_PRELOAD"; fi
      pilot=$arm
      if [[ $arm == placebo ]]; then pilot=consume; fi
      export G5_RUN_ENV="$G5_RUN_ENV G5_PRIMARY_PILOT=$pilot G5_DRAW_FOLDER=$cpu/uniforms"
    fi
    if [[ $arm == consume || $arm == parents || $arm == placebo ]]; then
      export G5_RUN_ARGS="--gpu -v $cpu/uniforms:$cpu/uniforms:ro"
    fi
    inimage python3 "$G5_REPO_DIR/stack/ddsim_golden.py" --input "$src/1032.hepmc" --output "$PWD/edm4hep.root" \
      --bench-json "$PWD/bench.json" --events 32 --threads 16 --seed 1032 --ui /run/eventModulo~1 \
      --late-limit 25.5 --late-finish hit --readout-window 25 --electron-manager lean --slab-walk both \
      --zero-field on --constant-field on --em-settings deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3
  ) > "$O/$arm/w000/log.txt" 2>&1 &
  pids+=($!)
done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
((rc==0)) || exit 1
for f in "$O"/*/w000/log.txt; do
  grep -qF 'G5_DDSIM_DONE rc=0 ' "$f"
  grep -qF 'G5_ASYNC_SERVICE enabled=1' "$f"
  test "$(grep -c 'G5_RESUME_TRUTH recovered=' "$f")" = 32
  test "$(grep -c 'G5_LIVE event=' "$f")" = 32
  if grep -E 'G5_RESUME_TRUTH .*pending=[1-9]' "$f"; then exit 2; fi
done
test "$(grep -h 'G5_NATIVE_DEVICE pci=' "$O"/*/w000/log.txt |awk '{print $2}' |sort -u |wc -l)" = 4
