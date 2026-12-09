#!/usr/bin/env bash
# Build Celeritas (ORANGE geometry, CUDA, DDG4 plugin) against the image's Geant4 and DD4hep.
# Runs inside the image; CUDA comes from the host toolkit mounted at the same path.
set -eo pipefail
source "$G5_REPO/stack/env.sh"
export CUDA_HOME=${CUDA_HOME:-/opt/nvidia/hpc_sdk/Linux_x86_64/25.5/cuda/12.9}
export PATH=$CUDA_HOME/bin:$PATH
SRC=$G5_WP5/src/celeritas; B=$G5_WP5/build/celeritas; I=$G5_WP5/install/celeritas  # source: celeritas v0.7.1 with stack/patches/celeritas-0.7.1-ddg4-truth.patch
mkdir -p "$B"
cmake -S "$SRC" -B "$B" -G Ninja \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$I" -DBUILD_SHARED_LIBS=ON \
  -DCMAKE_CXX_STANDARD=20 -DCMAKE_CUDA_ARCHITECTURES=80 -DCMAKE_CUDA_COMPILER=$CUDA_HOME/bin/nvcc \
  -DCELERITAS_USE_CUDA=ON -DCELERITAS_USE_Geant4=ON -DCELERITAS_USE_DD4hep=ON -DCELERITAS_USE_covfie=ON \
  -DCELERITAS_USE_VecGeom=OFF -DCELERITAS_USE_ROOT=ON -DCELERITAS_USE_HepMC3=OFF -DCELERITAS_USE_OpenMP=OFF \
  -DCELERITAS_USE_MPI=OFF -DCELERITAS_USE_PNG=OFF -DCELERITAS_USE_Perfetto=OFF -DCELERITAS_USE_LArSoft=OFF \
  -DCELERITAS_BUILD_TESTS=OFF -DCELERITAS_BUILD_DOCS=OFF -DCELERITAS_BUILD_APPS=ON \
  -DCELERITAS_CORE_GEO=ORANGE
[ "${G5_CONFIGURE_ONLY:-0}" = 1 ] && exit 0
nice cmake --build "$B" -j "${G5_BUILD_JOBS:-16}"
cmake --install "$B" > "$B/install.log"
