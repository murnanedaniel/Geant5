#!/usr/bin/env bash
# Build DD4hep from source inside the pinned image, against the Geant4 that is active.
#
#   G5_G4_PREFIX=<geant4 prefix> stack/run_in_image.sh stack/build_dd4hep.sh <source dir> <build dir> <install prefix>
#
# Needed when a Geant4 change breaks the binary interface, so that preloading the rebuilt
# Geant4 under the image's DD4hep is no longer safe. The configuration is the one Spack
# used for the DD4hep in the image. The OpenDataDetector plugin library is rebuilt against
# the new DD4hep as the last step and installed under <install prefix>/odd.
set -euo pipefail
src="${1:?source dir}"
build="${2:?build dir}"
prefix="${3:?install prefix}"
spack=/spack/opt/spack/linux-x86_64
boost="$(ls -d $spack/boost-* | head -1)"
mkdir -p "$build"
cmake -S "$src" -B "$build" -G Ninja \
    -DCMAKE_INSTALL_PREFIX="$prefix" \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_CXX_STANDARD=20 \
    -DCMAKE_CXX_FLAGS="${G5_CXX_FLAGS:--march=x86-64 -mtune=generic}" \
    -DBUILD_DOCS=OFF -DBUILD_TESTING=OFF \
    -DDD4HEP_USE_EDM4HEP=ON -DDD4HEP_USE_XERCESC=ON -DDD4HEP_USE_TBB=OFF -DDD4HEP_USE_GEANT4=ON \
    -DDD4HEP_USE_LCIO=OFF -DDD4HEP_USE_HEPMC3=ON -DDD4HEP_USE_GEANT4_UNITS=OFF -DDD4HEP_BUILD_DEBUG=OFF \
    -DDD4HEP_HEPMC3_COMPRESSION_SUPPORT=ON -DDD4HEP_LOAD_ASSIMP=OFF \
    -DBOOST_ROOT="$boost" -DBoost_NO_BOOST_CMAKE=ON \
    "-DDD4HEP_BUILD_PACKAGES=DDG4 DDCond DDCAD DDRec DDDetectors DDAlign DDDigi UtilityApps"
cmake --build "$build" -j "${G5_BUILD_JOBS:-$(nproc)}"
cmake --install "$build" >/dev/null
# shellcheck disable=SC1091
source "$prefix/bin/thisdd4hep.sh"
cmake -S /opt/odd -B "$build/odd" -G Ninja -DCMAKE_INSTALL_PREFIX="$prefix/odd" -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_PREFIX_PATH="$prefix;${CMAKE_PREFIX_PATH:-}"
cmake --build "$build/odd" -j "${G5_BUILD_JOBS:-$(nproc)}"
cmake --install "$build/odd" >/dev/null
echo "DD4hep installed in $prefix, ODD plugin in $prefix/odd/lib"
