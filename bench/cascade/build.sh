#!/usr/bin/env bash
# Build the Bertini capture library and the replay inside the image (docs/benchmarks/bertini_capture.md).
#   stack/run_in_image.sh bench/cascade/build.sh <install dir> <build dir>
# Against G5_G4_PREFIX and G5_DD4HEP_PREFIX, with the flags of the image. The install dir receives libGeant5Cascade.so, its .components
# file and g5_cascade_replay. Put it in G5_PLUGIN_PATH after the official plugin.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
dest="${1:?install dir}"; build="${2:?build dir}"
mkdir -p "$build" "$dest"
cmake -S "$here" -B "$build" -DCMAKE_BUILD_TYPE=Release >"$build/cmake.log" 2>&1 || { cat "$build/cmake.log"; exit 1; }
cmake --build "$build" -j 16
cp -a "$build"/libGeant5Cascade* "$build"/g5_cascade_replay "$dest/"
ls -l "$dest"
