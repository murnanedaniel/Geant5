#!/usr/bin/env bash
# Build the benchmark plugin inside the image.
#   stack/run_in_image.sh bench/plugin/build.sh <install dir>
# The install dir receives libGeant5Bench.so and its .components file. Put it in
# G5_PLUGIN_PATH for later runs. G5_CXX_FLAGS, if set, replaces the compiler flags
# (bench/jobs/telemetry_role.sh builds it with frame pointers). G5_PLUGIN_BUILD_DIR, if set, is the build directory. It is
# kept, and G5_LD_FLAGS and G5_CMAKE_EXTRA apply too: a build that writes or reads a compiler profile
# (bench/jobs/retrain_profile_node.sh) needs the same directory twice, because GCC finds the profile by its path.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
dest="${1:?usage: build.sh <install dir>}"
more=(); build="${G5_PLUGIN_BUILD_DIR:-}"
if [ -n "$build" ]; then
    mkdir -p "$build"; read -r -a more <<< "${G5_CMAKE_EXTRA:-}"
    more+=("-DCMAKE_SHARED_LINKER_FLAGS=${G5_LD_FLAGS:-}" "-DCMAKE_MODULE_LINKER_FLAGS=${G5_LD_FLAGS:-}" -DCMAKE_VERBOSE_MAKEFILE=ON)
else
    build="$(mktemp -d /tmp/g5bench-build.XXXXXX)"
fi
cmake -S "$here" -B "$build" -DCMAKE_BUILD_TYPE=Release ${G5_CXX_FLAGS:+"-DCMAKE_CXX_FLAGS=$G5_CXX_FLAGS"} ${more[@]+"${more[@]}"} >"$build/cmake.log" 2>&1 || { cat "$build/cmake.log"; exit 1; }
cmake --build "$build" -j 8
mkdir -p "$dest"
cp -a "$build"/libGeant5Bench* "$dest/"
[ -n "${G5_PLUGIN_BUILD_DIR:-}" ] || rm -rf "$build"
ls -l "$dest"
