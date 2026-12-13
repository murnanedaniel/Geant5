#!/bin/bash
#SBATCH -J g5-p3-draws
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:24:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-draws-%j.out
set -eo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-draws-$SLURM_JOB_ID
T=/pscratch/sd/d/danieltm/geant5_wp2/retrain
source_dir=/pscratch/sd/d/danieltm/geant5_gate/ref/input
N=$PWD/bench/gpu/native
mkdir -p "$O"/{uniforms,lib,src}
source bench/jobs/env_perlmutter.sh
unset G5_PRELOAD G5_PLUGIN_PATH G5_RUN_ARGS G5_RUN_ENV G5_G4_PREFIX G5_DD4HEP_PREFIX G5_CALO_TRUTH
export G5_SCRATCH=$O G5_NO_G4DATA=1 G5_EXTRA_MOUNTS="$A:$source_dir:$T" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
ulimit -c 0
ref=0386e724d918bc1d826ca4a6bd7339aef66ec5f1
git archive "$ref" bench/plugin | tar xf - -C "$O/src" --strip-components=2
printf '\ntarget_sources(Geant5Bench PRIVATE "%s/primary_draws.cpp")\n' "$N" >> "$O/src/CMakeLists.txt"
flags=""
if [[ ${1:-} == addressed || ${1:-} == retry ]]; then
  flags="-DG5_BIRTH_SLOTS"
  if [[ $1 == retry ]]; then flags+=" -DG5_BIRTH_RETRY"; fi
  echo "$1" > "$O/policy"
  (cd "$N" && sha256sum birth_slots.hh primary_draws.cpp) > "$O/source.sha256"
fi
build=$(mktemp -d /tmp/g5draw.XXXXXXXX)
inimage cmake -G Ninja -S "$O/src" -B "$build" -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_CXX_FLAGS="$flags -march=x86-64 -mtune=generic -ffp-contract=off" > "$O/build.log" 2>&1
inimage cmake --build "$build" -j 24 >> "$O/build.log" 2>&1
cp "$build"/libGeant5Bench* "$O/lib/"
mkdir -p /tmp/g5install
for t in pgo3 pgo3-mt; do tar xf "$T/build3/$t.tar" -C /tmp/g5install; done
export G5_G4_PREFIX=/tmp/g5install/bo-pgo3-g4 G5_DD4HEP_PREFIX=/tmp/g5install/bo-pgo3-dd4hepmt
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
export G5_PRELOAD="$(ls "$G5_G4_PREFIX"/lib/libG4*.so | paste -sd:):$tbb"
export G5_PLUGIN_PATH="$O/lib"
run_arm() {
  local mode=$1 seed=$2
  mkdir "$O/$mode"
  unset G5_RUN_ENV
  export G5_RUN_ENV="G5_PRIMARY_PILOT=$mode G5_DRAW_FOLDER=$O/uniforms"
  inimage python3 bench/bench.py throughput --result "$O/$mode/production.json" --out-dir "$O/$mode/production" \
    --procs 1 --threads 16 --events-per-proc 32 --first-event 0 --seed "$seed" --pin none \
    --input "$source_dir/1032.hepmc" --keep-output --slab-walk both --steering-arg=--electron-manager --steering-arg=lean \
    --steering-arg=--zero-field --steering-arg=on --late-limit 25.5 --readout-window 25 \
    --steering-arg=--late-finish --steering-arg=hit --steering-arg=--constant-field --steering-arg=on \
    --steering-arg=--ui --steering-arg=/run/eventModulo~1 \
    --steering-arg=--em-settings --steering-arg=deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3 \
    --label production > "$O/$mode/production.log" 2>&1
  grep -q 'G5_DDSIM_DONE rc=0' "$O/$mode/production/w000/log.txt"
}
run_arm record 1032
inimage python3 -B "$N/draws.py" check "$O" "$A/p3-cpureplay-63112873"
sha256sum "$O"/uniforms/*.bin > "$O/table.sha256"
chmod a-w "$O"/uniforms/*.bin
run_arm independent 1032 &
other=$!
run_arm parents 1032 &
parents=$!
run_arm consume 1032
wait "$other"
wait "$parents"
sha256sum -c --quiet "$O/table.sha256"
unset G5_RUN_ENV
inimage python3 -B "$N/draws.py" compare "$O" "$A/p3-cpureplay-63112873"
(cd "$A" && sha256sum "p3-draws-$SLURM_JOB_ID"/{lib/*.so,uniforms/*.bin,*/production/w000/edm4hep.root}) > "$O/large.sha256"
sha256sum "$O/large.sha256"
