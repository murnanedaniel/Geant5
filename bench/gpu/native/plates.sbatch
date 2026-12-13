#!/bin/bash
#SBATCH -J g5-p3-plates
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:12:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-plates-%j.out
set -eo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-plates-$SLURM_JOB_ID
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
python3 - "$N" "$O/src/src/Geant5EmSettings.cpp" <<'PY'
from pathlib import Path
import sys
d, file = map(Path, sys.argv[1:])
text = file.read_text()
point = 'class G5EmSettingsPhysics :'
start = 'std::call_once(once, [] { regions(); G4EmParameters'
assert text.count(point) == text.count(start) == 1
text = text.replace(point, '#include "'+str(d/'early_plates.inc')+'"\n'+point)
file.write_text(text.replace(start, start.replace('regions();','ensurePlates();')))
PY
build=$(mktemp -d /tmp/g5plates.XXXXXXXX)
inimage cmake -G Ninja -S "$O/src" -B "$build" -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_CXX_FLAGS="-march=x86-64 -mtune=generic -ffp-contract=off" > "$O/build.log" 2>&1
inimage cmake --build "$build" -j 24 >> "$O/build.log" 2>&1
cp "$build"/libGeant5Bench* "$O/lib/"
mkdir -p /tmp/g5install
for t in pgo3 pgo3-mt; do tar xf "$T/build3/$t.tar" -C /tmp/g5install; done
export G5_G4_PREFIX=/tmp/g5install/bo-pgo3-g4 G5_DD4HEP_PREFIX=/tmp/g5install/bo-pgo3-dd4hepmt
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
export G5_PRELOAD="$(ls "$G5_G4_PREFIX"/lib/libG4*.so |paste -sd:):$tbb"
export G5_PLUGIN_PATH=$O/lib G5_RUN_ENV=G5_EARLY_PLATES=1
inimage python3 "$PWD/stack/ddsim_golden.py" --input "$source_dir/1032.hepmc" --output "$O/edm4hep.root" \
 --bench-json "$O/bench.json" --threads 8 --events 16 --seed 1032 --ui /run/eventModulo~1 \
 --electron-manager lean --slab-walk both --zero-field on --constant-field on --late-limit 25.5 --late-finish hit \
 --readout-window 25 --em-settings deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3 > "$O/log.txt" 2>&1
grep -q 'G5_PLATES_READY .*counts=96,72' "$O/log.txt"
grep -q 'G5_EM_DROP .*deep_MeV=0.3,0.3,0.3,0.3 factor=1 on=1' "$O/log.txt"
inimage python3 bench/gate/bitwise.py compare "$A/p3-balance-63119462/original/edm4hep.root" "$O/edm4hep.root" --json "$O/identity.json"
sha256sum "$O"/lib/* "$O/identity.json" "$O/edm4hep.root" > "$O/checked.sha256"
