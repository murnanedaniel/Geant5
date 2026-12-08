#!/usr/bin/env bash
# Build the benchmark plugin inside the image.
#   stack/run_in_image.sh bench/plugin/build.sh <install dir>
# The install dir receives libGeant5Bench.so and its .components file. Put it in
# G5_PLUGIN_PATH for later runs. G5_CXX_FLAGS, if set, replaces the compiler flags
# (bench/jobs/telemetry_role.sh builds it with frame pointers).
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
dest="${1:?usage: build.sh <install dir>}"
build="$(mktemp -d /tmp/g5bench-build.XXXXXX)"
cmake -S "$here" -B "$build" -DCMAKE_BUILD_TYPE=Release ${G5_CXX_FLAGS:+"-DCMAKE_CXX_FLAGS=$G5_CXX_FLAGS"} >"$build/cmake.log" 2>&1 || { cat "$build/cmake.log"; exit 1; }
cmake --build "$build" -j 8
mkdir -p "$dest"
cp -a "$build"/libGeant5Bench* "$dest/"
rm -rf "$build"
ls -l "$dest"
