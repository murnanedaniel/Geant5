#!/bin/bash
set -eo pipefail
A=$1
O=$A/geo-$SLURM_JOB_ID
D=$PWD/bench/gpu/shower
T=/pscratch/sd/d/danieltm/geant5_wp2/retrain
mkdir -p "$O"/{src,build,tmp,lib} /tmp/g5install
source bench/jobs/env_perlmutter.sh
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS
export G5_NO_G4DATA=1 G5_SCRATCH=$O G5_EXTRA_MOUNTS="$A:$T"
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
echo "$G5_GIT_COMMIT" > "$O/version"
ref=$(cat "$T/plugins3/profile/commit.txt")
test "$ref" = 0386e724d918bc1d826ca4a6bd7339aef66ec5f1
git archive "$ref" bench/plugin | tar xf - -C "$O/src" --strip-components=2
# The sole hook runs once inside the one-thread CPU smoke test.
sed -i "s|src/Geant5Cells.cpp|src/Geant5Cells.cpp $D/export.cpp $D/export_gamma.cpp|" "$O/src/CMakeLists.txt"
sed -i '1i namespace shower { void exportGeometry(); void reportRates(); }' "$O/src/src/Geant5EmSettings.cpp"
sed -i '/std::printf("G5_EM_THREAD id=/i\      ::shower::exportGeometry();' "$O/src/src/Geant5EmSettings.cpp"
sed -i '/void end(const G4Run\*) override {/a\      ::shower::reportRates();' "$O/src/src/Geant5EmSettings.cpp"
sed -i '1i class G4Track; class G4VProcess; namespace shower { void beforeLength(G4VProcess\&,double\&,double\&,int\&); void auditLength(const G4Track\&,G4VProcess\&,double,double,int,double); }' "$O/src/src/Geant5ElectronManager.cpp"
sed -i '/const double x = d.process->PostStepGPIL/i\        double bound=DBL_MAX, rate=0.; int prior=-1; ::shower::beforeLength(*d.process,bound,rate,prior);' "$O/src/src/Geant5ElectronManager.cpp"
sed -i '/const double x = d.process->PostStepGPIL/a\        ::shower::auditLength(*track,*d.process,bound,rate,prior,x);' "$O/src/src/Geant5ElectronManager.cpp"
for t in pgo3 pgo3-mt; do tar xf "$T/build3/$t.tar" -C /tmp/g5install; done
TMPDIR="$O/tmp" g++ -O3 -std=c++17 -Wall -Wextra "$D/geometry_smoke.cpp" -o "$O/probe"
inimage cmake -G Ninja -S "$O/src" -B "$O/build" -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_CXX_FLAGS="-march=x86-64 -mtune=generic -ffp-contract=off" > "$O/build.log" 2>&1
inimage cmake --build "$O/build" -j 20 >> "$O/build.log" 2>&1
cp "$O/build"/libGeant5Bench* "$O/lib/"
export G5_PLUGIN_PATH="$O/lib" G5_RUN_ENV="G5_EXPORT_RANGE=${G5_EXPORT_RANGE:-} G5_SHOWER_GEOMETRY=$O/geometry.bin"
export G5_G4_PREFIX=/tmp/g5install/bo-pgo3-g4 G5_DD4HEP_PREFIX=/tmp/g5install/bo-pgo3-dd4hepmt
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
export G5_PRELOAD="$(ls "$G5_G4_PREFIX"/lib/libG4*.so | paste -sd:):$tbb"
inimage python3 bench/bench.py throughput --result "$O/run.json" --out-dir "$O/run" --procs 1 --threads 1 \
  --events-per-proc 1 --same-events --pin compact --seed 3001 --input "$G5_INPUT" --keep-output \
  --slab-walk both --steering-arg=--electron-manager --steering-arg=lean --steering-arg=--zero-field --steering-arg=on \
  --late-limit 25.5 --readout-window 25 --steering-arg=--late-finish --steering-arg=hit \
  --steering-arg=--constant-field --steering-arg=on --steering-arg=--ui --steering-arg=/run/eventModulo~1 \
  --steering-arg=--em-settings --steering-arg=deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3 \
  --label "ODD geometry export" > "$O/run.log" 2>&1
grep -E "G5_SHOWER|G5_GAMMA|G5_RATE|G5_LOSS" "$O/run/w000/log.txt"
"$O/probe" "$O/geometry.bin" "$A/cpu-63085096/record" "$A/align-63089643.out" | tee "$O/probe.txt"
