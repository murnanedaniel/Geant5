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
if [[ ${1:-} == hosts || ${1:-} == every ]]; then
  flags="-DG5_HOST_TURNS -DG5_TURN_COUNT"
  if [[ $1 == every ]]; then flags+=" -DG5_ALL_TURNS"; fi
  if [[ ${2:-} == deep ]]; then
    test "$1" = every
    flags+=" -DG5_LONG_PROBE"
    echo 2048 > "$O/attempts"
  fi
  echo "$1" > "$O/policy"
  (cd "$N" && sha256sum common_turns.hh primary_draws.cpp) > "$O/source.sha256"
  g++ -std=c++17 -fPIC -shared -O2 bench/telemetry/count_engine.cpp -o "$O/lib/count.so" -ldl
elif [[ ${1:-} == addressed || ${1:-} == retry ]]; then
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
if [[ -f $O/lib/count.so ]]; then export G5_PRELOAD="$O/lib/count.so:$G5_PRELOAD"; fi
export G5_PLUGIN_PATH="$O/lib"
run_arm() {
  local mode=$1 seed=$2
  mkdir "$O/$mode"
  unset G5_RUN_ENV
  # A consumer sees its own output directory and the frozen code.
  # The recording output, logs and control fingerprints remain outside.
  local -x G5_MOUNTS="$G5_MOUNTS" G5_RUN_ARGS=""
  if [[ -f $O/lib/count.so && $mode != record ]]; then
    G5_MOUNTS="$O/$mode:$O/lib:$source_dir:/tmp"
    if [[ $mode != independent ]]; then
      G5_RUN_ARGS="-v $O/uniforms:$O/uniforms:ro"
    fi
  fi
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
(cd "$O/uniforms" && printf '%s\0' *.bin | xargs -0 -n1 -P8 sha256sum | sort -k2) > "$O/files.sha256"
sed "s@  @  $O/uniforms/@" "$O/files.sha256" > "$O/table.sha256"
chmod a-w "$O"/uniforms/*.bin
run_arm independent 1032 &
other=$!
run_arm parents 1032 &
parents=$!
run_arm consume 1032
wait "$other"
wait "$parents"
(cd "$O/uniforms" && printf '%s\0' *.bin | xargs -0 -n1 -P8 sha256sum | sort -k2) > "$O/rechecked.sha256"
cmp "$O/files.sha256" "$O/rechecked.sha256"
unset G5_RUN_ENV
inimage python3 -B "$N/draws.py" compare "$O" "$A/p3-cpureplay-63112873"
(cd "$A" && sha256sum "p3-draws-$SLURM_JOB_ID"/{lib/*.so,*/production/w000/edm4hep.root}) > "$O/large.sha256"
sed "s@  @  p3-draws-$SLURM_JOB_ID/uniforms/@" "$O/rechecked.sha256" >> "$O/large.sha256"
if [[ -f $O/lib/count.so ]]; then
  (cd "$A" && sha256sum "p3-draws-$SLURM_JOB_ID"/*/production/w000/log.txt) >> "$O/large.sha256"
fi
sha256sum "$O/large.sha256"
if [[ -f $O/attempts ]]; then
  python3 -B - "$O" <<'PYTHON'
from pathlib import Path
import json, sys
out = Path(sys.argv[1])
for arm in ('record','consume'):
    report = json.loads((out/(arm+'-coverage.json')).read_text())
    assert len(report)==32 and all(r['local']==r['bypass']==r['outside']==0 for r in report)
result = json.loads((out/'draws.json').read_text())['consume']
assert result['sd']==0 and result['shared_fraction']==1
assert not any(result['differing_collections'].values())
PYTHON
fi
