#!/usr/bin/env bash
# Build CLHEP from source inside the pinned image, configured like the image's own build.
#
#   stack/run_in_image.sh stack/build_clhep.sh <source dir> <build dir> <install prefix>
#
# The source is CLHEP 2.4.7.2, the version of the image (the checksum is in its Spack recipe):
#   https://mirror.spack.io/_source-cache/archive/c4/c40c239fa2c5810b60f4e9ddd6a8cc2ce81b962aa170994748cd2a2b5ac87f84.tgz
# CLHEP sets its own optimisation flags (-O3, no fast-math); G5_CXX_FLAGS, G5_LD_FLAGS and G5_CMAKE_EXTRA add to
# them, as in build_geant4.sh. The library has the name and the interface of the image's, so a run
# uses it when <install prefix>/lib/libCLHEP-2.4.7.2.so is first in G5_PRELOAD.
set -euo pipefail
src="${1:?source dir}"
build="${2:?build dir}"
prefix="${3:?install prefix}"
mkdir -p "$build"
cmake -S "$src" -B "$build" -G Ninja \
    -DCMAKE_INSTALL_PREFIX="$prefix" \
    -DCMAKE_BUILD_TYPE=Release \
    -DCLHEP_BUILD_CXXSTD=-std=c++20 \
    -DCMAKE_CXX_FLAGS="${G5_CXX_FLAGS:--march=x86-64 -mtune=generic}" \
    -DCMAKE_SHARED_LINKER_FLAGS="${G5_LD_FLAGS:-}" \
    ${G5_CMAKE_EXTRA:-}
cmake --build "$build" -j "${G5_BUILD_JOBS:-$(nproc)}"
cmake --install "$build" >/dev/null
echo "CLHEP installed in $prefix"
