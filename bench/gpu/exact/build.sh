#!/bin/bash
set -euo pipefail
A=$1
D=$PWD/bench/gpu/exact
H=$(realpath "$A/../../wp4/src/g4hepem/G4HepEm")
O=$A/build-$SLURM_JOB_ID${G5_BUILD_LABEL:+-$G5_BUILD_LABEL}
mkdir -p "$O/tmp"
git rev-parse HEAD > "$O/version"
git -C "$H" rev-parse HEAD >> "$O/version"
cd "$O"
export TMPDIR=$O/tmp
C=/opt/nvidia/hpc_sdk/Linux_x86_64/25.5/cuda/12.9
flags=(-std=c++17 -O3 -DG4VERSION_NUM=1132 -DG4HepEm_CUDA_BUILD -I"$C/include" -I"$H/G4HepEmData/include"
       -I"$H/G4HepEmRun/include" -I"$H/G4HepEmDataJsonIO/include")
link=()
if [[ ${G5_CUDA_SOURCE:-} == */native/activity.cu ]]; then
  P=$C/extras/CUPTI
  flags+=(-I"$P/include")
  link+=(-L"$P/lib64" -Xlinker=-rpath -Xlinker="$P/lib64" -lcupti)
fi
"$C/bin/nvcc" --version
g++ --version
pids=()
for src in "$H"/{G4HepEmData,G4HepEmDataJsonIO}/src/*.cc; do
  g++ "${flags[@]}" -c "$src" > "$(basename "$src").log" 2>&1 &
  pids+=($!)
done
"$C/bin/nvcc" "${flags[@]}" -arch=sm_80 -Xptxas=-v --expt-relaxed-constexpr -c "${G5_CUDA_SOURCE:-$D/replay.cu}" -o replay.o > cuda.log 2>&1 &
pids+=($!)
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
if ((rc)); then grep -i error ./*.log | head -60; exit 1; fi
"$C/bin/nvcc" -arch=sm_80 ./*.o "${link[@]}" -o replay
sha256sum replay
