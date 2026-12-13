#!/bin/bash
#SBATCH -J g5-p3-pgo
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:12:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/link-%j.out
set -eo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
set -euo pipefail
O=$A/link-$SLURM_JOB_ID
mkdir -p "$O/lib"
export G5_SCRATCH=$O G5_EXTRA_MOUNTS=$A G5_NO_G4DATA=1
source bench/jobs/env_perlmutter.sh
unset G5_G4_PREFIX G5_DD4HEP_PREFIX G5_PRELOAD G5_PLUGIN_PATH G5_RUN_ARGS G5_RUN_ENV
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
gen=${1:-$SLURM_JOB_ID}
[[ $gen =~ ^[0-9]+$ ]] || exit 2
stage=/tmp/g5pgo-$gen
mkdir "$stage"
mkdir "$stage/build" "$stage/src" "$stage/gpu"
cp -r "$G5_FROZEN/profile/." "$stage/src/"
chmod -R u+w "$stage/src"
# The compiler uses identical absolute paths for both passes. Never
# execute a script from this staging directory.
for group in native shower exact ceiling; do
  mkdir "$stage/gpu/$group"
  for ext in hh h cuh inc cpp; do
    for file in "$G5_FROZEN/pkg/gpu/$group"/*."$ext"; do
      [[ ! -f $file ]] || cp "$file" "$stage/gpu/$group/"
    done
  done
done
cp "$G5_FROZEN/pkg/gpu/random.hh" "$stage/gpu/"
export G5_STACK_TRACE=1 G5_RETAIN_REASON=1
python3 -B bench/gpu/shower/live_patch.py "$stage/src" "$stage/gpu/shower"
(cd "$stage" && sha256sum src/CMakeLists.txt src/src/*.cpp gpu/shower/{bridge.cpp,export.cpp,bridge.hh} gpu/native/{receive.inc,stageout.inc,packet.hh}) > "$O/source.sha256"
flags="-DG5_GRAPH -DG5_INDEX -DG5_EMPTY -DG5_STREAM -DG5_FAST_HOST -DG5_STACK_TRACE -DG5_STREAM_PLAY -DG5_PATHS -DG5_INTERIOR -DG5_FAST_LEAVES -DG5_DENSE_IDS"
flags+=" -march=x86-64 -mtune=znver3 -mno-fma -mno-fma4 -ffp-contract=off -fno-semantic-interposition -fvisibility-inlines-hidden -fno-plt"
if [[ $# == 0 ]]; then
  options="-fprofile-generate -fprofile-update=atomic"
  link="-fprofile-generate"
else
  cmp "$A/link-$gen/source.sha256" "$O/source.sha256"
  prefix=$A/p3-whole-$2
  ref=$A/p3-whole-63117887
  cmp "$prefix/common.sha256" "$ref/common.sha256"
  sha256sum -c "$prefix/device.sha256"
  cmp "$A/link-$gen/lib/libG5Transport.so" "$A/link-63113742-pathasync/lib/libG5Transport.so"
  export OPENBLAS_NUM_THREADS=1
  pids=()
  for i in 0 1 2 3; do
    inimage python3 -B bench/gpu/native/pgo_check.py "$prefix" "$ref" "$i" > "$O/check-$i.log" 2>&1 &
    pids+=($!)
  done
  rc=0
  for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
  if ((rc)); then exit 1; fi
  (cd "$prefix" && sha256sum native/w00?/{edm4hep.root,contributions-*.bin}) > "$O/training.sha256"
  cmp "$prefix/generator" <(echo "$gen")
  (cd "$prefix" && sha256sum -c --quiet hashes.sha256)
  inimage gcov-tool merge "$prefix/count-0$stage/build" "$prefix/count-1$stage/build" -o "$stage/first"
  inimage gcov-tool merge "$prefix/count-2$stage/build" "$prefix/count-3$stage/build" -o "$stage/second"
  inimage gcov-tool merge "$stage/first" "$stage/second" -o "$stage/profiles"
  cp -r "$stage/profiles/." "$stage/build/"
  options="-fprofile-use -fprofile-correction -Werror=missing-profile -Werror=coverage-mismatch"
  # CMake probes for pthreads have no execution profiles. Apply the
  # strict profile options only to the object files that produced them.
  printf '\ntarget_compile_options(Geant5Bench PRIVATE %s)\n' "$options" >> "$stage/src/CMakeLists.txt"
  sha256sum "$stage/src/CMakeLists.txt" > "$O/target.sha256"
  link="-fprofile-use"
fi
echo "$options" > "$O/mode"
if [[ $# != 0 ]]; then options=""; fi
inimage cmake -G Ninja -S "$stage/src" -B "$stage/build" -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_CXX_FLAGS="$flags $options" -DCMAKE_SHARED_LINKER_FLAGS="$link" -DCMAKE_MODULE_LINKER_FLAGS="$link" > "$O/build.log" 2>&1
inimage cmake --build "$stage/build" -j 24 >> "$O/build.log" 2>&1
cp "$stage"/build/libGeant5Bench* "$O/lib/"
cp "$A/link-63112636/lib/libG5Transport.so" "$O/lib/"
cmp "$A/link-63113742-pathasync/lib/libG5Transport.so" "$O/lib/libG5Transport.so"
sha256sum "$O/lib"/*.so > "$O/hashes.sha256"
