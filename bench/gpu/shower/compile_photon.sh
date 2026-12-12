#!/bin/bash
# Run as a CPU build step. Compile the device object before any GPU test.
set -euo pipefail
out=${1:?output directory}
mkdir -p "$out/tmp"
export TMPDIR=$out/tmp
hep=$(realpath ../../../wp4/src/g4hepem/G4HepEm)
C=/opt/nvidia/hpc_sdk/Linux_x86_64/25.5/cuda/12.9
"$C/bin/nvcc" -std=c++17 -O3 -arch=sm_80 -DG4VERSION_NUM=1132 -DG4HepEm_CUDA_BUILD \
  -I"$hep/G4HepEmData/include" -I"$hep/G4HepEmRun/include" -Xptxas=-v --expt-relaxed-constexpr \
  -c bench/gpu/shower/photon.cu -o "$out/photon.o"
