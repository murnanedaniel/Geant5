#!/usr/bin/env bash
# Build Geant4 from source inside the pinned image, configured like the image's own build.
#
#   stack/run_in_image.sh stack/build_geant4.sh <source dir> <build dir> <install prefix> [cmake args...]
#
# The configuration is the one Spack used for the Geant4 in the image (read from
# /spack/opt/spack/linux-x86_64/geant4-*/.spack/spack-configure-args.txt), with the same
# compiler and the same target flags. G5_CXX_FLAGS, G5_C_FLAGS, G5_LD_FLAGS (shared and module
# linker flags) and G5_CMAKE_EXTRA (more cmake arguments) change the build for the build-level
# candidates of bench/jobs/buildopt_variants.sh; unset, the build is the image's. Patch the source tree, rebuild, and point the runs
# at the result with G5_G4_PREFIX=<install prefix>.
set -euo pipefail
src="${1:?source dir}"
build="${2:?build dir}"
prefix="${3:?install prefix}"
shift 3
spack=/spack/opt/spack/linux-x86_64
xerces="$(ls -d $spack/xerces-c-* | head -1)"
mkdir -p "$build"
cmake -S "$src" -B "$build" -G Ninja \
    -DCMAKE_INSTALL_PREFIX="$prefix" \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_CXX_STANDARD=20 \
    -DCMAKE_CXX_FLAGS="${G5_CXX_FLAGS:--march=x86-64 -mtune=generic}" \
    -DCMAKE_C_FLAGS="${G5_C_FLAGS:--march=x86-64 -mtune=generic}" \
    -DGEANT4_USE_SYSTEM_CLHEP=ON \
    -DGEANT4_USE_SYSTEM_EXPAT=ON \
    -DGEANT4_USE_SYSTEM_ZLIB=ON \
    -DGEANT4_USE_G3TOG4=ON \
    -DGEANT4_USE_GDML=ON \
    -DXERCESC_ROOT_DIR="$xerces" \
    -DGEANT4_INSTALL_PACKAGE_CACHE=ON \
    -DGEANT4_BUILD_MULTITHREADED=ON \
    -DGEANT4_USE_TBB=OFF \
    -DGEANT4_BUILD_TLS_MODEL=global-dynamic \
    -DGEANT4_INSTALL_DATA=OFF \
    -DGEANT4_USE_HDF5=OFF \
    -DGEANT4_USE_VTK=OFF \
    -DCMAKE_SHARED_LINKER_FLAGS="${G5_LD_FLAGS:-}" -DCMAKE_MODULE_LINKER_FLAGS="${G5_LD_FLAGS:-}" \
    ${G5_CMAKE_EXTRA:-} \
    "$@"
cmake --build "$build" -j "${G5_BUILD_JOBS:-$(nproc)}"
cmake --install "$build" >/dev/null
echo "Geant4 installed in $prefix"
"$prefix/bin/geant4-config" --version
