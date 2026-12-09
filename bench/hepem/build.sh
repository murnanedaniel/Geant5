#!/usr/bin/env bash
# Build G4HepEm and the plugin that attaches its tracking manager, inside the image.
#
#   stack/run_in_image.sh bench/hepem/build.sh <G4HepEm source dir> <work dir> <install dir>
#
# <G4HepEm source dir> is a checkout of https://github.com/mnovak42/g4hepem at the tag in
# docs/benchmarks/calo_steps.md. It is built against the Geant4 that is active (G5_G4_PREFIX
# or the image's own) and installed under <install dir>/g4hepem. <install dir>/plugin
# receives libGeant5HepEm.so and its .components file; put both lib directories in
# G5_PLUGIN_PATH for the runs. No source of G4HepEm is kept in this repository.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
src="${1:?G4HepEm source dir}"
work="${2:?work dir}"
dest="${3:?install dir}"
flags="${G5_CXX_FLAGS:--march=x86-64 -mtune=generic}"
mkdir -p "$work" "$dest"
cmake -S "$src" -B "$work/g4hepem" -G Ninja -DCMAKE_INSTALL_PREFIX="$dest/g4hepem" -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_CXX_STANDARD=20 -DCMAKE_CXX_FLAGS="$flags" -DBUILD_TESTING=OFF -DG4HepEm_EARLY_TRACKING_EXIT=ON > "$work/cmake_g4hepem.log" 2>&1 \
    || { cat "$work/cmake_g4hepem.log"; exit 1; }
cmake --build "$work/g4hepem" -j "${G5_BUILD_JOBS:-16}"
cmake --install "$work/g4hepem" > /dev/null
# The component listing loads the plugin, which needs the G4HepEm libraries.
export LD_LIBRARY_PATH="$dest/g4hepem/lib:$dest/g4hepem/lib64:$LD_LIBRARY_PATH"
cmake -S "$here" -B "$work/plugin" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS="$flags" \
    -DCMAKE_PREFIX_PATH="$dest/g4hepem" > "$work/cmake_plugin.log" 2>&1 || { cat "$work/cmake_plugin.log"; exit 1; }
cmake --build "$work/plugin" -j 8
mkdir -p "$dest/plugin"
cp -a "$work/plugin"/libGeant5HepEm* "$dest/plugin/"
ls -l "$dest/plugin" "$dest/g4hepem"/lib* | head -30
