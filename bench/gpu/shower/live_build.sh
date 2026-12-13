#!/bin/bash
set -eo pipefail
A=$1
O=$A/link-$SLURM_JOB_ID${G5_LINK_LABEL:+-$G5_LINK_LABEL}
D=$PWD/bench/gpu/shower
H=$(realpath ../../../wp4/src/g4hepem/G4HepEm)
T=/pscratch/sd/d/danieltm/geant5_wp2/retrain
mkdir -p "$O"/{src,lib,build,tmp,device}
source bench/jobs/env_perlmutter.sh
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS
export G5_NO_G4DATA=1 G5_SCRATCH=$O G5_EXTRA_MOUNTS="$A:$T"
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
echo "$G5_GIT_COMMIT" > "$O/version"
git -C "$H" rev-parse HEAD >> "$O/version"
device() (
  set -eo pipefail
  cd "$O/device"
  export TMPDIR="$O/tmp"
  C=/opt/nvidia/hpc_sdk/Linux_x86_64/25.5/cuda/12.9
  flags=(-std=c++17 -O3 -DG4VERSION_NUM=1132 -DG4HepEm_CUDA_BUILD -I"$C/include" -I"$H/G4HepEmData/include"
         -I"$H/G4HepEmRun/include" -I"$H/G4HepEmDataJsonIO/include")
  pids=()
  for src in "$H"/{G4HepEmData,G4HepEmDataJsonIO}/src/*.cc; do
    g++ "${flags[@]}" -fPIC -c "$src" > "$(basename "$src").log" 2>&1 &
    pids+=($!)
  done
  "$C/bin/nvcc" "${flags[@]}" -arch=sm_80 -Xcompiler=-fPIC -Xptxas=-v --expt-relaxed-constexpr \
    -c "${G5_SERVICE_SOURCE:-$D/service.cu}" -o service.o > cuda.log 2>&1 &
  pids+=($!)
  rc=0
  for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
  if ((rc)); then grep -i error ./*.log | head -60; exit 1; fi
  "$C/bin/nvcc" -arch=sm_80 -shared -Xlinker=-Bsymbolic ./*.o -o "$O/lib/libG5Transport.so"
)
if [[ -n ${G5_DEVICE_JOB:-} ]]; then
  cp "$A/link-$G5_DEVICE_JOB/lib/libG5Transport.so" "$O/lib/"
else
  device > "$O/device.log" 2>&1 &
  cuda_pid=$!
fi
ref=$(cat "$T/plugins3/profile/commit.txt")
test "$ref" = 0386e724d918bc1d826ca4a6bd7339aef66ec5f1
git archive "$ref" bench/plugin | tar xf - -C "$O/src" --strip-components=2
python3 "$D/live_patch.py" "$O/src"
if [[ ${G5_COUPLED_READER:-0} == 1 ]]; then
  unit=primary_draws.cpp
  if [[ ${G5_LINK_LABEL:-} == photonlink ]]; then unit=photonlink.cpp; fi
  printf '\ntarget_sources(Geant5Bench PRIVATE "%s/../native/%s")\n' "$D" "$unit" >> "$O/src/CMakeLists.txt"
  sha256sum "$D/../native/primary_draws.cpp" |cut -d' ' -f1 > "$O/draws.digest"
  sha256sum "$D/../native/birth_slots.hh" |cut -d' ' -f1 > "$O/birth.digest"
fi
# Optional tuning for the reader only. Preserve the default CPU physics compilation.
if [[ -n ${G5_READER_BUILD:-} ]]; then
  printf 'set_source_files_properties(%s/bridge.cpp PROPERTIES COMPILE_OPTIONS "-march=znver3;-mtune=znver3;-mno-fma;-mno-fma4;-fno-semantic-interposition;-ffp-contract=off")\n' "$D" >> "$O/src/CMakeLists.txt"
  if [[ $G5_READER_BUILD == lto ]]; then
    echo 'set_property(TARGET Geant5Bench PROPERTY INTERPROCEDURAL_OPTIMIZATION TRUE)' >> "$O/src/CMakeLists.txt"
  fi
fi
# Keep short-lived compiler probes and objects on the CPU node.
build=$(mktemp -d /tmp/g5shower.XXXXXX)
inimage cmake -G Ninja -S "$O/src" -B "$build" -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_CXX_FLAGS="${G5_HOST_FLAGS:-} -march=x86-64 -mtune=generic -ffp-contract=off" > "$O/build.log" 2>&1
if [[ -n ${G5_READER_BUILD:-} ]]; then
  grep -qF -- '-march=znver3' "$build/build.ninja"
  grep -F -- '-march=znver3' "$build/build.ninja" > "$O/reader.flags"
  if [[ $G5_READER_BUILD == lto ]]; then grep -qF -- '-flto' "$O/reader.flags"; fi
fi
inimage cmake --build "$build" -j 20 >> "$O/build.log" 2>&1
cp "$build"/libGeant5Bench* "$O/lib/"
if [[ -n ${cuda_pid:-} ]]; then wait "$cuda_pid"; fi
if [[ ${G5_LINK_LABEL:-} == hitroute ]]; then
  mkdir "$O/route"
  inimage c++ -O3 -std=c++17 -fPIC -shared "$D/../native/cell_lookup.cpp" -ldl -o "$O/route/libG5CellLookup.so"
  sha256sum "$O/route/libG5CellLookup.so" > "$O/route.sha256"
fi
sha256sum "$O"/lib/*.so
