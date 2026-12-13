#!/bin/bash
# Compile both entry points after separating the partial timing control.
set -euo pipefail
A=$(realpath ..)
O="$A/check-build-$SLURM_JOB_ID${G5_BUILD_LABEL:+-$G5_BUILD_LABEL}"
H=$(realpath ../../../wp4/src/g4hepem/G4HepEm)
mkdir "$O"
export TMPDIR=$O
C=/opt/nvidia/hpc_sdk/Linux_x86_64/25.5/cuda/12.9
flags=(-std=c++17 -O3 -DG4VERSION_NUM=1132 -DG4HepEm_CUDA_BUILD -I"$C/include" -I"$H/G4HepEmData/include"
       -I"$H/G4HepEmRun/include" -I"$H/G4HepEmDataJsonIO/include" -arch=sm_80 -Xptxas=-v --expt-relaxed-constexpr)
"$C/bin/nvcc" "${flags[@]}" -Xcompiler=-fPIC -c bench/gpu/shower/service.cu -o "$O/service.o" > "$O/shower.log" 2>&1 &
shower=$!
"$C/bin/nvcc" "${flags[@]}" -c bench/gpu/exact/replay.cu -o "$O/replay.o" > "$O/replay.log" 2>&1 &
step=$!
wait "$shower"
wait "$step"
"$C/bin/cuobjdump" --dump-sass "$O/service.o" > "$O/after.sass"
"$C/bin/cuobjdump" --dump-sass "$A/link-63091577/device/service.o" > "$O/before.sass"
sha256sum "$O/"*.sass
cmp "$O/before.sass" "$O/after.sass"
